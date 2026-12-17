"""Figure: B9 gains, predicted by the surrogate and measured by the closed-form reference.

``results/b9_three_states.csv``: 6 generated plans x 8 azimuths. (a) the gain predicted
by the surrogate that Frank-Wolfe maximizes (``AnalyticSurrogate``); (b) the same
variants against the gain of the frozen closed-form reference (``SplitFluxOracle``).
Neither is a physical simulation: the Radiance check is a separate figure.
"""

from __future__ import annotations

import csv

import figstyle as fs
import numpy as np
from matplotlib.axes import Axes

SOURCE = fs.RESULTS / "b9_three_states.csv"
AZIMUTHS = tuple(range(0, 360, 45))


def load() -> tuple[list[str], np.ndarray, np.ndarray]:
    """Plans, predicted gains and reference gains (plans x azimuths, in %).

    Returns
    -------
    tuple
        Plan identifiers, and two arrays of shape (plans, azimuths).
    """
    with SOURCE.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    plans = sorted({r["case"].split("/")[0] for r in rows})
    predicted = np.full((len(plans), len(AZIMUTHS)), np.nan)
    reference = np.full_like(predicted, np.nan)
    for r in rows:
        plan, azimuth = r["case"].split("/")
        i, j = plans.index(plan), AZIMUTHS.index(int(azimuth))
        predicted[i, j] = float(r["pred_gain_pct"])
        reference[i, j] = float(r["ref_gain_pct"])
    return plans, predicted, reference


def _heatmap(ax: Axes, plans: list[str], values: np.ndarray) -> None:
    """Panel (a): predicted gain per plan and azimuth, printed in each cell."""
    ax.imshow(values, cmap="Greys", vmin=0, vmax=80, aspect="auto")
    for (i, j), value in np.ndenumerate(values):
        ax.text(
            j,
            i,
            f"{value:.0f}",
            ha="center",
            va="center",
            fontsize=5.8,
            color=fs.WHITE if value > 45 else fs.BLACK,
        )
    ax.set_xticks(range(len(AZIMUTHS)), [f"{a}°" for a in AZIMUTHS])
    ax.set_yticks(range(len(plans)), plans)
    ax.tick_params(length=0, labelsize=6.2)
    for side in ax.spines.values():
        side.set_visible(False)
    ax.set_xlabel("azimut", labelpad=2)
    fs.panel_label(ax, "(a)", x=-0.2, y=1.02)


def _scatter(ax: Axes, predicted: np.ndarray, reference: np.ndarray) -> None:
    """Panel (b): predicted against reference gain, with the identity line."""
    ax.plot([-5, 80], [-5, 80], color=fs.MID, lw=0.6, ls="--")
    ax.plot(predicted.ravel(), reference.ravel(), "o", ms=2.6, mfc=fs.WHITE, mec=fs.BLACK, mew=0.6)
    ax.axhline(0, color=fs.PALE, lw=0.5)
    pred_median, ref_median = np.median(predicted), np.median(reference)
    ax.text(
        0.03,
        0.97,
        f"médianes : prédit {fs.fr(pred_median)} %,\nréférence {fs.fr(ref_median)} %",
        transform=ax.transAxes,
        va="top",
        fontsize=6.2,
    )
    ax.text(55, 60, "$y = x$", fontsize=6.2, color=fs.DARK, rotation=38)
    below = int(np.sum(reference < predicted))
    positive = int(np.sum(reference > 0))
    ax.text(
        1.06,
        0.5,
        f"référence > 0 :\n{positive}/{reference.size} variantes\n\n"
        f"sous la diagonale :\n{below}/{reference.size} variantes",
        transform=ax.transAxes,
        va="center",
        fontsize=6.2,
    )
    ax.set_xlim(-5, 80)
    ax.set_ylim(-5, 80)
    ax.set_xlabel("gain prédit par le substitut (%)")
    ax.set_ylabel("gain de la référence (%)")
    fs.panel_label(ax, "(b)", x=-0.2, y=1.02)


def main() -> None:
    """Draw both panels and write ``out/fig11_predicted_gains.png``.

    Returns
    -------
    None
    """
    fs.apply()
    plans, predicted, reference = load()
    fig = fs.plt.figure(figsize=(fs.COLUMN, 3.05))
    top = fig.add_axes((0.17, 0.62, 0.8, 0.35))
    bottom = fig.add_axes((0.17, 0.1, 0.5, 0.38))
    _heatmap(top, plans, predicted)
    _scatter(bottom, predicted, reference)
    fs.save(fig, "fig11_predicted_gains")


if __name__ == "__main__":
    main()
