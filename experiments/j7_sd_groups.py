"""B7 errors by orientation, room type and glazing, against the frozen closed form.

The paper's B7 compares the surrogate with Swiss Dwellings simulations (j7_sd_labels.py,
j7_sd_per_room.py); that corpus is not redistributed and is not in this repository. This
script runs the **same breakdown** on what is available everywhere: typed four-room
synthetic plans x 4 azimuths, split by source plan (train 50 % / test 50 %), reference =
frozen SplitFluxOracle (closed form, **not** a simulation). It measures how well each
surrogate reproduces that oracle, never daylight. End to end:
archlux.bench.breakdown_study.

Glazing cannot be broken down here: the synthetic plans carry no openings and the oracle
ignores glazing (its WWR is a constant). That breakdown needs the Swiss Dwellings run.

Usage: j7_sd_groups.py [OUT_DIR] [N_SOURCES]."""

import sys
from pathlib import Path

from archlux.bench.breakdown_study import run_closed_form_breakdown

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
N = int(sys.argv[2]) if len(sys.argv) > 2 else 400
command = f"python experiments/j7_sd_groups.py {OUT} {N}"
run_closed_form_breakdown(OUT, n_sources=N, command=command)
