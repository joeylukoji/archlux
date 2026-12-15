"""Active acquisition against random, milestone 6 review (PLAN.md phase 2, AUDIT.md Q-M5):
30 paired campaigns on named sub-seeds (the old seed + cycle shared streams), equal
budget, independent calibration; measure: final interval width (narrower is better).
One campaign: :func:`archlux.bench.active_campaign.campaign_width`."""

import csv
import sys
from pathlib import Path

import numpy as np
from scipy.stats import wilcoxon

from archlux.active import RandomStrategy, UncertaintyTimesDensity
from archlux.bench.active_campaign import campaign_width
from archlux.light.split_flux import SplitFluxOracle
from archlux.seeds import derive

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results") / "j6_active.csv"
oracle = SplitFluxOracle()
seeds = [derive(17, f"campaign/{k}") for k in range(30)]
with OUT.open("w", newline="", encoding="utf-8") as handle:
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow(("seed", "width_random", "width_active"))
    rows = [
        (
            s,
            campaign_width(RandomStrategy(), oracle, s),
            campaign_width(UncertaintyTimesDensity(), oracle, s),
        )
        for s in seeds
    ]
    writer.writerows((s, f"{a:.6f}", f"{b:.6f}") for s, a, b in rows)
gain = np.array([a - b for _, a, b in rows])  # > 0: active is narrower
p_value, wins = wilcoxon(gain).pvalue, int((gain > 0).sum())
print(f"mean gain {gain.mean():+.3f}, active wins {wins}/30, Wilcoxon p {p_value:.3g}")
