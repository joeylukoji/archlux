"""Repair baselines and ablations of PLAN.md 6.5: archlux against grid snapping and a MILP
over all pairwise disjunctions (the global reference that prices archlux's fixed relative
order), with resemblance metrics and the ablations (tiling, repair budget, minimum width,
load-bearing walls, heuristic vs MILP order). Synthetic inputs only: 2 x 2 plans of
milestone 2 and guillotine plans of 4 to 8 rooms. Usage: p65_repair_baselines.py [OUT_DIR]
[N_TWO_BY_TWO] [N_GUILLOTINE] [TIME_LIMIT]. See archlux.bench.repair_study."""

import sys
from pathlib import Path

import archlux as ax
from archlux.bench.repair_study import run_repair_study

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
N22 = int(sys.argv[2]) if len(sys.argv) > 2 else 90
NG = int(sys.argv[3]) if len(sys.argv) > 3 else 40
LIMIT = float(sys.argv[4]) if len(sys.argv) > 4 else 5.0
command = f"python experiments/p65_repair_baselines.py {OUT} {N22} {NG} {LIMIT:g}"
run_repair_study(
    OUT, ax.legalize, n_two_by_two=N22, n_guillotine=NG, command=command, time_limit=LIMIT
)
