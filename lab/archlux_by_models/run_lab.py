"""archlux by models: read plans from several sources, legalize them, score them out of 10.

Usage (from the repository root)::

    python lab/archlux_by_models/run_lab.py            # every case + stress test
    python lab/archlux_by_models/run_lab.py --quick    # every case, small stress test

Sources
-------
- ``claude``: plans written as SVG by Claude in one pass (``plans/claude_*.svg``).
- ``transcription``: the user's plan transcribed by hand as SVG (exact reference).
- ``raster``: the user's plan read from its pixels (``plans/user_house.webp``).
- ``rplan``: real apartments of RPLAN, as redistributed with DiffPlanner (TVCG 2025).
  Read as data only; the path is given by ``--rplan`` (not shipped in the repository).

Each base plan is also corrupted the way a generator corrupts a plan (every room edge
moved by Gaussian noise, the outline kept), and the repair is compared with the clean
plan: this is the stress test.
"""

from __future__ import annotations

import argparse
import csv
import json
import multiprocessing as mp
import sys
import time
import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from render import compare  # noqa: E402

import archlux as ax  # noqa: E402
from archlux.data.plan_polygons import RawRoom, assemble_drawn_plan  # noqa: E402
from archlux.data.svg_plans import read_svg  # noqa: E402

OUT = HERE / "results"
RPLAN_TYPES = {
    0: "living_room",
    1: "bedroom",
    2: "kitchen",
    3: "bathroom",
    4: "balcony",
    5: "storage",
}


# --------------------------------------------------------------------------- loading
def svg_cases():
    for path in sorted((HERE / "plans").glob("*.svg")):
        source = "transcription" if path.stem.startswith("user_") else "claude"
        yield {"name": path.stem, "source": source, "drawn": read_svg(path)}


def raster_case():
    from PIL import Image

    from archlux.data.raster_plans import read_raster

    rgb = np.asarray(Image.open(HERE / "plans/user_house.webp").convert("RGB"))
    labels = [
        tuple(x) for x in json.loads((HERE / "plans/user_house_labels.json").read_text())["labels"]
    ]
    t = time.perf_counter()
    reading = read_raster(rgb, labels=labels)
    return {
        "name": "user_house_raster",
        "source": "raster",
        "drawn": reading.drawn,
        "read_s": time.perf_counter() - t,
        "px_per_m": reading.px_per_m,
    }


def rplan_cases(path, count, seed=17):
    data = json.loads(Path(path).read_text())
    rng = np.random.default_rng(seed)
    picks = rng.choice(len(data), size=count * 2, replace=False)
    areas = []
    from shapely.geometry import Polygon

    for k in picks:
        areas.append(Polygon([(p[0], p[1]) for p in data[k]["boundary"]]).area)
    scale = float(np.sqrt(79.0 / np.median(areas)))  # median outline = median MSD apartment
    out = []
    for k in picks:
        entry = data[k]
        raw = [
            RawRoom(
                f"{RPLAN_TYPES[r['category']]}_{i}",
                RPLAN_TYPES[r["category"]],
                tuple((x * scale, -y * scale) for x, y in r["r_boundary"]),
                type=RPLAN_TYPES[r["category"]],
            )
            for i, r in enumerate(entry["rooms"])
        ]
        outline = tuple((p[0] * scale, -p[1] * scale) for p in entry["boundary"])
        try:
            drawn = assemble_drawn_plan(
                raw, outline=outline, regulation=ax.Regulation(min_areas=(), min_width=0.6)
            )
        except Exception:
            continue
        out.append({"name": f"rplan_{entry['name']}", "source": "rplan", "drawn": drawn})
        if len(out) == count:
            break
    return out


# --------------------------------------------------------------------------- measuring
def _grouped_areas(plan):
    areas = {}
    for r in plan.rooms:
        rid = r.id.split("__")[0]
        areas[rid] = areas.get(rid, 0.0) + r.area
    return areas


def _max_move(a, b):
    by_id = {r.id: r for r in a.rooms}
    move = 0.0
    for r in b.rooms:
        o = by_id.get(r.id)
        if o is None:
            return float("inf")
        move = max(
            move,
            abs(r.x - o.x),
            abs(r.y - o.y),
            abs(r.x + r.w - o.x - o.w),
            abs(r.y + r.h - o.y - o.h),
        )
    return move


def legalize(plan, ctx, merges):
    """Legalize with tiling; returns (output or None, error name, seconds)."""
    warnings.simplefilter("ignore")
    t = time.perf_counter()
    try:
        out = ax.legalize(plan, ctx, tiling=True, merges=merges)
        ok = out.certificate is not None and out.certificate.geometry.valid
        return (out if ok else None), ("" if ok else "NotValid"), time.perf_counter() - t
    except Exception as error:
        return None, type(error).__name__, time.perf_counter() - t


def intact(before, after, min_width, merges=()):
    """Every room kept with at least half its area, no free rectangle under the minimum width.

    The rectangles of a fused room are exempt, as in the validation: the width belongs
    to the room, and a drawn wall jog may leave one of its rectangles narrower."""
    a, b = _grouped_areas(before), _grouped_areas(after)
    if set(a) != set(b):
        return False
    if any(b[k] < 0.5 * a[k] for k in a):
        return False
    fused = {r.id for m in merges for r in m.rectangles}
    return all(min(r.w, r.h) >= min_width - 1e-6 for r in after.rooms if r.id not in fused)


def score(m):
    """Score out of 10 (see REPORT.md, "Scoring")."""
    pts = 0.0
    pts += 1.0 if m["typed_share"] >= 0.999 else 0.5 if m["typed_share"] >= 0.8 else 0.0
    pts += (
        1.0
        if m["area_error"] is None or m["area_error"] <= 0.25
        else 0.5
        if m["area_error"] <= 0.5
        else 0.0
    )
    if m["valid"]:
        pts += 4.0
        d = m["max_move_m"]
        pts += 2.0 if d <= 0.10 else 1.5 if d <= 0.30 else 1.0 if d <= 0.60 else 0.5
        pts += 1.0 if m["intact"] else 0.0
    pts += 1.0 if m["seconds"] < 10 else 0.5 if m["seconds"] < 60 else 0.0
    return round(pts, 1)


def evaluate(case):
    d = case["drawn"]
    out, error, seconds = legalize(d.plan, d.ctx, d.merges)
    declared = dict(d.declared_areas)
    errors = [abs(d.room_area(rid) - area) / area for rid, area in declared.items() if area > 0]
    typed = [r for r in d.plan.rooms if r.type != "room"]
    m = {
        "name": case["name"],
        "source": case["source"],
        "rooms": len({r.id.split("__")[0] for r in d.plan.rooms}),
        "rectangles": len(d.plan.rooms),
        "typed_share": len(typed) / len(d.plan.rooms),
        "area_error": float(np.median(errors)) if errors else None,
        "exterior": len(d.exterior),
        "notes": list(d.notes),
        "valid": out is not None,
        "error": error,
        "max_move_m": _max_move(d.plan, out) if out is not None else None,
        "intact": bool(
            out is not None and intact(d.plan, out, d.ctx.regulation.min_width, d.merges)
        ),
        "seconds": seconds + case.get("read_s", 0.0),
    }
    m["score"] = score(m)
    return m, out


# --------------------------------------------------------------------------- stress test
def corrupt(plan, sigma, rng):
    rooms = []
    for r in plan.rooms:
        dx0, dy0, dx1, dy1 = rng.normal(0.0, sigma, 4)
        x0, y0 = r.x + dx0, r.y + dy0
        x1, y1 = r.x + r.w + dx1, r.y + r.h + dy1
        if x1 - x0 < 0.05 or y1 - y0 < 0.05:
            x0, y0, x1, y1 = r.x, r.y, r.x + r.w, r.y + r.h
        rooms.append(replace(r, x=x0, y=y0, w=x1 - x0, h=y1 - y0))
    return replace(plan, rooms=tuple(rooms))


def stress_one(args):
    name, source, plan, ctx, merges, sigma, seed = args
    rng = np.random.default_rng(seed)
    noisy = corrupt(plan, sigma, rng)
    out, error, seconds = legalize(noisy, ctx, merges)
    row = {
        "name": name,
        "source": source,
        "sigma_m": sigma,
        "seed": seed,
        "valid": out is not None,
        "error": error,
        "intact": bool(out is not None and intact(plan, out, ctx.regulation.min_width, merges)),
        "move_m": round(_max_move(noisy, out), 4) if out is not None else "",
        "recovery_m": round(_max_move(plan, out), 4) if out is not None else "",
        "seconds": round(seconds, 3),
    }
    return row


def run_stress(cases, sigmas, seeds, procs):
    jobs = [
        (
            c["name"],
            c["source"],
            c["drawn"].plan,
            c["drawn"].ctx,
            c["drawn"].merges,
            s,
            7919 * j + int(s * 1000),
        )
        for c in cases
        for s in sigmas
        for j in range(seeds)
    ]
    rows = []
    with mp.get_context("fork").Pool(procs) as pool:
        pending = [pool.apply_async(stress_one, (job,)) for job in jobs]
        for job, p in zip(jobs, pending, strict=True):
            try:
                rows.append(p.get(timeout=120))
            except mp.TimeoutError:
                rows.append(
                    {
                        "name": job[0],
                        "source": job[1],
                        "sigma_m": job[5],
                        "seed": job[6],
                        "valid": False,
                        "error": "Timeout120s",
                        "intact": False,
                        "move_m": "",
                        "recovery_m": "",
                        "seconds": 120,
                    }
                )
    return rows


# --------------------------------------------------------------------------- main
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rplan", default="", help="path to DiffPlanner's data_test.json")
    parser.add_argument("--rplan-count", type=int, default=60)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--procs", type=int, default=4)
    args = parser.parse_args()
    warnings.simplefilter("ignore")
    OUT.mkdir(exist_ok=True)
    (OUT / "figures").mkdir(exist_ok=True)

    cases = [*svg_cases(), raster_case()]
    if args.rplan:
        cases += rplan_cases(args.rplan, args.rplan_count)
    results = []
    for case in cases:
        m, out = evaluate(case)
        results.append(m)
        if case["source"] != "rplan" or len([r for r in results if r["source"] == "rplan"]) <= 6:
            labels = {rid: lab for rid, lab in case["drawn"].labels if lab}
            caption = (
                f"score {m['score']}/10 · valid={m['valid']} · max move {m['max_move_m']:.2f} m"
                if m["valid"]
                else f"score {m['score']}/10 · FAILED: {m['error']}"
            )
            svg = compare(
                case["drawn"].plan,
                out,
                titles=("Input (as read)", "archlux output"),
                labels=labels,
                caption=caption,
            )
            (OUT / "figures" / f"{case['name']}.svg").write_text(svg)
        print(
            f"{m['name']:40s} {m['source']:13s} valid={m['valid']!s:5s} "
            f"move={m['max_move_m'] if m['max_move_m'] is None else round(m['max_move_m'], 3)} "
            f"score={m['score']} {m['error']}",
            flush=True,
        )
    (OUT / "cases.json").write_text(json.dumps(results, indent=1, default=str) + "\n")

    sigmas = (0.05, 0.10, 0.20, 0.40)
    seeds = 3 if args.quick else 10
    rows = run_stress(cases, sigmas, seeds, args.procs)
    with open(OUT / "stress.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print("stress rows", len(rows))


if __name__ == "__main__":
    main()
