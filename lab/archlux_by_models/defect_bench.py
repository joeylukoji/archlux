"""Sixty realistic builder plans with drafting defects: read, correct, redraw, grade.

Usage: defect_bench.py [--cases 60] [--labels oracle|none] [--no-render] [--out name]

Each case is a house of ``housegen`` (eight templates, several seeds), drawn by
``builder_style`` like the user's plan, with zero, one or two defects from ``defects``
(a bedroom, bathroom, WC, office or garage under its legal minimum). The
image is read by ``read_raster`` with the French regulation, corrected by ``legalize``
and redrawn in the same style, doors and windows included (``reconstruct``). One figure
per case shows the image beside the corrected plan, with the corrections in the caption.

Grade of a case, out of 10:

* 3 - reading: ``realistic_bench.score`` (rooms, overlap, types, phantoms) scaled to 3;
* 2 - openings: F1 of the doors and windows read against the drawn ones;
* 3 - correction: every room at or above its minimum after ``legalize``;
* 1 - certified: the corrected plan carries a valid geometry certificate;
* 1 - redrawing: every opening read is set again on the corrected walls.
"""

import argparse
import json
import statistics
import warnings
from collections import Counter
from pathlib import Path

import builder_style
import defects
import housegen
import realistic_bench as rb
import reconstruct
from shapely.geometry import LineString

import archlux as ax
from archlux.data.plan_labels import french_house_regulation
from archlux.data.raster_plans import read_raster

HERE = Path(__file__).parent
FIG = HERE / "results" / "figures" / "defects"
PX = 67
CYCLE = [
    (),
    ("small_bedroom",),
    ("small_bathroom",),
    ("small_wc",),
    ("small_office",),
    ("small_bedroom", "small_bathroom"),
    ("small_garage",),
    ("small_bathroom", "small_wc"),
]


def cases(n):
    """``n`` (template, seed, defects), every template in turn, defects in rotation."""
    out = []
    for seed in range(n):
        for template in housegen.TEMPLATES:
            names = CYCLE[(seed + len(out)) % len(CYCLE)]
            out.append((template, seed, names))
            if len(out) == n:
                return out
    return out


def build(template, seed, names, used=None):
    """The house with the defects asked. One that has no believable wall to move in this
    house is replaced by the kind of defect used least so far (``used`` counts them) that
    has one, so the benchmark keeps every kind of defect."""
    used = Counter() if used is None else used
    wanted = list(names)
    for k, name in enumerate(wanted):
        if name in {d for d, _ in defects.generate(template, seed, tuple(wanted)).defects}:
            continue
        for other in sorted(defects.DEFECTS, key=lambda d: used[d]):
            trial = (*wanted[:k], other, *wanted[k + 1 :])
            if other not in wanted and other in {
                d for d, _ in defects.generate(template, seed, trial).defects
            }:
                wanted[k] = other
                break
    house = defects.generate(template, seed, tuple(wanted))
    used.update(d for d, _ in house.defects)
    return house


def houses(n):
    used = Counter()
    return [build(*case, used) for case in cases(n)]


def violations(plan, origin):
    """Room id -> (type, axis area, minimum) of every room under its minimum."""
    rooms = reconstruct.rooms_of(plan, origin)
    return {
        rid: (kind, round(shape.area, 2), defects.MIN_AREA[kind])
        for rid, (shape, kind) in rooms.items()
        if kind in defects.MIN_AREA and shape.area < defects.MIN_AREA[kind] - 0.005
    }


def opening_match(house, reading):
    """(matched, drawn, read): same kind, centres within 0.4 m, in source metres."""
    ox, oy, _, height_px = builder_style.frame(house, PX)
    k, height = PX / reading.px_per_m, height_px / PX
    truth = [
        (
            "door" if o.kind == "entry" else o.kind,
            LineString([((x - ox) * k, (height - (y - oy)) * k) for x, y in o.edge.coords]),
        )
        for o in house.openings
    ]
    read = [(o.kind, LineString(o.ends)) for o in reading.openings]
    used = set()
    for kind, line in truth:
        near = [
            (line.centroid.distance(other.centroid), i)
            for i, (other_kind, other) in enumerate(read)
            if other_kind == kind and i not in used
        ]
        if near and min(near)[0] < 0.4:
            used.add(min(near)[1])
    return len(used), len(truth), len(read)


def corrections(reading, plan, names):
    """Caption lines: each room whose area archlux changed, before -> after."""
    before = reconstruct.rooms_of(reading.drawn.plan, reading.drawn.origin)
    after = reconstruct.rooms_of(plan, reading.drawn.origin)
    lines = []
    for rid, (shape, kind) in before.items():
        new = after[rid][0].area if rid in after else 0.0
        if abs(new - shape.area) > 0.05:
            floor = defects.MIN_AREA.get(kind)
            why = f" (minimum {floor:g})" if floor and shape.area < floor else ""
            title = reconstruct._title(names.get(rid, rid))
            lines.append(f"{title}: {shape.area:.2f} -> {new:.2f} m2{why}")
    return lines


def run(house, labels_mode):
    rgb = rb.load(house, PX)
    labels = rb.oracle_labels(house, PX) if labels_mode == "oracle" else ()
    reading = read_raster(
        rgb, labels=labels, px_per_m=None if labels else PX, regulation=french_house_regulation()
    )
    drawn = reading.drawn
    before = violations(drawn.plan, drawn.origin)
    plan = ax.legalize(drawn.plan, drawn.ctx, tiling=True, merges=drawn.merges)
    certified = bool(plan.certificate and plan.certificate.geometry.valid)
    after = violations(plan, drawn.origin)
    m = rb.evaluate(house, reading, PX, rgb.shape[:2], certified)
    hit, truth, read = opening_match(house, reading)
    redrawn = len(reconstruct.house_of(reading, plan).openings)
    names = dict(drawn.labels)
    lines = corrections(reading, plan, names)
    tag = ", ".join(f"{d} ({r})" for d, r in house.defects) or "none"
    lines = [
        f"Defects injected: {tag}. Rooms under minimum read: {len(before)}, after archlux: {len(after)}.",
        *lines,
    ]
    reconstruct.figure(
        rgb,
        reading,
        plan,
        FIG / f"{house.name}.svg",
        f"{house.name}: left the plan drawn, right archlux's certified correction (doors and windows redrawn).",
        lines,
    )
    f1 = 2 * hit / max(1, truth + read)
    grade = (
        0.3 * m["score"] + 2 * f1 + (3.0 if not after else 0.0) + certified + redrawn / max(1, read)
    )
    return {
        "plan": house.name,
        "defects": house.defects,
        "reading": m["score"],
        "rooms": f"{m['found']}/{m['rooms']}",
        "openings": f"{hit}/{truth} (read {read})",
        "opening_f1": round(f1, 3),
        "under_min_before": before,
        "under_min_after": after,
        "certified": certified,
        "redrawn": f"{redrawn}/{read}",
        "corrections": lines[1:],
        "score": round(grade, 2),
    }


def main():
    warnings.simplefilter("ignore")
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=int, default=60)
    parser.add_argument("--labels", default="oracle")
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--only", default="")
    parser.add_argument("--out", default="defects")
    args = parser.parse_args()
    FIG.mkdir(parents=True, exist_ok=True)
    plans = houses(args.cases)
    plans = [h for h in plans if not args.only or h.name.startswith(tuple(args.only.split(",")))]
    if not args.no_render:
        rb.render(plans, PX)
    results = []
    for house in plans:
        try:
            r = run(house, args.labels)
        except Exception as exc:
            r = {"plan": house.name, "score": 0.0, "error": f"{type(exc).__name__}: {exc}"[:300]}
        results.append(r)
        print(
            f"{r['plan']:34} {r['score']:5}  "
            + (
                f"read={r['reading']} rooms={r['rooms']} open={r['openings']} "
                f"under-min {len(r['under_min_before'])}->{len(r['under_min_after'])} "
                f"cert={r['certified']} redrawn={r['redrawn']}"
                if "error" not in r
                else r["error"]
            )
        )
    print(f"MEAN {statistics.mean(r['score'] for r in results):.2f} / 10 over {len(results)} plans")
    (HERE / "results" / f"{args.out}.json").write_text(
        json.dumps(results, indent=1, ensure_ascii=False) + "\n"
    )


if __name__ == "__main__":
    main()
