"""Ablations of spec 1.9 on one fixed input set: 2x2 synthetic plans of j2, one fault at
0.25 m, N_INITS corruption seeds each, one azimuth per source. Same inputs for every
configuration. Usage: ablations.py [OUT_DIR] [N_PLANS] [N_INITS]. Reference = frozen
SplitFluxOracle, not Radiance. See archlux.bench.ablation and archlux.bench.ablation_study."""

import sys
from pathlib import Path

import archlux as ax
from archlux.bench.ablation_study import run_ablation_study

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
N = int(sys.argv[2]) if len(sys.argv) > 2 else 90
INITS = int(sys.argv[3]) if len(sys.argv) > 3 else 3
command = f"python experiments/ablations.py {OUT} {N} {INITS}"
run_ablation_study(OUT, ax.legalize_trace, n_plans=N, n_inits=INITS, command=command)
