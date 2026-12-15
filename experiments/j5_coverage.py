"""Milestone 5 coverage over 20 calibrations, or argv[2] (PLAN.md phase 2): held-out
("exchangeable") and Frank-Wolfe-chosen ("selected") plans, Clopper-Pearson
intervals, width vs spread."""

import csv
import sys
from pathlib import Path

import numpy as np

import archlux as ax
from archlux.data.synthetic import TWO_ROOM_OUTLINE, two_room_plan, two_room_vectors
from archlux.geom.polytope import decision_vector
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.objective import Daylight
from archlux.light.split_flux import SplitFluxOracle
from archlux.seeds import derive
from archlux.types import Orientation, Regime
from archlux.uq.conformal import ConformalCalibrator
from archlux.uq.reliability import measure_coverage

Vectors = tuple[np.ndarray, ...]
Orientations = tuple[Orientation, ...]
Sample = tuple[Vectors, Orientations]

RUNS = int(sys.argv[2]) if len(sys.argv) > 2 else 20  # AUDIT 2.4: rerun with more draws
SUFFIX = "" if RUNS == 20 else f"_{RUNS}"
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results") / f"j5_coverage{SUFFIX}.csv"
model, oracle = AnalyticSurrogate(), SplitFluxOracle()


def columns(xs: Vectors, orientations: Orientations) -> list[np.ndarray]:
    fs = (model.evaluate, oracle.evaluate, model.uncertainty)  # the order of cal.ajuster
    return [np.array([f(x, o) for x, o in zip(xs, orientations, strict=True)]) for f in fs]


def chosen(xs: Vectors, orientations: Orientations, q: float) -> Vectors:
    """Start from each held-out plan and let Frank-Wolfe choose where it goes."""
    fw, ref = Daylight(model, q_hat=q), ax.Regulation((), 1.0)
    ctx = [
        ax.Context(
            structure=ax.Structure(()), orientation=o, outline=TWO_ROOM_OUTLINE, regulation=ref
        )
        for o in orientations
    ]
    plans = (ax.legalize(two_room_plan(x), c, objective=fw) for x, c in zip(xs, ctx, strict=True))
    return tuple(decision_vector(plan) for plan in plans)


with OUT.open("w", newline="", encoding="utf-8") as handle:
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow(("run", "regime", "n", "coverage", "low", "high", "mean_width", "target_std"))
    for run in range(RUNS):  # named sub-seeds: no stream shared between runs or samples
        cal = ConformalCalibrator()
        cal.fit(*columns(*two_room_vectors(220, seed=derive(17, f"cal/{run}"))), alpha=0.10)
        starts, orientations = two_room_vectors(80, seed=derive(17, f"starts/{run}"))
        selected = (chosen(starts, orientations, cal.q), orientations)
        exchangeable = two_room_vectors(280, seed=derive(17, f"test/{run}"))
        regimes: tuple[tuple[Regime, Sample], ...] = (
            ("exchangeable", exchangeable),
            ("selected", selected),
        )
        for regime, sample in regimes:
            r = measure_coverage(cal, *columns(*sample), regime=regime)
            stats = (r.coverage, r.coverage_low, r.coverage_high, r.mean_width, r.target_std)
            writer.writerow((run, regime, r.n, *(f"{v:.4f}" for v in stats)))
