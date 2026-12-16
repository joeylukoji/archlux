"""PLAN.md 6.1: per-room surrogate and explicit scalarisation against the plan-level one.

Frozen preregistration: docs/preregistration/6.1-per-room-surrogate.md. 40 HouseDiffusion
plans (results/p61_inputs.json, B9 plans excluded, permutation derive(17, "6.1/plans"))
x 8 azimuths, regulatory min_width 0.90 m: Frank-Wolfe under the plan-level
AnalyticSurrogate and under three scalarisations (area-weighted mean, minimum over rooms,
share of rooms above a threshold) of a per-room surrogate trained on synthetic plans
labelled per room by SplitFluxOracle. Outcome: a room at the min_width floor. Exact
McNemar, Holm. End to end: archlux.bench.per_room_report.

Usage: p61_per_room.py [OUT_DIR] [N_PLANS]. Writes p61_per_room.md, _raw.csv and
_manifest.json. Not a daylight measurement: both surrogates are closed forms.
"""

import sys
from pathlib import Path

import archlux as ax
from archlux.bench.per_room_report import run_per_room_study
from archlux.bench.per_room_study import N_PLANS

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
PLANS = int(sys.argv[2]) if len(sys.argv) > 2 else N_PLANS
INPUTS = Path("results/p61_inputs.json")
command = " ".join(["python experiments/p61_per_room.py", *sys.argv[1:]])
for result in run_per_room_study(INPUTS, OUT, ax.legalize_trace, command=command, n_plans=PLANS):
    print(result.arm, result.pairs, result.only_plan, result.only_arm, result.p_holm)
