"""DiffPlanner conditioned on the user's house outline: what it draws, and what archlux makes of it.

Usage: user_house_models.py   (reads models/diffplanner_user_house.json, the stage-3
output of DiffPlanner run on 16 copies of the outline of plans/user_house_transcription.svg)
"""

import collections
import json
import warnings
from pathlib import Path

from render import compare

import archlux as ax
from archlux.data.generated_boxes import read_boxes
from archlux.data.svg_plans import read_svg

HERE = Path(__file__).parent
TYPES = {0: "living_room", 1: "bedroom", 2: "kitchen", 3: "bathroom", 4: "balcony", 5: "storage"}
# The real program in DiffPlanner's six categories: living-kitchen counts as a living room
# and a kitchen, SDB and WC as two bathrooms, the cellier as storage. Garage, hallway,
# porch and covered terrace have no category at all.
REAL = collections.Counter(
    {"living_room": 1, "kitchen": 1, "bedroom": 3, "bathroom": 2, "storage": 1, "balcony": 0}
)
UNIT_M = 0.068  # metres per RPLAN unit, as used to build the input
OFFSET = (11.8235, 26.9706)  # RPLAN units of the outline origin, as used to build the input
HEIGHT_M = 13.74


def metres(x, y):
    return (x - OFFSET[0]) * UNIT_M, HEIGHT_M - (y - OFFSET[1]) * UNIT_M


def boxes(entry):
    out = []
    for r in entry["rooms"]:
        (x0, y1), (x1, y0) = metres(r["box"][0], r["box"][1]), metres(r["box"][2], r["box"][3])
        out.append((TYPES[r["category"]], (x0, y0, x1, y1)))
    return out


def jaccard(got):
    inter = sum((got & REAL).values())
    union = sum((got | REAL).values())
    return inter / union


warnings.simplefilter("ignore")
real = read_svg(HERE / "plans/user_house_transcription.svg")
real_out = ax.legalize(real.plan, real.ctx, tiling=True, merges=real.merges)
outline = [tuple(p) for p in real.ctx.outline]
regulation = ax.Regulation(min_areas=(), min_width=0.5)
lines = [
    "| sample | program | program Jaccard | garage | kitchen | certified |",
    "|---|---|--:|:--:|:--:|:--:|",
]
certified = 0
for entry in json.loads((HERE / "models/diffplanner_user_house.json").read_text()):
    rooms = boxes(entry)
    got = collections.Counter(t for t, _ in rooms)
    try:
        drawn = read_boxes(rooms, outline, regulation=regulation)
        out = ax.legalize(drawn.plan, drawn.ctx, tiling=True, merges=drawn.merges)
        ok = out.certificate.geometry.valid
    except Exception:
        out, ok = None, False
    certified += ok
    program = ", ".join(f"{n} {t}" for t, n in sorted(got.items()))
    lines.append(
        f"| {entry['name']} | {program} | {jaccard(got):.2f} | no "
        f"| {'yes' if got['kitchen'] else 'no'} | {'yes' if ok else 'no'} |"
    )
    if entry["name"] in ("user_01", "user_06"):
        svg = compare(
            real_out,
            out,
            titles=("Real plan (certified)", f"DiffPlanner {entry['name']}, certified"),
            caption="Same outline: DiffPlanner has no garage, hallway, WC or utility category.",
        )
        (HERE / f"results/figures/user_house_vs_diffplanner_{entry['name']}.svg").write_text(svg)
lines.append(f"\n**{certified}/16 certified by archlux after `read_boxes`.**")
(HERE / "results/user_house_diffplanner.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
