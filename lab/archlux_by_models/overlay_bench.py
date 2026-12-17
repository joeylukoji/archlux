"""Overlay test: archlux's corrected plan laid over the plan drawn, room by room.

Usage: overlay_bench.py [--cases 60]

For each plan of ``defect_bench`` (the images must already be rendered by it), the
image is read, legalized and certified; then every room of the corrected plan is laid
over the room drawn (the generator's ground truth, in the same metres). A good
correction leaves the drawing where it is and moves only the rooms it must:

* rooms archlux left alone must sit on the drawing (IoU close to 1);
* the footprint of the house must not change;
* a room archlux changed must still overlap the room drawn, its area changed by the
  correction alone.

Grade of a plan, out of 10: 5 x the footprint IoU and 5 x the mean IoU of the rooms
left alone, each scaled from 0.90 (0 points) to 0.98 (full). One SVG per plan in
``results/figures/overlay``: the image faded, the rooms drawn outlined in black, the
corrected rooms over them (green when left alone, orange when changed).
"""

import argparse
import base64
import io
import json
import statistics
import warnings
from pathlib import Path

import builder_style
import defect_bench as db
import realistic_bench as rb
import reconstruct
from PIL import Image
from shapely.affinity import affine_transform
from shapely.ops import unary_union

import archlux as ax
from archlux.data.plan_labels import french_house_regulation
from archlux.data.raster_plans import read_raster

HERE = Path(__file__).parent
FIG = HERE / "results" / "figures" / "overlay"
PX = db.PX


def iou(a, b):
    union = a.union(b).area
    return a.intersection(b).area / union if union else 0.0


def truth_rooms(house, reading):
    """Interior rooms drawn, as (label, polygon) in the reading's source metres."""
    ox, oy, _, height_px = builder_style.frame(house, PX)
    k, height = PX / reading.px_per_m, height_px / PX
    # x' = (x - ox) k ; y' = (height - (y - oy)) k
    matrix = [k, 0, 0, -k, -ox * k, (height + oy) * k]
    return [(r.label, affine_transform(r.poly, matrix)) for r in house.rooms if not r.exterior]


def svg(rgb, reading, truth, after, changed, path):
    """The image faded, the rooms drawn in black, the corrected rooms coloured over them."""
    s, rows = reading.px_per_m, rgb.shape[0]

    def d(geom):
        out = []
        for poly in getattr(geom, "geoms", [geom]):
            for ring in [poly.exterior, *poly.interiors]:
                pts = " L".join(f"{x * s:.1f},{rows - y * s:.1f}" for x, y in ring.coords)
                out.append(f"M{pts}Z")
        return "".join(out)

    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, "WEBP", quality=70)
    image = base64.b64encode(buf.getvalue()).decode()
    shapes = [
        f'<path d="{d(shape)}" fill="{"#f28c28" if rid in changed else "#3cb44b"}" '
        f'fill-opacity="0.35" stroke="{"#d35400" if rid in changed else "#1e8449"}" '
        'stroke-width="2"/>'
        for rid, (shape, _) in after.items()
    ]
    drawn = [
        f'<path d="{d(poly)}" fill="none" stroke="#000" stroke-width="1.5" stroke-dasharray="6,3"/>'
        for _, poly in truth
    ]
    h, w = rgb.shape[:2]
    path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">'
        f'<image href="data:image/webp;base64,{image}" width="{w}" height="{h}" opacity="0.35"/>'
        f"{''.join(shapes)}{''.join(drawn)}</svg>\n",
        encoding="utf-8",
    )


def scaled(value):
    return 5 * min(1.0, max(0.0, (value - 0.90) / 0.08))


def run(house):
    rgb = rb.load(house, PX)
    reading = read_raster(
        rgb, labels=rb.oracle_labels(house, PX), regulation=french_house_regulation()
    )
    drawn = reading.drawn
    plan = ax.legalize(drawn.plan, drawn.ctx, tiling=True, merges=drawn.merges)
    before = reconstruct.rooms_of(drawn.plan, drawn.origin)
    after = reconstruct.rooms_of(plan, drawn.origin)
    changed = {
        rid
        for rid, (shape, _) in after.items()
        if rid not in before or before[rid][0].symmetric_difference(shape).area > 0.05
    }
    truth = truth_rooms(house, reading)
    footprint = iou(unary_union([p for _, p in truth]), unary_union([s for s, _ in after.values()]))
    best = {rid: max(iou(shape, poly) for _, poly in truth) for rid, (shape, _) in after.items()}
    alone = [v for rid, v in best.items() if rid not in changed]
    moved = [v for rid, v in best.items() if rid in changed]
    svg(rgb, reading, truth, after, changed, FIG / f"{house.name}.svg")
    mean_alone = statistics.mean(alone) if alone else 1.0
    return {
        "plan": house.name,
        "defects": house.defects,
        "certified": bool(plan.certificate and plan.certificate.geometry.valid),
        "footprint_iou": round(footprint, 4),
        "rooms_left_alone": len(alone),
        "iou_left_alone": round(mean_alone, 4),
        "worst_left_alone": round(min(alone, default=1.0), 4),
        "rooms_changed": len(moved),
        "iou_changed": round(statistics.mean(moved), 4) if moved else None,
        "score": round(scaled(footprint) + scaled(mean_alone), 2),
    }


def main():
    warnings.simplefilter("ignore")
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=int, default=60)
    args = parser.parse_args()
    FIG.mkdir(parents=True, exist_ok=True)
    results = []
    for house in db.houses(args.cases):
        r = run(house)
        results.append(r)
        print(
            f"{r['plan']:34} {r['score']:5}  footprint={r['footprint_iou']} "
            f"alone={r['rooms_left_alone']} iou={r['iou_left_alone']} "
            f"(worst {r['worst_left_alone']}) changed={r['rooms_changed']} "
            f"iou={r['iou_changed']} cert={r['certified']}"
        )
    print(f"MEAN {statistics.mean(r['score'] for r in results):.2f} / 10 over {len(results)} plans")
    (HERE / "results" / "overlay.json").write_text(json.dumps(results, indent=1) + "\n")
    (HERE / "results" / "overlay.md").write_text(table(results), encoding="utf-8")


def table(results):
    """Markdown summary: means, then one row per plan linking its figure."""
    alone = [r["iou_left_alone"] for r in results]
    changed = [r["iou_changed"] for r in results if r["iou_changed"] is not None]
    lines = [
        "# Overlay: corrected plan laid over the plan drawn",
        "",
        f"- Mean grade: **{statistics.mean(r['score'] for r in results):.2f} / 10** "
        f"over {len(results)} plans",
        f"- Footprint IoU: mean {statistics.mean(r['footprint_iou'] for r in results):.4f}, "
        f"worst {min(r['footprint_iou'] for r in results):.4f}",
        f"- Rooms left alone: {sum(r['rooms_left_alone'] for r in results)}, "
        f"mean IoU {statistics.mean(alone):.4f}",
        f"- Rooms changed: {sum(r['rooms_changed'] for r in results)}, "
        f"mean IoU {statistics.mean(changed):.4f}",
        f"- Certified: {sum(r['certified'] for r in results)}/{len(results)}",
        "",
        "| Plan | Grade | Footprint IoU | Left alone (IoU, worst) | Changed (IoU) |",
        "|---|--:|--:|--:|--:|",
    ]
    lines += [
        f"| [{r['plan']}](figures/overlay/{r['plan']}.svg) | {r['score']} | "
        f"{r['footprint_iou']} | {r['rooms_left_alone']} ({r['iou_left_alone']}, "
        f"{r['worst_left_alone']}) | {r['rooms_changed']} ({r['iou_changed']}) |"
        for r in results
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
