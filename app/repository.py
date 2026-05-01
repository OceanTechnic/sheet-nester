from __future__ import annotations

import json
from datetime import datetime, UTC

from .database import dumps_json, execute, execute_many, fetch_all, fetch_one


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def list_parts() -> list[dict[str, object]]:
    return fetch_all("SELECT * FROM parts ORDER BY updated_at DESC")


def get_part(part_id: str) -> dict[str, object] | None:
    return fetch_one("SELECT * FROM parts WHERE id = ?", (part_id,))


def create_part(record: dict[str, object]) -> None:
    execute(
        """
        INSERT INTO parts (
            id, name, material, thickness, description, dxf_file_name, dxf_relative_path,
            svg_preview_path, area, width, height, quantity, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            record["id"],
            record["name"],
            record["material"],
            record["thickness"],
            record["description"],
            record["dxf_file_name"],
            record["dxf_relative_path"],
            record.get("svg_preview_path"),
            record.get("area"),
            record.get("width"),
            record.get("height"),
            record["quantity"],
            record["created_at"],
            record["updated_at"],
        ),
    )


def update_part(part_id: str, fields: dict[str, object]) -> None:
    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = tuple(fields.values()) + (part_id,)
    execute(f"UPDATE parts SET {assignments} WHERE id = ?", values)


def delete_part(part_id: str) -> None:
    execute("DELETE FROM parts WHERE id = ?", (part_id,))


def count_part_job_references(part_id: str) -> int:
    row = fetch_one("SELECT COUNT(*) AS ref_count FROM job_items WHERE part_id = ?", (part_id,))
    return int(row["ref_count"]) if row else 0


def list_sheets() -> list[dict[str, object]]:
    return fetch_all("SELECT * FROM sheets ORDER BY updated_at DESC")


def get_sheet(sheet_id: str) -> dict[str, object] | None:
    return fetch_one("SELECT * FROM sheets WHERE id = ?", (sheet_id,))


def create_sheet(record: dict[str, object]) -> None:
    execute(
        """
        INSERT INTO sheets (
            id, name, material, thickness, width, height, cost, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            record["id"],
            record["name"],
            record["material"],
            record["thickness"],
            record["width"],
            record["height"],
            record["cost"],
            record["created_at"],
            record["updated_at"],
        ),
    )


def update_sheet(sheet_id: str, fields: dict[str, object]) -> None:
    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = tuple(fields.values()) + (sheet_id,)
    execute(f"UPDATE sheets SET {assignments} WHERE id = ?", values)


def delete_sheet(sheet_id: str) -> None:
    execute("DELETE FROM sheets WHERE id = ?", (sheet_id,))


def count_sheet_job_references(sheet_id: str) -> int:
    row = fetch_one("SELECT COUNT(*) AS ref_count FROM jobs WHERE sheet_id = ?", (sheet_id,))
    return int(row["ref_count"]) if row else 0


def create_job(job: dict[str, object], items: list[dict[str, object]]) -> None:
    execute(
        """
        INSERT INTO jobs (
            id, status, message, progress_percent, progress_current, progress_total,
            sheet_id, sheet_snapshot, metrics_json, result_json,
            svg_preview_path, dxf_output_path, error_text, created_at, started_at, finished_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            job["id"],
            job["status"],
            job.get("message"),
            job.get("progress_percent", 0),
            job.get("progress_current", 0),
            job.get("progress_total", 0),
            job["sheet_id"],
            dumps_json(job["sheet_snapshot"]),
            job.get("metrics_json"),
            job.get("result_json"),
            job.get("svg_preview_path"),
            job.get("dxf_output_path"),
            job.get("error_text"),
            job["created_at"],
            job.get("started_at"),
            job.get("finished_at"),
        ),
    )
    execute_many(
        "INSERT INTO job_items (job_id, part_id, quantity) VALUES (?, ?, ?)",
        [(job["id"], item["part_id"], item["quantity"]) for item in items],
    )


def list_jobs() -> list[dict[str, object]]:
    return fetch_all("SELECT * FROM jobs ORDER BY created_at DESC")


def get_job(job_id: str) -> dict[str, object] | None:
    return fetch_one("SELECT * FROM jobs WHERE id = ?", (job_id,))


def get_job_items(job_id: str) -> list[dict[str, object]]:
    return fetch_all(
        """
        SELECT ji.job_id, ji.part_id, ji.quantity, p.name
        FROM job_items ji
        JOIN parts p ON p.id = ji.part_id
        WHERE ji.job_id = ?
        ORDER BY ji.id ASC
        """,
        (job_id,),
    )


def update_job(job_id: str, fields: dict[str, object]) -> None:
    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = tuple(fields.values()) + (job_id,)
    execute(f"UPDATE jobs SET {assignments} WHERE id = ?", values)


def parse_job_json(job: dict[str, object]) -> dict[str, object]:
    parsed = dict(job)
    for key in ("sheet_snapshot", "metrics_json", "result_json"):
        if parsed.get(key):
            parsed[key] = json.loads(str(parsed[key]))
        else:
            parsed[key] = None
    return parsed
