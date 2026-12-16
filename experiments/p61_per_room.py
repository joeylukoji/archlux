"""PLAN.md 6.1: per-room surrogate and explicit scalarisation against the plan-level one.

Preregistration: docs/preregistration/6.1-per-room-surrogate.md. The generated plans held
by the repository (results/j9_inputs.json) x 8 azimuths, regulatory min_width 0.90 m:
Frank-Wolfe under the plan-level AnalyticSurrogate and under three scalarisations of its
per-room values (area-weighted mean, smooth minimum, smoothed share above a threshold).
Primary outcome: a room whose smaller side sits on min_width. Exact McNemar, Holm.
End to end: archlux.bench.per_room_report.

Usage: p61_per_room.py [OUT_DIR] [N_PLANS]. Writes p61_per_room.md, _raw.csv and
_manifest.json. Not a daylight measurement: the surrogate is a closed form.
"""

import sys
from pathlib import Path

import archlux as ax
from archlux.bench.per_room_report import run_per_room_study

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
N_PLANS = int(sys.argv[2]) if len(sys.argv) > 2 else None
INPUTS = Path("results/j9_inputs.json")
command = " ".join(["python experiments/p61_per_room.py", *sys.argv[1:]])
for result in run_per_room_study(INPUTS, OUT, ax.legalize_trace, command=command, n_plans=N_PLANS):
    print(result.arm, result.pairs, result.only_plan, result.only_arm, result.p_holm)
