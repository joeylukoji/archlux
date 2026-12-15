"""Active acquisition against random, milestone 6 review (PLAN.md phase 2, AUDIT.md Q-M5):
30 paired campaigns on named sub-seeds (the old seed + cycle shared streams), equal
budget, independent calibration; measure: final interval width (narrower is better)."""

import csv
import sys
from pathlib import Path

import numpy as np
from scipy.stats import wilcoxon

from archlux.active import Loop, RandomStrategy, UncertaintyTimesDensity
from archlux.data.synthetic import two_room_vectors
from archlux.light.base import DenseSurrogate
from archlux.light.split_flux import SplitFluxOracle
from archlux.seeds import derive

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results") / "j6_active.csv"
oracle = SplitFluxOracle()


def campaign(acquire: object, seed: int) -> float:
    pool, pool_o = two_room_vectors(48, seed=derive(seed, "pool"))
    calib, calib_o = two_room_vectors(16, seed=derive(seed, "calibration"))
    hold, hold_o = two_room_vectors(30, seed=derive(seed, "holdout"))
    rng = np.random.default_rng(derive(seed, "reference"))
    reference = [np.array([0, 0, 6, 4.5, 6, 0, 6, 4.5]) + rng.normal(0, 0.05, 8) for _ in range(10)]
    net = DenseSurrogate()  # same six starting labels for both strategies
    ys = np.array([oracle.evaluate(x, o) for x, o in zip(pool[:6], pool_o[:6], strict=True)])
    net.fit(pool[:6], ys, pool_o[:6], seed=derive(seed, "init"), epochs=25, lr=0.12)
    loop = Loop(net, oracle, acquire, budget=24, batch=4, seed=seed)  # type: ignore[arg-type]
    report = loop.run(
        list(pool),
        list(pool_o),
        optimizer_reference=reference,
        holdout=list(hold),
        holdout_orientations=list(hold_o),
        calibration=list(calib),
        calibration_orientations=list(calib_o),
    )
    assert report.independent_calibration
    return report.final_interval_width


seeds = [derive(17, f"campaign/{k}") for k in range(30)]
with OUT.open("w", newline="", encoding="utf-8") as handle:
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow(("seed", "width_random", "width_active"))
    rows = [
        (s, campaign(RandomStrategy(), s), campaign(UncertaintyTimesDensity(), s)) for s in seeds
    ]
    writer.writerows((s, f"{a:.6f}", f"{b:.6f}") for s, a, b in rows)
gain = np.array([a - b for _, a, b in rows])  # > 0: active is narrower
p_value, wins = wilcoxon(gain).pvalue, int((gain > 0).sum())
print(f"mean gain {gain.mean():+.3f}, active wins {wins}/30, Wilcoxon p {p_value:.3g}")
