"""Surrogate reliability beyond the j4 checkpoint (spec 1.3 / 1.5): same network, seed 17.

Reference = the frozen split-flux oracle, labelled ``closed_form``: nothing here is
physical. Sign agreement per 45-degree sector and amplitude, on held-out plans and on the
plans Frank-Wolfe returned; predicted vs realised gain per step; before/after gains with
the out-of-distribution flag. Measures: :mod:`archlux.bench.gradient_reliability`.
"""

import sys
from pathlib import Path

import numpy as np

import archlux as ax
from archlux.bench import gradient_reliability as gr
from archlux.light.base import DenseSurrogate
from archlux.light.evaluation import EvaluationCase
from archlux.light.ood import fit_envelope
from archlux.light.split_flux import SplitFluxOracle

SEED, OUT = 17, Path(sys.argv[1] if len(sys.argv) > 1 else "results")
ORACLE, rng = SplitFluxOracle(), np.random.default_rng(SEED)
(train_x, train_o), (test_x, test_o) = gr.draw_two_rooms(rng, 36), gr.draw_two_rooms(rng, 80)
calib = gr.draw_two_rooms(rng, 40)  # j4 draws first
NET = DenseSurrogate()
train_y = np.array([ORACLE.evaluate(x, o) for x, o in zip(train_x, train_o, strict=True)])
NET.fit(tuple(train_x), train_y, tuple(train_o), seed=SEED, epochs=40, lr=0.12)
envelope = fit_envelope(train_x, train_o, calibration=calib)
held = [
    EvaluationCase(f"t{k}", x, o, None, "two_rooms", "none")
    for k, (x, o) in enumerate(zip(test_x, test_o, strict=True))
]
runs = [
    gr.optimize_two_rooms(
        k,
        test_x[k],
        test_o[k].deg // 45 * 45,
        net=NET,
        oracle=ORACLE,
        legalize=ax.legalize,
        legalize_trace=ax.legalize_trace,
    )
    for k in range(16)
]
pairs, audits = [p for p, _ in runs], [s for _, steps in runs for s in steps]
moved = [EvaluationCase(p[0], p[2], p[3], None, "two_rooms", "none") for p in pairs]
groups = (("held_out", held), ("optimized", moved))
gr.write_reliability_rows(OUT / "j4_reliability.csv", NET, ORACLE, groups, audits)
gr.write_before_after_rows(OUT / "j4_before_after.csv", NET, ORACLE, pairs, envelope)
