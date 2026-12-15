"""Validity before and after legalize, milestone 2 review (PLAN.md phase 2): 2x2 tilings,
a load-bearing wall on their cut, minimum areas at 80 % of the smallest room of each type,
one fault per plan, repaired with and without tiling. Raw rows, seed 17, byte-stable: no
timing (§9 budgets). Row semantics: :mod:`archlux.bench.validity`."""

import csv
import sys
from pathlib import Path

import archlux as ax
from archlux.bench.validity import FIELDS, validity_rows
from archlux.data.synthetic import MAX_SIZE, generate_corpus

SEED = 17
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results") / "j2_validity_raw.csv"

with OUT.open("w", newline="", encoding="utf-8") as handle:
    writer = csv.DictWriter(handle, FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(validity_rows(generate_corpus(MAX_SIZE, seed=SEED), ax.legalize, seed=SEED))
