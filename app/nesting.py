from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import ezdxf
import numpy as np
import pyclipr
from shapely import affinity
from shapely.geometry import MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union

from .config import EDGE_CLEARANCE_MM, PART_CLEARANCE_MM, ROTATION_STEP_DEG
from .geometry import PartGeometry, load_part_geometry, rotate_normalized


@dataclass(slots=True)
class PlacementInput:
    part_id: str
    name: str
    dxf_path: Path
    quantity: int


@dataclass(slots=True)
class PlacementResult:
    part_id: str
    part_name: str
    instance_index: int
    rotation_deg: float
    x: float
    y: float
    width: float
    height: float
    area: float
    polygon: Polygon
    loops: list[list[tuple[float, float]]]


def _polygon_list(geometry: Polygon | MultiPolygon) -> list[Polygon]:
    if geometry.is_empty:
        return []
    if isinstance(geometry, MultiPolygon):
        return [polygon for polygon in geometry.geoms if not polygon.is_empty and polygon.area > 0]
    return [geometry] if geometry.area > 0 else []


def _shell_polygon(polygon: Polygon) -> Polygon:
    return Polygon(polygon.exterior.coords)


def _to_numpy_path(polygon: Polygon) -> np.ndarray:
    return np.asarray(polygon.exterior.coords[:-1], dtype=float)


def _paths_to_polygons(paths: list[np.ndarray]) -> list[Polygon]:
    polygons: list[Polygon] = []
    for path in paths:
        if len(path) < 3:
            continue
        polygon = Polygon(path)
        if not polygon.is_empty and polygon.area > 0:
            polygons.append(polygon.buffer(0))
    return polygons


def _forbidden_region(obstacle: Polygon, moving_pattern: Polygon) -> Polygon | MultiPolygon:
    paths = pyclipr.minkowskiSum(-_to_numpy_path(moving_pattern), _to_numpy_path(obstacle), True)
    polygons = _paths_to_polygons(paths)
    if not polygons:
        return Polygon()
    return unary_union(polygons)


def _ifp_candidates(
    placement_space: Polygon,
    rotated_width: float,
    rotated_height: float,
) -> list[tuple[float, float]]:
    min_x, min_y, max_x, max_y = placement_space.bounds
    usable_width = max(0.0, max_x - min_x - rotated_width)
    usable_height = max(0.0, max_y - min_y - rotated_height)
    candidates = {
        (round(min_x, 3), round(min_y, 3)),
        (round(min_x + usable_width, 3), round(min_y, 3)),
        (round(min_x, 3), round(min_y + usable_height, 3)),
        (round(min_x + usable_width, 3), round(min_y + usable_height, 3)),
    }
    if usable_width > 0 and usable_height > 0:
        candidates.add((round(min_x + usable_width / 2, 3), round(min_y + usable_height / 2, 3)))
    return sorted(candidates, key=lambda item: (item[1], item[0]))


def _nfp_candidates(
    forbidden_union: Polygon | MultiPolygon,
    placement_space: Polygon,
    rotated_width: float,
    rotated_height: float,
) -> list[tuple[float, float]]:
    candidates = set(_ifp_candidates(placement_space, rotated_width, rotated_height))
    if forbidden_union.is_empty:
        return sorted(candidates, key=lambda item: (item[1], item[0]))

    polygons = _polygon_list(forbidden_union)
    for polygon in polygons:
        coords = list(polygon.exterior.coords)
        sample_step = max(1, len(coords) // 48)
        for x, y in coords[::sample_step]:
            candidates.add((round(float(x), 3), round(float(y), 3)))
        min_x, min_y, max_x, max_y = polygon.bounds
        candidates.add((round(min_x, 3), round(min_y, 3)))
        candidates.add((round(max_x, 3), round(min_y, 3)))
        candidates.add((round(min_x, 3), round(max_y, 3)))
        candidates.add((round(max_x, 3), round(max_y, 3)))

    filtered: list[tuple[float, float]] = []
    min_x, min_y, max_x, max_y = placement_space.bounds
    max_anchor_x = max_x - rotated_width
    max_anchor_y = max_y - rotated_height
    for x, y in candidates:
        if x < min_x or y < min_y or x > max_anchor_x or y > max_anchor_y:
            continue
        filtered.append((x, y))
    return sorted(set(filtered), key=lambda item: (item[1], item[0]))


def _clone_loops(loops: list[list[tuple[float, float]]], xoff: float, yoff: float, angle: float) -> list[list[tuple[float, float]]]:
    transformed: list[list[tuple[float, float]]] = []
    radians = math.radians(angle)
    cos_a = math.cos(radians)
    sin_a = math.sin(radians)
    all_points: list[tuple[float, float]] = []
    for loop in loops:
        points: list[tuple[float, float]] = []
        for x, y in loop:
            rotated_x = x * cos_a - y * sin_a
            rotated_y = x * sin_a + y * cos_a
            points.append((rotated_x, rotated_y))
            all_points.append((rotated_x, rotated_y))
        transformed.append(points)
    min_x = min(point[0] for point in all_points)
    min_y = min(point[1] for point in all_points)
    return [
        [(point_x - min_x + xoff, point_y - min_y + yoff) for point_x, point_y in loop]
        for loop in transformed
    ]


def _compactness_score(
    placed: list[PlacementResult],
    candidate: Polygon,
    candidate_area: float,
) -> tuple[float, float, float, float]:
    min_x, min_y, max_x, max_y = candidate.bounds
    if placed:
        min_x = min(min_x, *(item.polygon.bounds[0] for item in placed))
        min_y = min(min_y, *(item.polygon.bounds[1] for item in placed))
        max_x = max(max_x, *(item.polygon.bounds[2] for item in placed))
        max_y = max(max_y, *(item.polygon.bounds[3] for item in placed))

    bbox_area = (max_x - min_x) * (max_y - min_y)
    occupied_area = sum(item.area for item in placed) + candidate_area
    slack = bbox_area - occupied_area
    return (bbox_area, slack, max_y, max_x)


def _valid_anchor(
    translated: Polygon,
    placement_space: Polygon,
    forbidden_union: Polygon | MultiPolygon,
) -> bool:
    if not placement_space.covers(translated):
        return False
    anchor = Point(translated.bounds[0], translated.bounds[1])
    if not forbidden_union.is_empty and forbidden_union.buffer(-1e-6).contains(anchor):
        return False
    return True


def nest_parts(
    placements: list[PlacementInput],
    sheet_width: float,
    sheet_height: float,
    progress_callback: Callable[[str, int | None, int | None], None] | None = None,
) -> list[PlacementResult]:
    expanded: list[tuple[PlacementInput, int]] = []
    for item in placements:
        for index in range(item.quantity):
            expanded.append((item, index + 1))

    geometries: dict[str, PartGeometry] = {
        item.part_id: load_part_geometry(item.dxf_path) for item, _ in expanded
    }
    expanded.sort(
        key=lambda value: geometries[value[0].part_id].area,
        reverse=True,
    )
    total_parts = len(expanded)
    if progress_callback is not None:
        progress_callback(f"Priprava vypoctu pre {total_parts} instancii dielov.", 0, total_parts)

    placed: list[PlacementResult] = []
    sheet_polygon = box(
        EDGE_CLEARANCE_MM,
        EDGE_CLEARANCE_MM,
        sheet_width - EDGE_CLEARANCE_MM,
        sheet_height - EDGE_CLEARANCE_MM,
    )
    placement_space = sheet_polygon.buffer(-(PART_CLEARANCE_MM / 2), join_style="mitre")

    for sequence_index, (item, instance_index) in enumerate(expanded, start=1):
        geometry = geometries[item.part_id]
        if progress_callback is not None:
            progress_callback(
                f"Ukladam {sequence_index}/{total_parts}: {item.name} #{instance_index} "
                f"({geometry.width:.1f} x {geometry.height:.1f} mm, plocha {geometry.area:.1f}).",
                sequence_index - 1,
                total_parts,
            )
        best_candidate: PlacementResult | None = None
        best_score: tuple[float, float, float, float] | None = None
        candidate_angles = list(range(0, 360, ROTATION_STEP_DEG))

        for angle in candidate_angles:
            rotated = rotate_normalized(geometry.normalized_polygon, angle)
            rotated_shell = _shell_polygon(rotated)
            moving_pattern = rotated_shell.buffer(PART_CLEARANCE_MM / 2, join_style="mitre")
            width = rotated.bounds[2] - rotated.bounds[0]
            height = rotated.bounds[3] - rotated.bounds[1]
            forbidden_shapes: list[Polygon] = []
            for existing in placed:
                obstacle = _shell_polygon(existing.polygon).buffer(PART_CLEARANCE_MM / 2, join_style="mitre")
                forbidden = _forbidden_region(obstacle, moving_pattern)
                forbidden_shapes.extend(_polygon_list(forbidden))
            forbidden_union = unary_union(forbidden_shapes) if forbidden_shapes else Polygon()
            candidate_points = _nfp_candidates(forbidden_union, placement_space, width, height)
            for x, y in candidate_points:
                translated = affinity.translate(rotated, xoff=x, yoff=y)
                if translated.bounds[2] > sheet_width - EDGE_CLEARANCE_MM or translated.bounds[3] > sheet_height - EDGE_CLEARANCE_MM:
                    continue
                if translated.bounds[0] < EDGE_CLEARANCE_MM or translated.bounds[1] < EDGE_CLEARANCE_MM:
                    continue
                if not _valid_anchor(translated, placement_space, forbidden_union):
                    continue
                if any(translated.buffer(PART_CLEARANCE_MM / 2, join_style="mitre").intersects(_shell_polygon(existing.polygon).buffer(PART_CLEARANCE_MM / 2, join_style="mitre")) for existing in placed):
                    continue

                score = _compactness_score(placed, translated, geometry.area)
                if best_score is None or score < best_score:
                    best_score = score
                    best_candidate = PlacementResult(
                        part_id=item.part_id,
                        part_name=item.name,
                        instance_index=instance_index,
                        rotation_deg=float(angle),
                        x=float(translated.bounds[0]),
                        y=float(translated.bounds[1]),
                        width=float(width),
                        height=float(height),
                        area=float(geometry.area),
                        polygon=translated,
                        loops=_clone_loops(geometry.loops, translated.bounds[0], translated.bounds[1], angle),
                    )

        if best_candidate is None:
            raise ValueError(f"Part {item.name} cannot be placed on the selected sheet.")

        placed.append(best_candidate)
        if progress_callback is not None:
            progress_callback(
                f"Ulozene {sequence_index}/{total_parts}: {item.name} #{instance_index} "
                f"na x={best_candidate.x:.1f}, y={best_candidate.y:.1f}, rot={best_candidate.rotation_deg:.0f}°.",
                sequence_index,
                total_parts,
            )

    return placed


def export_nested_dxf(path: Path, sheet_width: float, sheet_height: float, placements: list[PlacementResult]) -> None:
    document = ezdxf.new("R2010")
    modelspace = document.modelspace()
    modelspace.add_lwpolyline(
        [(0, 0), (sheet_width, 0), (sheet_width, sheet_height), (0, sheet_height), (0, 0)],
        dxfattribs={"layer": "SHEET"},
    )
    for placement in placements:
        for index, loop in enumerate(placement.loops):
            modelspace.add_lwpolyline(
                loop,
                format="xy",
                dxfattribs={"layer": f"PART_{placement.part_id.upper()}_{index}"},
                close=True,
            )
    document.saveas(path)


def render_svg_preview(path: Path, sheet_width: float, sheet_height: float, placements: list[PlacementResult]) -> None:
    colors = ["#395b50", "#d6843b", "#d14f4f", "#5a6fb3", "#7b58a6", "#3b8f8b"]
    scale = 800 / max(sheet_width, sheet_height)
    width = max(400, int(sheet_width * scale))
    height = max(300, int(sheet_height * scale))
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {sheet_width} {sheet_height}" width="{width}" height="{height}">',
        '<rect x="0" y="0" width="100%" height="100%" fill="#f3ead9" />',
        f'<rect x="0" y="0" width="{sheet_width}" height="{sheet_height}" fill="#f7f0e4" stroke="#57493b" stroke-width="1.2" />',
    ]
    for index, placement in enumerate(placements):
        fill = colors[index % len(colors)]
        exterior = " ".join(f"{x},{sheet_height - y}" for x, y in placement.loops[0])
        lines.append(f'<polygon points="{exterior}" fill="{fill}" fill-opacity="0.84" stroke="#1d1b19" stroke-width="0.8" />')
        for hole in placement.loops[1:]:
            hole_points = " ".join(f"{x},{sheet_height - y}" for x, y in hole)
            lines.append(f'<polygon points="{hole_points}" fill="#f7f0e4" stroke="#1d1b19" stroke-width="0.5" />')
        label_x = placement.x + placement.width / 2
        label_y = sheet_height - (placement.y + placement.height / 2)
        lines.append(
            f'<text x="{label_x}" y="{label_y}" font-size="9" text-anchor="middle" fill="#14110f">{placement.part_name}</text>'
        )
    if placements:
        min_x = min(item.polygon.bounds[0] for item in placements)
        min_y = min(item.polygon.bounds[1] for item in placements)
        max_x = max(item.polygon.bounds[2] for item in placements)
        max_y = max(item.polygon.bounds[3] for item in placements)
        lines.append(
            f'<rect x="{min_x}" y="{sheet_height - max_y}" width="{max_x - min_x}" height="{max_y - min_y}" '
            'fill="none" stroke="#d11a2a" stroke-width="2" stroke-dasharray="10 6" />'
        )
    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")
