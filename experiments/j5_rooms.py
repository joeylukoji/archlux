"""Coverage by room type and with a non-constant sigma_hat (paper B4, second pass).

Two protocols on typed four-room plans (12 x 9 m, continuous cuts) x 4 azimuths, split
by source plan, fresh split per repetition, reference = frozen SplitFluxOracle (closed
form, not a simulation): per room (archlux.bench.room_selection), and per plan with a
bootstrap ensemble of 5 DenseSurrogate (archlux.bench.ensemble). End to end:
archlux.bench.rooms_study.

Usage: j5_rooms.py [OUT_DIR] [N_SOURCES] [REPETITIONS]. Raw rows are the result."""

import sys
from pathlib import Path

import archlux as ax
from archlux.bench.rooms_study import run_rooms_study

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
N = int(sys.argv[2]) if len(sys.argv) > 2 else 400
REPS = int(sys.argv[3]) if len(sys.argv) > 3 else 10
command = f"python experiments/j5_rooms.py {OUT} {N} {REPS}"
run_rooms_study(OUT, ax.legalize, n_sources=N, repetitions=REPS, command=command)
