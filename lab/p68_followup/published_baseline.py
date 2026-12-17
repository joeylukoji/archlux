"""archlux against a published post-processor: DiffPlanner's aligner (Wang & Pajarola,
IEEE TVCG 2025, ``output/post_processing.py``, function ``align_fp``).

Inputs are the repair cases of ``experiments/p65_repair_baselines.py`` (root seed 17):
90 corrupted 2 x 2 plans and 40 jittered guillotine plans of 4 to 8 rooms. DiffPlanner
works on integer pixels; plans are drawn at 20 px/m (0.05 m per pixel, every outline of
the corpus lands on whole pixels) and its thresholds are kept (18 px = 0.90 m, the RPLAN
call of ``main``). DiffPlanner's code has no licence file, so it is not vendored: pass
its checkout. Both outputs are judged by the same polygon checks (shapely, tolerance
1e-6): no overlap, no gap in the outline, every room kept, minimum areas, minimum width
(morphological opening), and the load-bearing wall uncrossed.
Usage: python lab/p68_followup/published_baseline.py DIFFPLANNER_DIR OUT_DIR
"""

from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path
from typing import Any

import numpy as np
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

import archlux as ax
from archlux.bench.repair_study import RepairCase, make_cases
from archlux.errors import ArchluxError

PX_PER_M, THRESHOLD_PX, TOL = 20.0, 18, 1e-6
TYPES = {"living_room": 0, "bedroom": 1, "kitchen": 2, "bathroom": 3, "balcony": 4}
"""DiffPlanner's room categories; any other archlux type is drawn as storage (5)."""


def load_aligner(root: Path) -> Any:
    """Import DiffPlanner's ``post_processing`` module from its checkout."""
    folder = root / "output"
    sys.path.insert(0, str(folder))
    spec = importlib.util.spec_from_file_location("dp_post", folder / "post_processing.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def diffplanner_rooms(case: RepairCase, dp: Any) -> list[Polygon]:
    """Room polygons returned by DiffPlanner's aligner, in metres."""
    rooms = case.plan.rooms
    boxes = np.array(
        [[round(v * PX_PER_M) for v in (r.x, r.y, r.x + r.w, r.y + r.h)] for r in rooms],
        dtype=np.int32,
    )
    types = np.array([TYPES.get(r.type, 5) for r in rooms], dtype=np.int32)
    edges = np.array(dp.get_adjancenies_from_boxes(boxes[:, [1, 0, 3, 2]]), dtype=np.int32)
    if edges.size == 0:
        edges = np.zeros((0, 3), dtype=np.int32)
    xs = [round(x * PX_PER_M) for x, _ in case.context.outline]
    ys = [round(y * PX_PER_M) for _, y in case.context.outline]
    x0, x1, y0 = min(xs), max(xs), min(ys)
    mid = (x0 + x1) // 2
    door = [[mid - 10, y0, 0, 1], [mid + 10, y0, 0, 1]]
    corners = [[x, y, 0, 0] for x, y in zip(xs, ys, strict=True)]
    boundary = np.array(door + corners, dtype=np.int32)
    _, _, polygons = dp.align_fp(boundary, boxes, types, edges, threshold=THRESHOLD_PX)
    out = []
    for poly in polygons:
        if poly is None or len(poly) < 3:
            out.append(Polygon())
            continue
        out.append(Polygon([(x / PX_PER_M, y / PX_PER_M) for x, y in poly]).buffer(0))
    return out


def archlux_rooms(case: RepairCase) -> list[Polygon]:
    """Room rectangles of archlux's main configuration (tiling, repair budget 4)."""
    plan = ax.legalize(case.plan, case.context, tiling=True, repair_budget=4)
    return [box(r.x, r.y, r.x + r.w, r.y + r.h) for r in plan.rooms]


def judge(case: RepairCase, rooms: list[Polygon]) -> dict[str, bool]:
    """Polygon checks shared by both methods."""
    regulation, outline = case.context.regulation, Polygon(case.context.outline)
    minimum = dict(regulation.min_areas)
    kept = len(rooms) == len(case.plan.rooms) and all(p.area > TOL for p in rooms)
    overlap = sum(
        rooms[i].intersection(rooms[j]).area
        for i in range(len(rooms))
        for j in range(i + 1, len(rooms))
    )
    union = unary_union(rooms) if rooms else Polygon()
    gap = outline.difference(union).area + union.difference(outline).area
    areas = all(
        p.area >= minimum.get(r.type, 0.0) - TOL
        for p, r in zip(rooms, case.plan.rooms, strict=True)
    )
    half = regulation.min_width / 2.0 - 1e-4
    widths = all(
        p.is_empty
        or abs(p.buffer(-half, join_style=2).buffer(half, join_style=2).area - p.area)
        < 1e-3 * max(p.area, 1.0)
        for p in rooms
    )
    walls = [LineString([w.a, w.b]) for w in case.context.structure.load_bearing_walls]
    uncrossed = all(not p.buffer(-1e-4).intersects(w) for p in rooms for w in walls)
    geometric = kept and overlap < TOL and gap < TOL
    return {
        "kept": kept,
        "no_overlap": overlap < TOL,
        "no_gap": gap < TOL,
        "areas": areas,
        "widths": widths,
        "wall": uncrossed,
        "valid_no_wall": geometric and areas and widths,
        "valid": geometric and areas and widths and uncrossed,
    }


def run(case: RepairCase, method: str, dp: Any) -> dict[str, object]:
    """One method on one case: its checks, or the refusal."""
    row: dict[str, object] = {"set": case.set, "case": case.name, "method": method}
    try:
        rooms = archlux_rooms(case) if method == "archlux" else diffplanner_rooms(case, dp)
    except (ArchluxError, ValueError, IndexError, TypeError, AttributeError) as error:
        return row | {"outcome": type(error).__name__, "valid": False, "valid_no_wall": False}
    return row | {"outcome": "returned"} | judge(case, rooms)


def main() -> None:
    """Run both methods on every case and write the raw rows and a summary table."""
    dp, out = load_aligner(Path(sys.argv[1])), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    cases = make_cases(n_two_by_two=90, n_guillotine=40, seed=17)
    rows = [run(c, m, dp) for c in cases for m in ("archlux", "diffplanner")]
    fields = ["set", "case", "method", "outcome", "kept", "no_overlap", "no_gap"]
    fields += ["areas", "widths", "wall", "valid_no_wall", "valid"]
    with (out / "published_baseline_raw.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, restval="")
        writer.writeheader()
        writer.writerows(rows)
    lines = ["| set | method | n | valid | valid, wall rule off | no overlap | no gap |"]
    lines.append("|---|---|--:|--:|--:|--:|--:|")
    for s in ("two_by_two", "guillotine"):
        for m in ("archlux", "diffplanner"):
            sub = [r for r in rows if r["set"] == s and r["method"] == m]
            count = {k: sum(bool(r.get(k)) for r in sub) for k in fields[4:]}
            lines.append(
                f"| {s} | {m} | {len(sub)} | {count['valid']} | {count['valid_no_wall']} "
                f"| {count['no_overlap']} | {count['no_gap']} |"
            )
    (out / "published_baseline.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
