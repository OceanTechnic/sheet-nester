from __future__ import annotations

import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import ezdxf
from shapely import affinity
from shapely.geometry import Polygon, box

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


@dataclass(slots=True)
class RotatedVariant:
    angle: int
    polygon: Polygon
    shell: Polygon
    footprint: Polygon
    anchor_offset_x: float
    anchor_offset_y: float
    width: float
    height: float
    footprint_width: float
    footprint_height: float
    loops: list[list[tuple[float, float]]]


@dataclass(slots=True)
class ExpandedPlacement:
    part_id: str
    name: str
    instance_index: int
    geometry: PartGeometry
    variants: list[RotatedVariant]


@dataclass(slots=True)
class CandidatePlacement:
    result: PlacementResult
    footprint: Polygon
    trimmed_footprint: Polygon
    score: tuple[float, float, float, float]


@dataclass(slots=True)
class Chromosome:
    order: list[int]
    rotations: list[int]


def _shell_polygon(polygon: Polygon) -> Polygon:
    return Polygon(polygon.exterior.coords)


def _clone_loops(
    loops: list[list[tuple[float, float]]],
    xoff: float,
    yoff: float,
    angle: float,
) -> list[list[tuple[float, float]]]:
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


def _translate_loops(
    loops: list[list[tuple[float, float]]],
    xoff: float,
    yoff: float,
) -> list[list[tuple[float, float]]]:
    return [[(point_x + xoff, point_y + yoff) for point_x, point_y in loop] for loop in loops]


def _placement_score(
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

    width = max_x - min_x
    height = max_y - min_y
    bbox_area = width * height
    occupied_area = sum(item.area for item in placed) + candidate_area
    slack = bbox_area - occupied_area
    aspect_penalty = abs(width - height)
    return (bbox_area, aspect_penalty, slack, max_y)


def _layout_score(placements: list[PlacementResult], sheet_width: float, sheet_height: float) -> tuple[float, float, float, float]:
    if not placements:
        return (float("inf"), float("inf"), float("inf"), float("inf"))
    min_x = min(item.polygon.bounds[0] for item in placements)
    min_y = min(item.polygon.bounds[1] for item in placements)
    max_x = max(item.polygon.bounds[2] for item in placements)
    max_y = max(item.polygon.bounds[3] for item in placements)
    width = max_x - min_x
    height = max_y - min_y
    bbox_area = width * height
    occupied_area = sum(item.area for item in placements)
    sheet_area = sheet_width * sheet_height
    unused_bbox_area = bbox_area - occupied_area
    sheet_penalty = max(0.0, sheet_area - occupied_area)
    return (bbox_area, abs(width - height), unused_bbox_area, sheet_penalty)


def _candidate_points(placed_footprints: list[Polygon], placement_space: Polygon) -> list[tuple[float, float]]:
    min_x, min_y, max_x, max_y = placement_space.bounds
    candidates: set[tuple[float, float]] = {
        (round(min_x, 3), round(min_y, 3)),
    }
    for footprint in placed_footprints:
        bounds = footprint.bounds
        candidates.add((round(bounds[2], 3), round(bounds[1], 3)))
        candidates.add((round(bounds[0], 3), round(bounds[3], 3)))
        candidates.add((round(bounds[2], 3), round(bounds[3], 3)))
        coords = list(footprint.exterior.coords)
        sample_step = max(1, len(coords) // 12)
        for x, y in coords[::sample_step]:
            candidates.add((round(float(x), 3), round(float(y), 3)))

    filtered = [
        (x, y)
        for x, y in candidates
        if x >= min_x and y >= min_y and x <= max_x and y <= max_y
    ]
    return sorted(filtered, key=lambda item: (item[1], item[0]))


def _fits(
    footprint: Polygon,
    placement_space: Polygon,
    placed_trimmed_footprints: list[Polygon],
) -> bool:
    if not placement_space.covers(footprint):
        return False
    trimmed = footprint.buffer(-1e-6, join_style="mitre")
    for existing in placed_trimmed_footprints:
        if trimmed.intersects(existing):
            return False
    return True


def _populate_layout_loops(items: list[ExpandedPlacement], placements: list[PlacementResult]) -> None:
    variant_loops_by_key = {
        (item.part_id, float(variant.angle)): variant.loops
        for item in items
        for variant in item.variants
    }
    for placement in placements:
        placement.loops = _translate_loops(
            variant_loops_by_key[(placement.part_id, placement.rotation_deg)],
            placement.x,
            placement.y,
        )


def _place_part(
    expanded: ExpandedPlacement,
    variant_index: int,
    placed: list[PlacementResult],
    placed_footprints: list[Polygon],
    placed_trimmed_footprints: list[Polygon],
    placement_space: Polygon,
) -> CandidatePlacement | None:
    variant = expanded.variants[variant_index % len(expanded.variants)]
    best: CandidatePlacement | None = None

    for x, y in _candidate_points(placed_footprints, placement_space):
        xoff = x + variant.anchor_offset_x
        yoff = y + variant.anchor_offset_y
        translated_polygon = affinity.translate(variant.polygon, xoff=xoff, yoff=yoff)
        translated_footprint = affinity.translate(variant.footprint, xoff=xoff, yoff=yoff)
        if not _fits(translated_footprint, placement_space, placed_trimmed_footprints):
            continue
        trimmed_footprint = translated_footprint.buffer(-1e-6, join_style="mitre")
        score = _placement_score(placed, translated_polygon, expanded.geometry.area)
        if best is not None and score >= best.score:
            continue
        best = CandidatePlacement(
            result=PlacementResult(
                part_id=expanded.part_id,
                part_name=expanded.name,
                instance_index=expanded.instance_index,
                rotation_deg=float(variant.angle),
                x=float(translated_polygon.bounds[0]),
                y=float(translated_polygon.bounds[1]),
                width=float(variant.width),
                height=float(variant.height),
                area=float(expanded.geometry.area),
                polygon=translated_polygon,
                loops=[],
            ),
            footprint=translated_footprint,
            trimmed_footprint=trimmed_footprint,
            score=score,
        )
    return best


def _decode_layout(
    items: list[ExpandedPlacement],
    chromosome: Chromosome,
    placement_space: Polygon,
    include_loops: bool = False,
) -> list[PlacementResult] | None:
    placed: list[PlacementResult] = []
    placed_footprints: list[Polygon] = []
    placed_trimmed_footprints: list[Polygon] = []
    for item_index in chromosome.order:
        expanded = items[item_index]
        rotation_index = chromosome.rotations[item_index]
        candidate = _place_part(expanded, rotation_index, placed, placed_footprints, placed_trimmed_footprints, placement_space)
        if candidate is None:
            return None
        if include_loops:
            variant = expanded.variants[rotation_index % len(expanded.variants)]
            candidate.result.loops = _translate_loops(variant.loops, candidate.result.x, candidate.result.y)
        placed.append(candidate.result)
        placed_footprints.append(candidate.footprint)
        placed_trimmed_footprints.append(candidate.trimmed_footprint)
    return placed


def _ordered_crossover(left: list[int], right: list[int], rng: random.Random) -> list[int]:
    size = len(left)
    start, end = sorted(rng.sample(range(size), 2))
    child = [-1] * size
    child[start:end] = left[start:end]
    right_values = [value for value in right if value not in child]
    fill_index = 0
    for index in range(size):
        if child[index] == -1:
            child[index] = right_values[fill_index]
            fill_index += 1
    return child


def _mutate(chromosome: Chromosome, variant_counts: list[int], rng: random.Random) -> None:
    if len(chromosome.order) >= 2 and rng.random() < 0.45:
        left, right = rng.sample(range(len(chromosome.order)), 2)
        chromosome.order[left], chromosome.order[right] = chromosome.order[right], chromosome.order[left]
    for index, variant_count in enumerate(variant_counts):
        if variant_count > 1 and rng.random() < 0.12:
            chromosome.rotations[index] = rng.randrange(variant_count)


def _tournament(scores: list[tuple[tuple[float, float, float, float], Chromosome]], rng: random.Random) -> Chromosome:
    contenders = rng.sample(scores, min(3, len(scores)))
    return min(contenders, key=lambda item: item[0])[1]


def _initial_population(items: list[ExpandedPlacement], rng: random.Random, population_size: int) -> list[Chromosome]:
    base_order = list(range(len(items)))
    base_order.sort(key=lambda index: items[index].geometry.area, reverse=True)
    population = [Chromosome(order=base_order.copy(), rotations=[0] * len(items))]
    for _ in range(max(0, population_size - 1)):
        order = base_order.copy()
        rng.shuffle(order)
        rotations = [rng.randrange(len(item.variants)) for item in items]
        population.append(Chromosome(order=order, rotations=rotations))
    return population


def _improve_chromosome(
    items: list[ExpandedPlacement],
    chromosome: Chromosome,
    placement_space: Polygon,
    sheet_width: float,
    sheet_height: float,
) -> Chromosome:
    best = Chromosome(order=chromosome.order.copy(), rotations=chromosome.rotations.copy())
    best_layout = _decode_layout(items, best, placement_space)
    best_score = _layout_score(best_layout, sheet_width, sheet_height) if best_layout else (float("inf"),) * 4

    for index in range(len(best.order) - 1):
        trial = Chromosome(order=best.order.copy(), rotations=best.rotations.copy())
        trial.order[index], trial.order[index + 1] = trial.order[index + 1], trial.order[index]
        trial_layout = _decode_layout(items, trial, placement_space)
        if trial_layout is None:
            continue
        trial_score = _layout_score(trial_layout, sheet_width, sheet_height)
        if trial_score < best_score:
            best = trial
            best_score = trial_score
    return best


def _prepare_items(placements: list[PlacementInput]) -> list[ExpandedPlacement]:
    expanded: list[tuple[PlacementInput, int]] = []
    for item in placements:
        for instance_index in range(item.quantity):
            expanded.append((item, instance_index + 1))

    geometries: dict[str, PartGeometry] = {}
    variants_by_part_id: dict[str, list[RotatedVariant]] = {}
    for item, _ in expanded:
        if item.part_id in geometries:
            continue
        geometry = load_part_geometry(item.dxf_path)
        geometries[item.part_id] = geometry
        variants: list[RotatedVariant] = []
        seen_signatures: set[tuple[float, float]] = set()
        for angle in range(0, 360, ROTATION_STEP_DEG):
            rotated = rotate_normalized(geometry.normalized_polygon, angle)
            width = round(rotated.bounds[2] - rotated.bounds[0], 3)
            height = round(rotated.bounds[3] - rotated.bounds[1], 3)
            signature = (width, height)
            if signature in seen_signatures:
                continue
            seen_signatures.add(signature)
            shell = _shell_polygon(rotated)
            variants.append(
                RotatedVariant(
                    angle=angle,
                    polygon=rotated,
                    shell=shell,
                    footprint=shell.buffer(PART_CLEARANCE_MM / 2, join_style="mitre"),
                    anchor_offset_x=0.0,
                    anchor_offset_y=0.0,
                    width=width,
                    height=height,
                    footprint_width=0.0,
                    footprint_height=0.0,
                    loops=_clone_loops(geometry.loops, 0.0, 0.0, angle),
                )
            )
            footprint_bounds = variants[-1].footprint.bounds
            variants[-1].anchor_offset_x = -footprint_bounds[0]
            variants[-1].anchor_offset_y = -footprint_bounds[1]
            variants[-1].footprint_width = footprint_bounds[2] - footprint_bounds[0]
            variants[-1].footprint_height = footprint_bounds[3] - footprint_bounds[1]
        variants_by_part_id[item.part_id] = variants or [
            RotatedVariant(
                angle=0,
                polygon=geometry.normalized_polygon,
                shell=_shell_polygon(geometry.normalized_polygon),
                footprint=_shell_polygon(geometry.normalized_polygon).buffer(PART_CLEARANCE_MM / 2, join_style="mitre"),
                anchor_offset_x=PART_CLEARANCE_MM / 2,
                anchor_offset_y=PART_CLEARANCE_MM / 2,
                width=geometry.width,
                height=geometry.height,
                footprint_width=geometry.width + PART_CLEARANCE_MM,
                footprint_height=geometry.height + PART_CLEARANCE_MM,
                loops=geometry.loops,
            )
        ]

    expanded_items: list[ExpandedPlacement] = []
    for item, instance_index in expanded:
        expanded_items.append(
            ExpandedPlacement(
                part_id=item.part_id,
                name=item.name,
                instance_index=instance_index,
                geometry=geometries[item.part_id],
                variants=variants_by_part_id[item.part_id],
            )
        )
    return expanded_items


def _uniform_rotation_layouts(
    items: list[ExpandedPlacement],
    placement_space: Polygon,
    sheet_width: float,
    sheet_height: float,
) -> tuple[list[PlacementResult] | None, tuple[float, float, float, float]]:
    best_layout: list[PlacementResult] | None = None
    best_score = (float("inf"), float("inf"), float("inf"), float("inf"))
    variant_count = max(len(item.variants) for item in items)
    base_order = sorted(range(len(items)), key=lambda index: items[index].geometry.area, reverse=True)
    for variant_index in range(variant_count):
        chromosome = Chromosome(
            order=base_order,
            rotations=[variant_index % len(item.variants) for item in items],
        )
        layout = _decode_layout(items, chromosome, placement_space)
        if layout is None:
            continue
        score = _layout_score(layout, sheet_width, sheet_height)
        if score < best_score:
            best_layout = layout
            best_score = score
    return best_layout, best_score


def _fast_pack_identical_items(
    items: list[ExpandedPlacement],
    placement_space: Polygon,
    sheet_width: float,
    sheet_height: float,
) -> tuple[list[PlacementResult] | None, tuple[float, float, float, float]]:
    sample = items[0]
    best_layout: list[PlacementResult] | None = None
    best_score = (float("inf"), float("inf"), float("inf"), float("inf"))
    min_x, min_y, max_x, max_y = placement_space.bounds
    usable_width = max_x - min_x
    usable_height = max_y - min_y

    for variant in sample.variants:
        if variant.footprint_width <= 0 or variant.footprint_height <= 0:
            continue
        columns = max(1, int(usable_width // variant.footprint_width))
        rows = max(1, int(usable_height // variant.footprint_height))
        if columns * rows < len(items):
            continue

        placements: list[PlacementResult] = []
        for index, item in enumerate(items):
            column = index % columns
            row = index // columns
            anchor_x = min_x + column * variant.footprint_width
            anchor_y = min_y + row * variant.footprint_height
            xoff = anchor_x + variant.anchor_offset_x
            yoff = anchor_y + variant.anchor_offset_y
            translated_polygon = affinity.translate(variant.polygon, xoff=xoff, yoff=yoff)
            translated_footprint = affinity.translate(variant.footprint, xoff=xoff, yoff=yoff)
            if not placement_space.covers(translated_footprint):
                placements = []
                break
            placements.append(
                PlacementResult(
                    part_id=item.part_id,
                    part_name=item.name,
                    instance_index=item.instance_index,
                    rotation_deg=float(variant.angle),
                    x=float(translated_polygon.bounds[0]),
                    y=float(translated_polygon.bounds[1]),
                    width=float(variant.width),
                    height=float(variant.height),
                    area=float(item.geometry.area),
                    polygon=translated_polygon,
                    loops=[],
                )
            )
        if not placements:
            continue
        score = _layout_score(placements, sheet_width, sheet_height)
        if score < best_score:
            best_layout = placements
            best_score = score
    return best_layout, best_score


def nest_parts(
    placements: list[PlacementInput],
    sheet_width: float,
    sheet_height: float,
    progress_callback: Callable[[str, int | None, int | None], None] | None = None,
) -> list[PlacementResult]:
    items = _prepare_items(placements)
    total_parts = len(items)
    if total_parts == 0:
        return []

    placement_space = box(
        EDGE_CLEARANCE_MM,
        EDGE_CLEARANCE_MM,
        sheet_width - EDGE_CLEARANCE_MM,
        sheet_height - EDGE_CLEARANCE_MM,
    ).buffer(-(PART_CLEARANCE_MM / 2), join_style="mitre")

    rng = random.Random(42)
    unique_part_ids = {item.part_id for item in items}
    use_fast_mode = total_parts >= 40 or len(unique_part_ids) == 1
    population_size = min(12, max(4, total_parts // 2)) if use_fast_mode else min(8, max(4, total_parts))
    generations = min(6, max(2, total_parts // 10)) if use_fast_mode else min(4, max(2, total_parts // 4))
    total_work_units = population_size * generations + generations + max(2, max(len(item.variants) for item in items))
    completed_work_units = 0

    if progress_callback is not None:
        progress_callback(
            f"Priprava nestingu pre {total_parts} instancii.",
            completed_work_units,
            total_work_units,
        )

    if len(unique_part_ids) == 1:
        quick_layout, quick_score = _fast_pack_identical_items(items, placement_space, sheet_width, sheet_height)
    else:
        quick_layout, quick_score = _uniform_rotation_layouts(items, placement_space, sheet_width, sheet_height)
    completed_work_units += max(len(item.variants) for item in items)

    population = _initial_population(items, rng, population_size)
    variant_counts = [len(item.variants) for item in items]
    best_layout: list[PlacementResult] | None = quick_layout
    best_score: tuple[float, float, float, float] = quick_score
    best_chromosome = population[0]

    if use_fast_mode and quick_layout is not None and progress_callback is not None:
        progress_callback(
            f"Rychly rezim: predbezna obalka {quick_score[0]:.1f} mm2.",
            completed_work_units,
            total_work_units,
        )
    if len(unique_part_ids) == 1 and quick_layout is not None:
        if progress_callback is not None:
            progress_callback(
                f"Dokoncujem rychle rozlozenie {len(quick_layout)} instancii.",
                total_work_units,
                total_work_units,
            )
        _populate_layout_loops(items, quick_layout)
        return quick_layout

    for generation in range(generations):
        scored_population: list[tuple[tuple[float, float, float, float], Chromosome]] = []
        for chromosome in population:
            layout = _decode_layout(items, chromosome, placement_space)
            score = _layout_score(layout, sheet_width, sheet_height) if layout else (float("inf"),) * 4
            scored_population.append((score, chromosome))
            completed_work_units += 1
            if layout is not None and score < best_score:
                best_score = score
                best_layout = layout
                best_chromosome = Chromosome(order=chromosome.order.copy(), rotations=chromosome.rotations.copy())

        scored_population.sort(key=lambda item: item[0])
        if progress_callback is not None:
            progress_callback(
                f"Generacia {generation + 1}/{generations}: najlepsia obalka {best_score[0]:.1f} mm2.",
                completed_work_units,
                total_work_units,
            )

        improved = _improve_chromosome(items, best_chromosome, placement_space, sheet_width, sheet_height)
        improved_layout = _decode_layout(items, improved, placement_space)
        improved_score = _layout_score(improved_layout, sheet_width, sheet_height) if improved_layout else (float("inf"),) * 4
        completed_work_units += 1
        if improved_layout is not None and improved_score < best_score:
            best_score = improved_score
            best_layout = improved_layout
            best_chromosome = improved

        next_population = [
            Chromosome(order=score_item[1].order.copy(), rotations=score_item[1].rotations.copy())
            for score_item in scored_population[:2]
        ]
        while len(next_population) < population_size:
            parent_a = _tournament(scored_population, rng)
            parent_b = _tournament(scored_population, rng)
            child = Chromosome(
                order=_ordered_crossover(parent_a.order, parent_b.order, rng),
                rotations=[
                    parent_a.rotations[index] if rng.random() < 0.5 else parent_b.rotations[index]
                    for index in range(len(items))
                ],
            )
            _mutate(child, variant_counts, rng)
            next_population.append(child)
        population = next_population

    if best_layout is None:
        fallback_orders = [
            list(range(len(items))),
            sorted(range(len(items)), key=lambda index: items[index].geometry.area, reverse=True),
            sorted(range(len(items)), key=lambda index: items[index].geometry.width * items[index].geometry.height, reverse=True),
        ]
        for order in fallback_orders:
            fallback = Chromosome(order=order, rotations=[0] * len(items))
            fallback_layout = _decode_layout(items, fallback, placement_space)
            if fallback_layout is not None:
                best_layout = fallback_layout
                break
    if best_layout is None:
        raise ValueError("The selected parts cannot be placed on the selected sheet.")
    _populate_layout_loops(items, best_layout)

    if progress_callback is not None:
        progress_callback(
            f"Dokoncujem rozlozenie {len(best_layout)} instancii po {generations} generaciach.",
            total_work_units,
            total_work_units,
        )
    return best_layout


def export_nested_dxf(path: Path, sheet_width: float, sheet_height: float, placements: list[PlacementResult]) -> None:
    document = ezdxf.new("R2010")
    modelspace = document.modelspace()
    color_cycle = [3, 5, 1, 4, 6, 2, 30, 140, 170, 200]
    if "SHEET" not in document.layers:
        document.layers.add("SHEET", color=8)
    modelspace.add_lwpolyline(
        [(0, 0), (sheet_width, 0), (sheet_width, sheet_height), (0, sheet_height), (0, 0)],
        dxfattribs={"layer": "SHEET"},
    )
    for placement_index, placement in enumerate(placements):
        for index, loop in enumerate(placement.loops):
            layer_name = f"PART_{placement.part_id.upper()}_{placement_index}_{index}"
            if layer_name not in document.layers:
                document.layers.add(layer_name, color=color_cycle[placement_index % len(color_cycle)])
            modelspace.add_lwpolyline(
                loop,
                format="xy",
                dxfattribs={"layer": layer_name},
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
