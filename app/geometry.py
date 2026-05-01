from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import ezdxf
from shapely import affinity
from shapely.geometry import LineString, Polygon, box
from shapely.ops import polygonize, unary_union


def _sample_arc(
    center: tuple[float, float],
    radius: float,
    start_deg: float,
    end_deg: float,
    segment_count: int = 48,
) -> list[tuple[float, float]]:
    start = math.radians(start_deg)
    end = math.radians(end_deg)
    if end <= start:
        end += math.tau
    step_count = max(12, int(segment_count * abs(end - start) / math.tau))
    step = (end - start) / step_count
    return [
        (center[0] + radius * math.cos(start + step * index), center[1] + radius * math.sin(start + step * index))
        for index in range(step_count + 1)
    ]


def _sample_ellipse(entity: object, segment_count: int = 96) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for vertex in entity.flattening(distance=0.5, segments=segment_count):
        points.append((vertex.x, vertex.y))
    return points


def _entity_to_lines(entity: object) -> list[LineString]:
    dxftype = entity.dxftype()
    if dxftype == "LINE":
        start = entity.dxf.start
        end = entity.dxf.end
        return [LineString([(start.x, start.y), (end.x, end.y)])]
    if dxftype == "LWPOLYLINE":
        points = [(point[0], point[1]) for point in entity.get_points("xy")]
        if entity.closed and points and points[0] != points[-1]:
            points.append(points[0])
        return [LineString(points)] if len(points) >= 2 else []
    if dxftype == "POLYLINE":
        points = [(vertex.dxf.location.x, vertex.dxf.location.y) for vertex in entity.vertices]
        if entity.is_closed and points and points[0] != points[-1]:
            points.append(points[0])
        return [LineString(points)] if len(points) >= 2 else []
    if dxftype == "ARC":
        return [LineString(_sample_arc((entity.dxf.center.x, entity.dxf.center.y), entity.dxf.radius, entity.dxf.start_angle, entity.dxf.end_angle))]
    if dxftype == "CIRCLE":
        return [LineString(_sample_arc((entity.dxf.center.x, entity.dxf.center.y), entity.dxf.radius, 0, 360))]
    if dxftype == "ELLIPSE":
        points = _sample_ellipse(entity)
        if points and points[0] != points[-1]:
            points.append(points[0])
        return [LineString(points)] if len(points) >= 2 else []
    if dxftype == "SPLINE":
        points = [(vertex.x, vertex.y) for vertex in entity.flattening(distance=0.5)]
        if points and points[0] != points[-1]:
            points.append(points[0])
        return [LineString(points)] if len(points) >= 2 else []
    return []


@dataclass(slots=True)
class PartGeometry:
    polygon: Polygon
    normalized_polygon: Polygon
    width: float
    height: float
    area: float
    loops: list[list[tuple[float, float]]]


def load_part_geometry(path: Path) -> PartGeometry:
    document = ezdxf.readfile(path)
    modelspace = document.modelspace()
    lines: list[LineString] = []
    for entity in modelspace:
        lines.extend(_entity_to_lines(entity))

    if not lines:
        raise ValueError(f"DXF file {path.name} does not contain supported 2D geometry.")

    polygons = list(polygonize(lines))
    if not polygons:
        merged_lines = unary_union(lines)
        bounds = merged_lines.bounds
        polygon = box(bounds[0], bounds[1], bounds[2], bounds[3])
    else:
        polygon = unary_union(polygons)
        if polygon.geom_type == "MultiPolygon":
            polygon = max(polygon.geoms, key=lambda item: item.area)

    min_x, min_y, max_x, max_y = polygon.bounds
    normalized = affinity.translate(polygon, xoff=-min_x, yoff=-min_y)
    loops = [[(float(x), float(y)) for x, y in normalized.exterior.coords]]
    for interior in normalized.interiors:
        loops.append([(float(x), float(y)) for x, y in interior.coords])
    return PartGeometry(
        polygon=polygon,
        normalized_polygon=normalized,
        width=float(max_x - min_x),
        height=float(max_y - min_y),
        area=float(polygon.area),
        loops=loops,
    )


def rotate_normalized(polygon: Polygon, angle: float) -> Polygon:
    rotated = affinity.rotate(polygon, angle, origin=(0, 0))
    min_x, min_y, _, _ = rotated.bounds
    return affinity.translate(rotated, xoff=-min_x, yoff=-min_y)
