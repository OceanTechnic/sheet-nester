from __future__ import annotations

import shutil
import threading
import logging
import time
from json import dumps as json_dumps
from pathlib import Path
from uuid import uuid4

import yaml
from shapely.geometry import Polygon

from .config import ARTIFACTS_DIR, DXF_DIR, LEGACY_PARTS_FILE
from .database import remove_file_if_exists
from .geometry import load_part_geometry
from .nesting import PlacementInput, export_nested_dxf, nest_parts, render_svg_preview
from .repository import (
    count_part_job_references,
    count_sheet_job_references,
    create_job,
    create_part,
    create_sheet,
    delete_part,
    delete_sheet,
    get_job,
    get_job_items,
    get_part,
    get_sheet,
    list_jobs,
    list_parts,
    list_sheets,
    parse_job_json,
    update_job,
    update_part,
    update_sheet,
    utc_now,
)


class ResourceInUseError(ValueError):
    """Raised when a record is referenced by job history and cannot be deleted."""


logger = logging.getLogger("sheetmetal.nesting")


def _slugify(value: str) -> str:
    return "".join(char.lower() if char.isalnum() else "-" for char in value).strip("-")


def _relative_to_repo(path: Path) -> str:
    return path.relative_to(Path(__file__).resolve().parent.parent).as_posix()


def _part_to_response(row: dict[str, object]) -> dict[str, object]:
    return {
        "id": row["id"],
        "name": row["name"],
        "material": row["material"],
        "thickness": row["thickness"],
        "description": row["description"],
        "quantity": row["quantity"],
        "dxf_file_name": row["dxf_file_name"],
        "dxf_download_url": f"/files/{row['dxf_relative_path']}",
        "svg_preview_url": f"/files/{row['svg_preview_path']}" if row.get("svg_preview_path") else None,
        "area": row.get("area"),
        "width": row.get("width"),
        "height": row.get("height"),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _sheet_to_response(row: dict[str, object]) -> dict[str, object]:
    return dict(row)


def _job_to_response(row: dict[str, object]) -> dict[str, object]:
    parsed = parse_job_json(row)
    placements = parsed["result_json"]["placements"] if parsed["result_json"] else []
    return {
        "id": parsed["id"],
        "status": parsed["status"],
        "message": parsed.get("message"),
        "progress_percent": float(parsed.get("progress_percent") or 0),
        "progress_current": int(parsed.get("progress_current") or 0),
        "progress_total": int(parsed.get("progress_total") or 0),
        "sheet_id": parsed["sheet_id"],
        "created_at": parsed["created_at"],
        "started_at": parsed.get("started_at"),
        "finished_at": parsed.get("finished_at"),
        "metrics": parsed["metrics_json"],
        "placements": placements,
        "preview_url": f"/files/{parsed['svg_preview_path']}" if parsed.get("svg_preview_path") else None,
        "dxf_output_url": f"/files/{parsed['dxf_output_path']}" if parsed.get("dxf_output_path") else None,
        "error_text": parsed.get("error_text"),
    }


def import_legacy_yaml_if_needed() -> None:
    if list_parts() or not LEGACY_PARTS_FILE.exists():
        return

    payload = yaml.safe_load(LEGACY_PARTS_FILE.read_text(encoding="utf-8", errors="ignore")) or {}
    rows = payload.get("parts", [])
    for item in rows:
        source_file = Path(str(item["file"]).replace("./", "").replace("\\", "/"))
        absolute_source = Path(__file__).resolve().parent.parent / source_file
        if not absolute_source.exists():
            continue
        part_id = str(item.get("id") or uuid4().hex[:10])
        target_name = f"{part_id}.dxf"
        target_path = DXF_DIR / target_name
        if absolute_source.resolve() != target_path.resolve():
            shutil.copy2(absolute_source, target_path)
        geometry = load_part_geometry(target_path)
        now = utc_now()
        preview_path = ARTIFACTS_DIR / f"{part_id}-preview.svg"
        _render_part_preview(preview_path, geometry.loops, geometry.width, geometry.height, item["name"])
        create_part(
            {
                "id": part_id,
                "name": item["name"],
                "material": item["material"],
                "thickness": float(item["thickness"]),
                "description": item.get("description", ""),
                "dxf_file_name": target_name,
                "dxf_relative_path": _relative_to_repo(target_path),
                "svg_preview_path": _relative_to_repo(preview_path),
                "area": geometry.area,
                "width": geometry.width,
                "height": geometry.height,
                "quantity": 1,
                "created_at": now,
                "updated_at": now,
            }
        )


def get_parts_response() -> list[dict[str, object]]:
    return [_part_to_response(item) for item in list_parts()]


def get_part_response(part_id: str) -> dict[str, object] | None:
    row = get_part(part_id)
    return _part_to_response(row) if row else None


def store_uploaded_part(name: str, material: str, thickness: float, description: str, quantity: int, upload_file: object) -> dict[str, object]:
    extension = Path(upload_file.filename or "part.dxf").suffix.lower()
    if extension != ".dxf":
        raise ValueError("Only DXF files are supported.")

    part_id = uuid4().hex[:10]
    safe_name = _slugify(name) or "part"
    stored_name = f"{safe_name}-{part_id}.dxf"
    target_path = DXF_DIR / stored_name
    with target_path.open("wb") as target_stream:
        shutil.copyfileobj(upload_file.file, target_stream)

    geometry = load_part_geometry(target_path)
    now = utc_now()
    preview_name = f"{part_id}.svg"
    preview_path = ARTIFACTS_DIR / preview_name
    _render_part_preview(preview_path, geometry.loops, geometry.width, geometry.height, name)
    record = {
        "id": part_id,
        "name": name,
        "material": material,
        "thickness": thickness,
        "description": description,
        "dxf_file_name": stored_name,
        "dxf_relative_path": _relative_to_repo(target_path),
        "svg_preview_path": _relative_to_repo(preview_path),
        "area": geometry.area,
        "width": geometry.width,
        "height": geometry.height,
        "quantity": quantity,
        "created_at": now,
        "updated_at": now,
    }
    create_part(record)
    return _part_to_response(record)


def update_part_metadata(part_id: str, fields: dict[str, object]) -> dict[str, object] | None:
    current = get_part(part_id)
    if not current:
        return None
    fields["updated_at"] = utc_now()
    update_part(part_id, fields)
    return get_part_response(part_id)


def replace_part_file(part_id: str, upload_file: object) -> dict[str, object] | None:
    current = get_part(part_id)
    if not current:
        return None
    extension = Path(upload_file.filename or "part.dxf").suffix.lower()
    if extension != ".dxf":
        raise ValueError("Only DXF files are supported.")

    target_path = Path(__file__).resolve().parent.parent / str(current["dxf_relative_path"])
    with target_path.open("wb") as target_stream:
        shutil.copyfileobj(upload_file.file, target_stream)
    geometry = load_part_geometry(target_path)
    if current.get("svg_preview_path"):
        preview_path = Path(__file__).resolve().parent.parent / str(current["svg_preview_path"])
        _render_part_preview(preview_path, geometry.loops, geometry.width, geometry.height, str(current["name"]))
    update_part(
        part_id,
        {
            "area": geometry.area,
            "width": geometry.width,
            "height": geometry.height,
            "updated_at": utc_now(),
        },
    )
    return get_part_response(part_id)


def delete_part_record(part_id: str) -> bool:
    current = get_part(part_id)
    if not current:
        return False
    reference_count = count_part_job_references(part_id)
    if reference_count:
        raise ResourceInUseError(
            "Part cannot be deleted because it is referenced by nesting job history."
        )
    absolute_dxf = Path(__file__).resolve().parent.parent / str(current["dxf_relative_path"])
    delete_part(part_id)
    remove_file_if_exists(absolute_dxf)
    if current.get("svg_preview_path"):
        remove_file_if_exists(Path(__file__).resolve().parent.parent / str(current["svg_preview_path"]))
    return True


def get_sheets_response() -> list[dict[str, object]]:
    return [_sheet_to_response(item) for item in list_sheets()]


def get_sheet_response(sheet_id: str) -> dict[str, object] | None:
    row = get_sheet(sheet_id)
    return _sheet_to_response(row) if row else None


def create_sheet_record(payload: dict[str, object]) -> dict[str, object]:
    now = utc_now()
    record = {
        **payload,
        "id": uuid4().hex[:10],
        "created_at": now,
        "updated_at": now,
    }
    create_sheet(record)
    return record


def update_sheet_record(sheet_id: str, fields: dict[str, object]) -> dict[str, object] | None:
    if not get_sheet(sheet_id):
        return None
    fields["updated_at"] = utc_now()
    update_sheet(sheet_id, fields)
    return get_sheet_response(sheet_id)


def delete_sheet_record(sheet_id: str) -> bool:
    if not get_sheet(sheet_id):
        return False
    reference_count = count_sheet_job_references(sheet_id)
    if reference_count:
        raise ResourceInUseError(
            "Sheet cannot be deleted because it is referenced by nesting job history."
        )
    delete_sheet(sheet_id)
    return True


def create_nesting_job(sheet_id: str, items: list[dict[str, object]]) -> dict[str, object]:
    sheet = get_sheet(sheet_id)
    if not sheet:
        raise ValueError("Selected sheet does not exist.")

    for item in items:
        part = get_part(item["part_id"])
        if not part:
            raise ValueError(f"Part {item['part_id']} does not exist.")
        if part["material"] != sheet["material"] or float(part["thickness"]) != float(sheet["thickness"]):
            raise ValueError("All parts in a job must have the same material and thickness as the selected sheet.")

    job_id = uuid4().hex[:12]
    now = utc_now()
    job = {
        "id": job_id,
        "status": "queued",
        "message": "Job caka na spracovanie.",
        "progress_percent": 0,
        "progress_current": 0,
        "progress_total": sum(int(item["quantity"]) for item in items),
        "sheet_id": sheet_id,
        "sheet_snapshot": sheet,
        "created_at": now,
    }
    create_job(job, items)
    logger.info("Queued nesting job %s for sheet %s with %s line items.", job_id, sheet_id, len(items))
    thread = threading.Thread(target=_run_job, args=(job_id,), daemon=True)
    thread.start()
    return _job_to_response(get_job(job_id))


def _run_job(job_id: str) -> None:
    job = get_job(job_id)
    if not job:
        return
    logger.info("Starting nesting job %s.", job_id)
    started_at = utc_now()
    update_job(
        job_id,
        {
            "status": "running",
            "message": "Prebieha geometricke vnorenie.",
            "started_at": started_at,
            "progress_percent": 0,
            "progress_current": 0,
        },
    )
    try:
        parsed_job = parse_job_json(job)
        sheet = parsed_job["sheet_snapshot"]
        job_folder = ARTIFACTS_DIR / job_id
        job_folder.mkdir(parents=True, exist_ok=True)
        items = get_job_items(job_id)
        placement_inputs = [
            PlacementInput(
                part_id=str(item["part_id"]),
                name=str(item["name"]),
                dxf_path=Path(__file__).resolve().parent.parent / str(get_part(str(item["part_id"]))["dxf_relative_path"]),
                quantity=int(item["quantity"]),
            )
            for item in items
        ]
        logger.info(
            "Job %s sheet %.1f x %.1f mm, %s part rows, %s total instances.",
            job_id,
            float(sheet["width"]),
            float(sheet["height"]),
            len(items),
            sum(int(item["quantity"]) for item in items),
        )
        total_instances = sum(int(item["quantity"]) for item in items)
        last_progress_write = {"current": -1, "percent": -1.0, "time": 0.0}

        def report_progress(message: str, current: int | None = None, total: int | None = None) -> None:
            resolved_total = total if total is not None else total_instances
            resolved_current = current if current is not None else 0
            progress_percent = round((resolved_current / resolved_total) * 100, 1) if resolved_total else 0.0
            logger.info("Job %s: %s", job_id, message)
            now = time.monotonic()
            should_persist = (
                resolved_current != last_progress_write["current"]
                or abs(progress_percent - float(last_progress_write["percent"])) >= 1.0
                or now - float(last_progress_write["time"]) >= 0.75
                or resolved_current >= resolved_total
            )
            if should_persist:
                update_job(
                    job_id,
                    {
                        "message": message,
                        "progress_percent": progress_percent,
                        "progress_current": resolved_current,
                        "progress_total": resolved_total,
                    },
                )
                last_progress_write["current"] = resolved_current
                last_progress_write["percent"] = progress_percent
                last_progress_write["time"] = now

        placements = nest_parts(
            placement_inputs,
            float(sheet["width"]),
            float(sheet["height"]),
            progress_callback=report_progress,
        )
        sheet_area = float(sheet["width"]) * float(sheet["height"])
        used_area = sum(item.area for item in placements)
        waste_area = max(sheet_area - used_area, 0.0)
        sheet_cost = float(sheet["cost"])
        cost_per_area = sheet_cost / sheet_area if sheet_area else 0.0

        placements_payload = [
            {
                "part_id": item.part_id,
                "part_name": item.part_name,
                "instance_index": item.instance_index,
                "rotation_deg": round(item.rotation_deg, 2),
                "x": round(item.x, 2),
                "y": round(item.y, 2),
                "width": round(item.width, 2),
                "height": round(item.height, 2),
                "area": round(item.area, 2),
                "part_cost": round(item.area * cost_per_area, 2),
            }
            for item in placements
        ]
        metrics = {
            "sheet_area": round(sheet_area, 2),
            "used_area": round(used_area, 2),
            "waste_area": round(waste_area, 2),
            "used_percent": round((used_area / sheet_area) * 100, 2) if sheet_area else 0.0,
            "waste_percent": round((waste_area / sheet_area) * 100, 2) if sheet_area else 0.0,
            "sheet_cost": round(sheet_cost, 2),
            "used_cost": round(used_area * cost_per_area, 2),
            "waste_cost": round(waste_area * cost_per_area, 2),
        }

        svg_path = job_folder / "preview.svg"
        dxf_path = job_folder / "nested-sheet.dxf"
        render_svg_preview(svg_path, float(sheet["width"]), float(sheet["height"]), placements)
        export_nested_dxf(dxf_path, float(sheet["width"]), float(sheet["height"]), placements)
        logger.info(
            "Completed nesting job %s. Used %.2f%%, waste %.2f%%, placements=%s.",
            job_id,
            metrics["used_percent"],
            metrics["waste_percent"],
            len(placements),
        )
        update_job(
            job_id,
            {
                "status": "completed",
                "message": "Vnorenie bolo dokoncene.",
                "progress_percent": 100,
                "progress_current": total_instances,
                "progress_total": total_instances,
                "metrics_json": json_dumps(metrics, ensure_ascii=False),
                "result_json": json_dumps({"placements": placements_payload}, ensure_ascii=False),
                "svg_preview_path": _relative_to_repo(svg_path),
                "dxf_output_path": _relative_to_repo(dxf_path),
                "finished_at": utc_now(),
            },
        )
    except Exception as exc:
        logger.exception("Nesting job %s failed: %s", job_id, exc)
        update_job(
            job_id,
            {
                "status": "failed",
                "message": "Vnorenie zlyhalo.",
                "error_text": str(exc),
                "finished_at": utc_now(),
            },
        )


def get_jobs_response() -> list[dict[str, object]]:
    return [_job_to_response(item) for item in list_jobs()]


def get_job_response(job_id: str) -> dict[str, object] | None:
    row = get_job(job_id)
    return _job_to_response(row) if row else None


def _render_part_preview(
    path: Path,
    loops: list[list[tuple[float, float]]],
    width: float,
    height: float,
    label: str,
) -> None:
    translated_loops = [[(x + 10.0, y + 10.0) for x, y in loop] for loop in loops]

    class PreviewPlacement:
        def __init__(self) -> None:
            self.loops = translated_loops
            self.x = 10.0
            self.y = 10.0
            self.width = width
            self.height = height
            self.part_name = label
            self.polygon = Polygon(translated_loops[0])

    render_svg_preview(path, max(width + 20, 100), max(height + 20, 100), [PreviewPlacement()])
