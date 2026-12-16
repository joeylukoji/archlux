"""Preregistration 6.6 (docs/preregistration/6.6-active-learning.md): uncertainty x
density against random acquisition, 959 paired campaigns of B5's protocol (pool 48,
budget 24), campaign k on seed derive(17, "6.6/<k>") for both strategies; paired
Wilcoxon, then TOST at margin 0.528. Usage: p66_active.py [OUT_DIR] [CAMPAIGNS].
Writes p66_active.md, p66_active_raw.csv and p66_active_manifest.json
(archlux.bench.active_study)."""

import sys
from pathlib import Path

from archlux.bench.active_study import run_active_study
from archlux.light.split_flux import SplitFluxOracle

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
N = int(sys.argv[2]) if len(sys.argv) > 2 else 959
command = f"python experiments/p66_active.py {OUT} {N}"
result = run_active_study(OUT, SplitFluxOracle(), n=N, command=command)
e = result.effect
print(f"mean gain {e.value:+.3f} [{e.low:+.3f}, {e.high:+.3f}], active wins {result.wins}/{N}")
print(f"Wilcoxon p {result.wilcoxon_p:.3g}, TOST p {result.tost_p:.3g}: {result.verdict}")
