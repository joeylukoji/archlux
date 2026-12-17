"""Figure: annual Radiance study (B13) of the facade-aware oracle and room-level objectives.

(a) ``results/p67_annual/validation/summary.json`` and ``lit_only.json``: mean
within-plan Spearman correlation between each predictor and the annual sDA simulated by
Radiance, leave-one-template-out, for each of the four climates.
(b) ``results/p67_annual/optimisation/runs.csv``: change of annual sDA, after minus
before Frank-Wolfe, of the lit rooms (area-weighted) and of the worst-lit room, per
objective, in sDA points; mean over 384 runs and percentile bootstrap 95 % interval (4000 resamples,
seed 0).
"""

from __future__ import annotations

import csv
import json

import figstyle as fs
import numpy as np
from matplotlib.axes import Axes

ROOT = fs.RESULTS / "p67_annual"
CLIMATES = (
    ("Phoenix", "Phoenix", "o"),
    ("Miami", "Miami", "s"),
    ("Chicago", "Chicago", "^"),
    ("San Francisco", "San Francisco", "D"),
)
PREDICTORS = (
    ("split_flux", "oracle initial"),
    ("split_flux_lit", "oracle initial, pièces vitrées"),
    ("facade", "oracle façade vitrée"),
    ("facade_lit", "oracle façade, pièces vitrées"),
    ("facade_cal", "oracle façade calibré"),
    ("learned", "perceptron par pièce"),
)
OBJECTIVES = (
    ("A_old_sum", "A  somme, oracle initial"),
    ("B_facade_sum", "B  somme, oracle façade"),
    ("C_facade_softmin", "C  min. lissé par pièce"),
    ("D_softmin_guarded", "D  C + garde dimensions"),
    ("E_learned_guarded", "E  perceptron + garde"),
)


def _value(key: str, climate: str, summary: dict, lit: dict) -> float:
    """Within-plan Spearman of one predictor for one climate."""
    if key.endswith("_lit"):
        return float(lit[climate][key.removesuffix("_lit")])
    return float(summary[climate][f"{key}_within_sda"])


def _ranking(ax: Axes) -> None:
    """Panel (a): within-plan Spearman of every predictor, per climate."""
    summary = json.loads((ROOT / "validation" / "summary.json").read_text())
    lit = json.loads((ROOT / "validation" / "lit_only.json").read_text())
    y = np.arange(len(PREDICTORS))[::-1]
    ax.axvline(0, color=fs.MID, lw=0.6, ls="--")
    for yi, (key, _) in zip(y, PREDICTORS, strict=True):
        values = [_value(key, c, summary, lit) for c, _, _ in CLIMATES]
        ax.plot([min(values), max(values)], [yi, yi], color=fs.LIGHT, lw=0.8, zorder=1)
        for k, (climate, label, marker) in enumerate(CLIMATES):
            value = _value(key, climate, summary, lit)
            ax.plot(
                value,
                yi + (k - 1.5) * 0.09,
                marker,
                ms=2.6,
                mfc=fs.WHITE if k % 2 else fs.DARK,
                mec=fs.BLACK,
                mew=0.5,
                label=label if yi == y[0] else None,
                zorder=2,
            )
        ax.text(1.07, yi, fs.fr(float(np.mean(values)), 2), va="center", fontsize=6.4)
    ax.set_yticks(y, [label for _, label in PREDICTORS])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(-0.4, 1.0)
    ax.set_xticks([-0.25, 0, 0.25, 0.5, 0.75, 1.0])
    ax.xaxis.set_major_formatter(fs.fr_formatter(2))
    ax.set_xlabel("$\\rho$ de Spearman au sein du plan, contre le sDA annuel")
    ax.legend(
        loc="upper left",
        bbox_to_anchor=(-0.98, -0.3),
        ncol=4,
        frameon=False,
        handletextpad=0.2,
        columnspacing=0.8,
    )
    fs.panel_label(ax, "(a)", x=-0.95, y=1.02)


def _effects(ax: Axes) -> None:
    """Panel (b): change of annual sDA of the lit rooms and of the worst lit room."""
    with (ROOT / "optimisation" / "runs.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    y = np.arange(len(OBJECTIVES))[::-1]
    ax.axvline(0, color=fs.MID, lw=0.6, ls="--")
    for yi, (key, _) in zip(y, OBJECTIVES, strict=True):
        sub = [r for r in rows if r["objective"] == key]
        for offset, field, face in (
            (0.13, "lit_area_sda", fs.DARK),
            (-0.13, "worst_lit", fs.WHITE),
        ):
            d = 100.0 * np.array(
                [float(r[field + "_after"]) - float(r[field + "_before"]) for r in sub]
            )
            low, high = fs.bootstrap_ci(lambda i, v=d: float(v[i].mean()), d.size)
            ax.plot([low, high], [yi + offset] * 2, color=fs.BLACK, lw=0.7)
            ax.plot(d.mean(), yi + offset, "o", ms=3.0, mfc=face, mec=fs.BLACK, mew=0.6)
    ax.plot([], [], "o", ms=3.0, mfc=fs.DARK, mec=fs.BLACK, mew=0.6, label="pièces vitrées")
    ax.plot([], [], "o", ms=3.0, mfc=fs.WHITE, mec=fs.BLACK, mew=0.6, label="pire pièce vitrée")
    ax.set_yticks(y, [label for _, label in OBJECTIVES])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(-25.0, 8.0)
    ax.set_xticks([-20, -10, 0])
    ax.xaxis.set_major_formatter(fs.fr_formatter(0))
    ax.set_xlabel("variation du sDA annuel (points, après \u2212 avant)")
    ax.legend(
        loc="lower left", bbox_to_anchor=(-0.02, -0.55), ncol=2, frameon=False, handletextpad=0.2
    )
    fs.panel_label(ax, "(b)", x=-0.95, y=1.02)


def main() -> None:
    """Draw both panels and write ``out/fig14_annual.png``.

    Returns
    -------
    None
    """
    fs.apply()
    fig = fs.plt.figure(figsize=(fs.COLUMN, 3.9))
    top = fig.add_axes((0.47, 0.64, 0.43, 0.33))
    bottom = fig.add_axes((0.47, 0.15, 0.43, 0.28))
    _ranking(top)
    _effects(bottom)
    fs.save(fig, "fig14_annual")


if __name__ == "__main__":
    main()
