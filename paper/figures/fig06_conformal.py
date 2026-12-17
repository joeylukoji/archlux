"""Figure 6: the split-conformal quantile, and what selection does to its coverage.

(a) is a schematic: the density drawn is a half-normal, not data.
(b) is measured: mean empirical coverage over the 24 calibration draws of
``results/p64_selection_raw.csv`` (alpha = 0.1), with a Student 95 % interval over
draws, for the four procedures of the benchmark. It is recomputed from the raw rows and
matches ``results/p64_selection.md``.
"""

from __future__ import annotations

import csv
from collections import defaultdict

import figstyle as fs
import numpy as np
from matplotlib.axes import Axes
from scipy import stats

ALPHA = 0.1
SOURCE = fs.RESULTS / "p64_selection_raw.csv"
PROCEDURES = (
    ("passive", "passive, plans échangeables"),
    ("passive_on_selected", "passive, plans sélectionnés"),
    ("policy", "calibrée sur la politique"),
    ("selection_adjusted", "pondérée, sélection randomisée"),
)


def coverage_by_procedure() -> dict[str, tuple[float, float, float]]:
    """Mean coverage per procedure, with a Student 95 % interval over draws.

    Returns
    -------
    dict
        Procedure name to ``(mean, low, high)``, as proportions.
    """
    counts: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    with SOURCE.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            cell = counts[(row["procedure"], row["repetition"])]
            cell[0] += row["covered"] == "True"
            cell[1] += 1
    draws: dict[str, list[float]] = defaultdict(list)
    for (procedure, _), (covered, total) in counts.items():
        draws[procedure].append(covered / total)
    out = {}
    for procedure, values in draws.items():
        v = np.asarray(values)
        half = stats.t.ppf(0.975, v.size - 1) * v.std(ddof=1) / np.sqrt(v.size)
        out[procedure] = (float(v.mean()), float(v.mean() - half), float(v.mean() + half))
    return out


def _quantile(ax: Axes) -> None:
    """Panel (a): density of the normalized scores and the conformal quantile."""
    s = np.linspace(0, 3.6, 400)
    density = 2 * stats.norm.pdf(s)
    q = stats.halfnorm.ppf(1 - ALPHA)
    ax.plot(s, density, color=fs.BLACK, lw=0.9)
    inside = s <= q
    ax.fill_between(s[inside], density[inside], color=fs.PALE, lw=0)
    ax.fill_between(
        s[~inside], density[~inside], facecolor=fs.WHITE, hatch="////", edgecolor=fs.DARK, lw=0
    )
    ax.axvline(q, color=fs.BLACK, lw=0.8)
    ax.text(q + 0.08, 0.66, "$\\hat{q} = s_{(\\lceil (n+1)(1-\\alpha) \\rceil)}$", fontsize=6.6)
    ax.text(0.45, 0.22, "$\\geq 1-\\alpha$", fontsize=6.8, ha="center")
    ax.text(q + 0.55, 0.14, "$\\leq \\alpha$", fontsize=6.8, ha="center")
    ax.set_xlabel("score normalisé $s_i = |y_i - \\hat{f}(x_i)| \\, / \\, \\hat{\\sigma}(x_i)$")
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.set_xlim(0, 3.6)
    ax.set_xticks([0, 1, 2, 3])
    ax.set_ylim(0, 0.85)
    ax.xaxis.set_major_formatter(fs.fr_formatter(0))
    fs.panel_label(ax, "(a)", x=0.0, y=0.98)


def _coverage(ax: Axes) -> None:
    """Panel (b): measured coverage of the four procedures."""
    measured = coverage_by_procedure()
    names = [label for _, label in PROCEDURES]
    means = [100 * measured[key][0] for key, _ in PROCEDURES]
    lows = [100 * measured[key][1] for key, _ in PROCEDURES]
    highs = [100 * measured[key][2] for key, _ in PROCEDURES]
    y = np.arange(len(names))[::-1]
    ax.axvline(100 * (1 - ALPHA), color=fs.MID, lw=0.7, ls="--")
    ax.text(
        100 * (1 - ALPHA) + 0.3,
        len(names) - 0.45,
        "niveau visé $1-\\alpha$",
        fontsize=6.3,
        color=fs.DARK,
        va="center",
    )
    fs.errorbar_h(ax, y, means, lows, highs)
    for yi, mean, high in zip(y, means, highs, strict=True):
        ax.text(high + 0.6, yi, fs.fr(mean) + " %", fontsize=6.6, va="center", ha="left")
    ax.set_yticks(y, names)
    ax.set_xlim(66, 98)
    ax.set_ylim(-0.6, len(names) - 0.2)
    ax.set_xlabel("couverture empirique (%), moyenne sur 24 tirages, IC 95 %")
    ax.xaxis.set_major_formatter(fs.fr_formatter(0))
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    fs.panel_label(ax, "(b)", x=-0.75, y=1.0)


def main() -> None:
    """Draw both panels and write ``out/fig06_conformal.png``.

    Returns
    -------
    None
    """
    fs.apply()
    fig = fs.plt.figure(figsize=(fs.COLUMN, 2.6))
    top = fig.add_axes((0.05, 0.64, 0.92, 0.33))
    bottom = fig.add_axes((0.43, 0.14, 0.54, 0.34))
    _quantile(top)
    _coverage(bottom)
    fs.save(fig, "fig06_conformal")


if __name__ == "__main__":
    main()
