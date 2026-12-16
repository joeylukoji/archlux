"""Sample sizes of the phase-6 preregistrations (docs/preregistration/), PLAN.md 6.0.
Every size is the smallest n with ``bench.stats.power >= target``; effects and spreads
come from published results (cited inline). Usage: python experiments/prereg_power.py"""

import math

import numpy as np
from scipy.stats import norm

from archlux.bench.stats import power


def smallest_n(effect: float, sigma: float, *, alpha: float, target: float) -> int:
    """Smallest n >= 2 whose approximate t-test power reaches ``target``."""
    n = 2
    while power(effect, sigma, n=n, alpha=alpha) < target:
        n += 1
    return n


# 6.1, B9 (results/orientation/hd*.md): degenerate variants per plan, 8 azimuths each.
per_plan = np.array([3, 0, 6, 1, 5, 5]) / 8
msb, msw = 8 * per_plan.var(ddof=1), 8 * np.sum(per_plan * (1 - per_plan)) / (6 * 7)
deff_61 = 1 + 7 * (msb - msw) / (msb + 7 * msw)  # ANOVA intraclass correlation
p1 = per_plan.mean()  # 20/48; effect of interest: halve it, independent pairs
p2 = p1 / 2
sd_61 = math.sqrt(p1 * (1 - p2) + p2 * (1 - p1) - (p1 - p2) ** 2)
n_61 = math.ceil(smallest_n(p1 - p2, sd_61, alpha=0.05 / 3, target=0.8) * deff_61)
print(f"6.1 design effect {deff_61:.2f}, variants {n_61}, plans {math.ceil(n_61 / 8)}")

# 6.3, B7b (results/j7_sd_per_room.md, j7_variance.md, j7_sd_labels.md): Fisher z of a
# Spearman gain of 0.05 over area alone (0.572); disjoint 95 % CIs <=> |z| > 2.77.
dz = math.atanh(0.622) - math.atanh(0.572)
deff_63 = 1 + (2346 / 369 - 1) * 0.077 + (2346 / 45 - 2346 / 369) * 0.026
alpha_63 = float(2 * norm.sf(2 * 1.96 / math.sqrt(2)))  # equal SEs, uncorrelated estimates
n_63 = smallest_n(dz, math.sqrt(2 * 1.06 * deff_63), alpha=alpha_63, target=0.8) + 3
print(f"6.3 design effect {deff_63:.2f}, alpha {alpha_63:.4f}, test rooms {n_63}")

# 6.4, j5_selection.md: per-repetition coverage sd 0.057 (passive_on_selected CI over 10
# reps); TOST on [0.86, 0.94] around 0.90, 2 regimes x 2 sides at beta 0.05 each.
sd_64 = 0.0405 * math.sqrt(10) / 2.262
n_64 = smallest_n(0.04, sd_64, alpha=0.10, target=0.95)
print(f"6.4 per-draw sd {sd_64:.4f}, calibration draws {n_64}")

# 6.6, B5 (results/j6_active.csv): paired width difference, 5 % of the random width.
widths = np.loadtxt("results/j6_active.csv", delimiter=",", skiprows=1)[:, 1:]
gap, sd_66 = 0.05 * widths[:, 0].mean(), float(np.std(widths[:, 0] - widths[:, 1], ddof=1))
n_wilcoxon = math.ceil(smallest_n(gap, sd_66, alpha=0.05, target=0.8) / 0.864)
n_tost = smallest_n(gap, sd_66, alpha=0.10, target=0.9)
print(f"6.6 effect {gap:.3f}, sd {sd_66:.3f}, campaigns {max(n_wilcoxon, n_tost)}")
