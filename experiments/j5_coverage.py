"""Milestone 5 coverage over 20 calibrations, or argv[2] (PLAN.md phase 2): held-out
("exchangeable") and Frank-Wolfe-chosen ("selected") plans, Clopper-Pearson
intervals, width vs spread. One run: :func:`archlux.bench.coverage.coverage_rows`."""

import csv
import sys
from pathlib import Path

import archlux as ax
from archlux.bench.coverage import COVERAGE_HEADER, coverage_rows
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.split_flux import SplitFluxOracle

RUNS = int(sys.argv[2]) if len(sys.argv) > 2 else 20  # AUDIT 2.4: rerun with more draws
SUFFIX = "" if RUNS == 20 else f"_{RUNS}"
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results") / f"j5_coverage{SUFFIX}.csv"
model, oracle = AnalyticSurrogate(), SplitFluxOracle()

with OUT.open("w", newline="", encoding="utf-8") as handle:
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow(COVERAGE_HEADER)
    for run in range(RUNS):  # named sub-seeds: no stream shared between runs or samples
        writer.writerows(coverage_rows(run, model, oracle, ax.legalize))
