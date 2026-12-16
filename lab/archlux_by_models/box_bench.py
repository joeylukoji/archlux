"""Score a box generator's raw plans with the milestone-8 benchmark (HouseDiffusion).

Shared by ``diffplanner_bench.py`` and ``graph2plan_bench.py``: both generators give one
axis-aligned box per room, conditioned on an RPLAN outline, and both are read from the
same JSON layout, a list of entries::

    {"name": str, "boundary": [[x, y, ...], ...], "rooms": [{"category": int,
     "box": [x0, y0, x1, y1]}, ...]}

in the generator's pixel units. Only the category table and the labels differ. The raw
boxes are used as generated, before any aligner of the generator's own repository, so
archlux is the only corrector.
"""

import csv
import statistics
import time
import warnings
from pathlib import Path

from render import compare

import archlux as ax
from archlux.bench.generation import FIELDS, evaluate_generated, summarize_generation
from archlux.data.generated import generated_scale
from archlux.data.generated_boxes import read_boxes

OUT = Path(__file__).parent / "results"
CELLS = (0.25, 0.40)
HOUSEDIFFUSION_HEADER = (
    "HouseDiffusion (CVPR 2023), official weights `model250000.pt`, RPLAN, **1000 steps** "
    "without respacing."
)


def record(entry, types, prefix):
    """One entry in the JSONL layout of milestone 8 (``archlux.data.generated``)."""
    pieces = []
    for room in entry["rooms"]:
        x0, y0, x1, y1 = room["box"]
        corners = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
        pieces.append({"type": types[room["category"]], "coins": corners})  # lang-ok: vendor key
    programme = [p["type"] for p in pieces]  # lang-ok: vendor key
    return {"id": f"{prefix}_{entry['name']}", "programme": programme, "pieces": pieces}  # lang-ok


def true_outline_plan(entry, scale, min_width, types):
    """The raw boxes against the outline the model was conditioned on."""
    rooms = tuple(
        ax.Room(
            id=f"{types[r['category']]}_{i}",
            type=types[r["category"]],
            x=r["box"][0] * scale,
            y=r["box"][1] * scale,
            w=(r["box"][2] - r["box"][0]) * scale,
            h=(r["box"][3] - r["box"][1]) * scale,
        )
        for i, r in enumerate(entry["rooms"])
    )
    outline = tuple((p[0] * scale, p[1] * scale) for p in entry["boundary"])
    plan = ax.Plan(rooms=rooms, walls=(), openings=(), outline=outline)
    ctx = ax.Context(
        structure=ax.Structure(load_bearing_walls=()),
        orientation=ax.Orientation(deg=0.0),
        regulation=ax.Regulation(min_areas=(), min_width=min_width),
        program=tuple(sorted({r.type for r in rooms})),
        outline=outline,
    )
    return plan, ctx


def run_true_outline(entries, scale, types, min_width=0.5):
    """Validity, intactness and displacement per repair budget, against the true outline."""
    table = {}
    for budget in (0, 4, 8, 16):
        valid, intact, moves, times = 0, 0, [], []
        for entry in entries:
            plan, ctx = true_outline_plan(entry, scale, min_width, types)
            start = time.perf_counter()
            try:
                out = ax.legalize(plan, ctx, tiling=True, repair_budget=budget)
            except Exception:
                times.append(time.perf_counter() - start)
                continue
            times.append(time.perf_counter() - start)
            if out.certificate is None or not out.certificate.geometry.valid:
                continue
            valid += 1
            moves.append(out.certificate.geometry.max_displacement)
            before = {r.id: r.area for r in plan.rooms}
            kept = {r.id: r for r in out.rooms}
            if set(kept) == set(before) and all(
                kept[k].area >= 0.5 * a and min(kept[k].w, kept[k].h) >= min_width - 1e-6
                for k, a in before.items()
            ):
                intact += 1
        table[budget] = (valid, intact, moves, statistics.median(times))
    return table


def room_ious(rooms, outline, out, origin):
    """IoU between each interior room as generated (clipped to the outline) and as certified."""
    from shapely.geometry import Polygon, box
    from shapely.ops import unary_union

    ring = Polygon(outline)
    final = {}
    for r in out.rooms:
        x, y = r.x + origin[0], r.y + origin[1]
        final.setdefault(r.id.split("__")[0], []).append(box(x, y, x + r.w, y + r.h))
    ious = []
    for i, (room_type, b) in enumerate(rooms):
        rid = f"{room_type}_{i}"
        if room_type == "balcony":
            continue
        drawn = box(*b).intersection(ring)
        got = unary_union(final[rid]) if rid in final else Polygon()
        union = drawn.union(got).area
        ious.append(drawn.intersection(got).area / union if union else 0.0)
    return ious


def wilson(k, n, z=1.96):
    """95 % Wilson interval of a proportion, in percent."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / (1 + z * z / n)
    return 100 * (centre - half), 100 * (centre + half)


def attempt(rooms, outline, regulation, keep_outline, cell):
    """One arbitration and legalization: (drawn, output, valid, error name)."""
    drawn = None
    try:
        drawn = read_boxes(
            rooms, outline, regulation=regulation, keep_outline=keep_outline, cell_m=cell
        )
        out = ax.legalize(drawn.plan, drawn.ctx, tiling=True, merges=drawn.merges)
    except Exception as exc:
        return drawn, None, False, type(exc).__name__
    valid = out.certificate is not None and out.certificate.geometry.valid
    return drawn, out, valid, "" if valid else "NotValid"


def run_arbitrated(entries, scale, types, min_width=0.5, keep_outline=False):
    """Boxes arbitrated on pixels by ``read_boxes``, then legalized with tiling."""
    rows = []
    for entry in entries:
        rooms = [(types[r["category"]], tuple(v * scale for v in r["box"])) for r in entry["rooms"]]
        outline = [(p[0] * scale, p[1] * scale) for p in entry["boundary"]]
        regulation = ax.Regulation(min_areas=(), min_width=min_width)
        start = time.perf_counter()
        for cell in CELLS:  # a coarser grid when the 0.25 m one does not certify
            drawn, out, valid, error = attempt(rooms, outline, regulation, keep_outline, cell)
            if valid:
                break
        kept = len({r.id.split("__")[0] for r in drawn.plan.rooms}) + len(drawn.exterior)
        kept = kept if drawn else 0
        ious = room_ious(rooms, outline, out, drawn.origin) if valid else []
        rows.append(
            {
                "name": entry["name"],
                "rooms": len(rooms),
                "cell": cell if valid else None,
                "kept": kept,
                "valid": valid,
                "error": error,
                "move_m": out.certificate.geometry.max_displacement if valid else None,
                "seconds": time.perf_counter() - start,
                "iou_median": statistics.median(ious) if ious else None,
                "iou_min": min(ious) if ious else None,
                "drawn": drawn,
                "out": out if valid else None,
            }
        )
    return rows


def milestone8(entries, types, *, label, prefix, header):
    """Milestone-8 protocol (outline = bounding box of the rooms); writes the raw CSV."""
    rows = [record(e, types, prefix) for e in entries]
    scale = generated_scale(rows)
    records, rejections = [], {}
    for plan_json in rows:
        result = evaluate_generated(plan_json, scale, legalize=ax.legalize)
        if isinstance(result, str):
            rejections[result] = rejections.get(result, 0) + 1
        else:
            records += [{k: str(v) for k, v in r.items()} for r in result]
    with (OUT / f"{label}_raw.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(records)
    summary = summarize_generation(records, scale, rejections).replace(
        HOUSEDIFFUSION_HEADER, header
    )
    return summary, scale, rejections


def arbitrated_table(arbitrated):
    """Markdown table of the arbitrated runs, one row per plan."""
    lines = [
        "",
        "## Arbitrated by `read_boxes`, outline snapped to the grid, then legalized",
        "",
        "Grid of 0.25 m, then 0.40 m if the first does not certify.",
        "",
        "| plan | rooms | kept | valid | grid | room IoU median | room IoU min | time | error |",
        "|---|--:|--:|:--:|--:|--:|--:|--:|---|",
    ]
    for row in arbitrated:
        med = f"{row['iou_median']:.2f}" if row["iou_median"] is not None else "—"
        low = f"{row['iou_min']:.2f}" if row["iou_min"] is not None else "—"
        lines.append(
            f"| {row['name']} | {row['rooms']} | {row['kept']} | {'yes' if row['valid'] else 'no'} "
            f"| {row['cell'] or '—'} | {med} | {low} | {row['seconds']:.2f} s | {row['error']} |"
        )
    return lines


def figures(entries, arbitrated, scale, types, *, model, label):
    """Before/after figures of the first four plans."""
    for entry, row in list(zip(entries, arbitrated, strict=True))[:4]:
        raw, _ = true_outline_plan(entry, scale, 0.5, types)
        svg = compare(
            raw,
            row["out"],
            titles=(f"{model}, raw boxes", "archlux, certified" if row["valid"] else "refused"),
            caption=f"{model} {entry['name']}: room IoU median {row['iou_median'] or 0:.2f}",
        )
        (OUT / "figures" / f"{label}_{entry['name']}.svg").write_text(svg, encoding="utf-8")


def run(entries, types, *, model, label, prefix, header, notes=""):
    """Run every protocol on ``entries``; write ``results/<label>.md``, CSV and figures.

    ``notes`` (provenance, caveats) is appended to the Markdown as given.

    Returns ``(summary, arbitrated rows, exact-outline rows, scale)``, for a caller that
    adds its own lines.
    """
    warnings.simplefilter("ignore")
    summary, scale, rejections = milestone8(
        entries, types, label=label, prefix=prefix, header=header
    )
    lines = [
        "",
        "## Against the true outline (the one the model was conditioned on)",
        "",
        "| budget | n | valid | intact | median displacement | median t |",
        "|--:|--:|--:|--:|--:|--:|",
    ]
    for budget, (valid, intact, moves, t) in run_true_outline(entries, scale, types).items():
        move = f"{statistics.median(moves):.2f} m" if moves else "—"
        lines.append(
            f"| {budget} | {len(entries)} | {valid} | {intact} | {move} | {t * 1000:.1f} ms |"
        )
    exact = run_arbitrated(entries, scale, types, keep_outline=True)
    lines += [
        "",
        f"Arbitrated, given outline kept exactly: **{sum(r['valid'] for r in exact)}/{len(exact)}"
        " certified.**",
    ]
    arbitrated = run_arbitrated(entries, scale, types)
    lines += arbitrated_table(arbitrated)
    figures(entries, arbitrated, scale, types, model=model, label=label)
    n_valid = sum(r["valid"] for r in arbitrated)
    n_whole = sum(r["valid"] and r["kept"] == r["rooms"] for r in arbitrated)
    lines.append("")
    all_ious = [r["iou_median"] for r in arbitrated if r["iou_median"] is not None]
    low, high = wilson(n_whole, len(arbitrated))
    lines.append(
        f"Certified with every room kept: {100 * n_whole / len(arbitrated):.1f} % "
        f"(95 % CI {low:.1f}-{high:.1f} %); exact outline: "
        f"{100 * sum(r['valid'] for r in exact) / len(exact):.1f} %."
    )
    lines.append("")
    lines.append(
        f"**{n_valid}/{len(arbitrated)} certified, {n_whole} with every room kept; median room "
        f"IoU {statistics.median(all_ious):.2f}.** Largest move of `legalize` after arbitration: "
        f"{max((r['move_m'] for r in arbitrated if r['valid']), default=0):.2f} m."
    )
    summary += "\n".join(lines) + "\n" + notes
    (OUT / f"{label}.md").write_text(summary, encoding="utf-8")
    print(f"{len(entries)} plans, scale {scale:.4f} m/unit, rejected {rejections}")
    return summary, arbitrated, exact, scale
