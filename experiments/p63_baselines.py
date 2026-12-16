"""PLAN.md 6.3: per-room surrogate with openings against trivial baselines.

Frozen preregistration: docs/preregistration/6.3-surrogate-vs-baselines.md. Swiss
Dwellings v3.0.0 (Zenodo record 7788422, CC BY 4.0, not redistributed): per-room
Spearman against sun_201803211200_mean on test sites, split by site
(derive(17, "6.3/split")), baselines constant / floor area alone / analytic per room,
models perceptron with openings and a site-bootstrap ensemble. Cluster bootstrap by
site (2,000 resamples), Nadeau-Bengio on 10 repeated site splits. End to end:
archlux.bench.p63_report.

Usage: p63_baselines.py <swiss-dwellings-v3.0.0.zip> [OUT_DIR] [N_BOOTSTRAP] [N_REPEATS].
Writes p63_baselines.md, _raw.csv and _manifest.json.
"""

import sys
from pathlib import Path

from archlux.bench.p63_report import run_p63

SD = Path(sys.argv[1])
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "results")
N_BOOTSTRAP = int(sys.argv[3]) if len(sys.argv) > 3 else 2000
N_REPEATS = int(sys.argv[4]) if len(sys.argv) > 4 else 10
PROVENANCE = (
    f"Swiss Dwellings v3.0.0, Zenodo record 7788422 (DOI 10.5281/zenodo.7788422), "
    f"licence CC BY 4.0, file `{SD.name}`; its SHA-256 is in the manifest "
    "(`redistributable: false`). Not redistributed."
)
command = " ".join(["python experiments/p63_baselines.py", *sys.argv[1:]])
result = run_p63(
    SD,
    OUT,
    command=command,
    n_bootstrap=N_BOOTSTRAP,
    n_repeats=N_REPEATS,
    provenance=PROVENANCE,
)
for name, metrics in result.intervals.items():
    print(f"{name:45s} rho {metrics['rho'].value:+.3f}")
print("criterion met" if result.success else "criterion not met", result.nadeau_bengio)
