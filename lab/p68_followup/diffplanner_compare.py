"""archlux against DiffPlanner's own post-processor, on DiffPlanner's raw outputs (B14b).

DiffPlanner (Wang & Pajarola, IEEE TVCG 2025), official weights, its three stages sampled
on CPU on the first 320 RPLAN test outlines (seed 17, conditions ``b`` -> ``ncsl`` ->
``ncsla``, ``support_boundary``). The raw stage-3 boxes go to two correctors:

- **DiffPlanner**: ``output/post_processing.py`` (``main``, outline given, threshold
  18 px), the repository's own aligner;
- **archlux**: the arbitrated reading (``read_boxes``, grid 0.25 m then 0.40 m) and
  ``legalize`` with tiling, as in ``lab/archlux_by_models/box_bench.py``.

Both outputs are judged by the same polygon checks, in metres (milestone-8 scale), on the
interior rooms (balconies are exterior spaces): every room kept, no overlap, no hole
between rooms, minimum width 0.50 m, and the share of the reference region (true outline
minus the generated balcony boxes) that the rooms miss or overflow.
DiffPlanner's code has no licence file, so it is not vendored: pass its checkout.
Usage: python lab/p68_followup/diffplanner_compare.py DIFFPLANNER_DIR RAW_JSON OUT_DIR
"""

from __future__ import annotations

import copy
import csv
import importlib.util
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from archlux.data.generated import generated_scale

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "archlux_by_models"))
from box_bench import record, run_arbitrated, wilson
from diffplanner_bench import TYPES

MIN_WIDTH, TOL, HOLE_M2 = 0.50, 1e-6, 0.01
BALCONY = 4


def load_post(root: Path) -> Any:
    """Import DiffPlanner's ``post_processing`` module from its checkout."""
    folder = root / "output"
    sys.path.insert(0, str(folder))
    spec = importlib.util.spec_from_file_location("dp_post", folder / "post_processing.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reference(entry: dict[str, Any], scale: float) -> Polygon:
    """True outline minus the generated balcony boxes, in metres."""
    ring = Polygon([(p[0] * scale, p[1] * scale) for p in entry["boundary"]]).buffer(0)
    balconies = [
        box(*(v * scale for v in r["box"])) for r in entry["rooms"] if r["category"] == BALCONY
    ]
    return ring.difference(unary_union(balconies)) if balconies else ring


def judge(rooms: list[Polygon], expected: int, region: Polygon) -> dict[str, Any]:
    """Polygon checks shared by both correctors."""
    kept = sum(p.area > TOL for p in rooms)
    overlap = sum(
        rooms[i].intersection(rooms[j]).area
        for i in range(len(rooms))
        for j in range(i + 1, len(rooms))
    )
    union = unary_union([p for p in rooms if not p.is_empty])
    parts = getattr(union, "geoms", [union])
    holes = sum(Polygon(h).area > HOLE_M2 for part in parts for h in part.interiors)
    half = MIN_WIDTH / 2.0 - 1e-4
    narrow = sum(
        abs(p.buffer(-half, join_style=2).buffer(half, join_style=2).area - p.area)
        > 1e-3 * max(p.area, 1.0)
        for p in rooms
        if not p.is_empty
    )
    deviation = region.symmetric_difference(union).area / region.area
    tiling = kept == expected and overlap < TOL and holes == 0 and len(parts) == 1
    return {
        "kept": kept,
        "overlap_m2": round(overlap, 4),
        "holes": holes,
        "narrow": narrow,
        "deviation": round(deviation, 4),
        "tiling": tiling,
        "valid": tiling and narrow == 0,
    }


def diffplanner_rooms(entry: dict[str, Any], dp: Any, scale: float) -> list[Polygon] | None:
    """Interior room polygons of DiffPlanner's aligner, or None if it fails."""
    try:
        aligned = dp.main(copy.deepcopy(entry), support_boundary=True)
    except Exception:  # third-party code: any failure counts as a refusal
        return None
    out = []
    for room in aligned["rooms"]:
        if room["category"] == BALCONY:
            continue
        ring = room.get("r_boundary_aligned") or []
        out.append(
            Polygon([(x * scale, y * scale) for x, y in ring]).buffer(0)
            if len(ring) > 2
            else Polygon()
        )
    return out


def archlux_rooms(row: dict[str, Any]) -> list[Polygon] | None:
    """Interior rooms certified by archlux, cut rooms fused, in the source frame."""
    if not row["valid"]:
        return None
    ox, oy = row["drawn"].origin
    parts: dict[str, list[Polygon]] = {}
    for r in (
        r for r in row["out"].rooms if r.type != "balcony"
    ):  # rounded: float sums leave slivers between touching pieces
        corners = (round(v, 6) for v in (r.x + ox, r.y + oy, r.x + ox + r.w, r.y + oy + r.h))
        parts.setdefault(r.id.split("__")[0], []).append(box(*corners))
    return [unary_union(p) for p in parts.values()]


def mcnemar(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    """Paired comparison on one check: discordant pairs and exact two-sided p-value."""
    only_ax = sum(bool(r.get(f"ax_{key}")) and not r.get(f"dp_{key}") for r in rows)
    only_dp = sum(bool(r.get(f"dp_{key}")) and not r.get(f"ax_{key}") for r in rows)
    n, k = only_ax + only_dp, min(only_ax, only_dp)
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n) if n else 1.0
    return {"only_archlux": only_ax, "only_diffplanner": only_dp, "p_exact": round(p, 4)}


def summarize(rows: list[dict[str, Any]], prefix: str) -> dict[str, Any]:
    """Counts, Wilson intervals and median deviation of one corrector."""
    n = len(rows)
    done = [r for r in rows if r[f"{prefix}_returned"]]
    out: dict[str, Any] = {"returned": len(done)}
    for key in ("every_room", "no_overlap", "no_hole", "widths", "tiling", "valid", "valid_dev1"):
        k = sum(bool(r.get(f"{prefix}_{key}")) for r in rows)
        out[key] = [k, round(100 * k / n, 1), [round(v, 1) for v in wilson(k, n)]]
    devs = [r[f"{prefix}_deviation"] for r in done]
    out["deviation_median_pct"] = round(100 * statistics.median(devs), 2) if devs else None
    return out


def flatten(
    prefix: str, rooms: list[Polygon] | None, expected: int, region: Polygon
) -> dict[str, Any]:
    """One corrector's checks as CSV columns."""
    if rooms is None:
        return {f"{prefix}_returned": False}
    j = judge(rooms, expected, region)
    j |= {
        "every_room": j["kept"] == expected,
        "no_overlap": j["overlap_m2"] < TOL,
        "no_hole": j["holes"] == 0,
        "widths": j["narrow"] == 0,
        "valid_dev1": j["valid"] and j["deviation"] <= 0.01,
    }
    return {f"{prefix}_returned": True} | {f"{prefix}_{k}": v for k, v in j.items()}


def main() -> None:
    """Run both correctors on every raw plan; write raw rows and a summary."""
    dp = load_post(Path(sys.argv[1]))
    entries = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    out = Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    scale = generated_scale([record(e, TYPES, "dp") for e in entries])
    rows = []
    for entry, arb in zip(
        entries, run_arbitrated(entries, scale, TYPES, min_width=MIN_WIDTH), strict=True
    ):
        expected = sum(r["category"] != BALCONY for r in entry["rooms"])
        region = reference(entry, scale)
        row = {"name": entry["name"], "interior_rooms": expected, "ax_cell": arb["cell"]}
        row["ax_iou_median"] = arb["iou_median"]
        row |= flatten("ax", archlux_rooms(arb), expected, region)
        row |= flatten("dp", diffplanner_rooms(entry, dp, scale), expected, region)
        rows.append(row)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with (out / "diffplanner_compare_raw.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, restval="")
        writer.writeheader()
        writer.writerows(rows)
    summary = {
        "plans": len(rows),
        "scale_m_per_px": scale,
        "archlux": summarize(rows, "ax"),
        "diffplanner_post_processing": summarize(rows, "dp"),
        "archlux_iou_median": statistics.median(
            r["ax_iou_median"] for r in rows if r["ax_iou_median"] is not None
        ),
        "paired": {k: mcnemar(rows, k) for k in ("every_room", "tiling", "widths", "valid")},
    }
    (out / "diffplanner_compare.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
