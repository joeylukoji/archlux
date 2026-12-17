"""Figure: what Radiance says of the optimization and of the surrogate's ranking.

(a) ``results/p62_radiance/v3/optimisation.csv``: gain of the plan returned by
Frank-Wolfe over the legalized plan, in total flux measured by Radiance (CIE overcast
sky), for each objective maximized; 48 two-room plans, one site. Mean and percentile
bootstrap 95 % interval (4000 resamples, seed 0).
(b) ``results/p62_radiance/v4/ranking_by_sky.csv``: Spearman correlation between the
closed-form oracle's prediction and Radiance's mean illuminance, within plan families,
per sky, with the bootstrap interval of the source file.
"""

from __future__ import annotations

import csv

import figstyle as fs
import numpy as np
from matplotlib.axes import Axes

ROOT = fs.RESULTS / "p62_radiance"
OBJECTIVES = (
    ("oracle", "oracle en forme close"),
    ("old", "perceptron, version initiale"),
    ("new", "perceptron, gradient corrigé"),
    ("analytic", "substitut analytique"),
)
SKIES = (
    ("overcast", "ciel couvert CIE"),
    ("mar21_10h", "21 mars, 10 h"),
    ("mar21_14h", "21 mars, 14 h"),
    ("jun21_12h", "21 juin, 12 h"),
    ("dec21_12h", "21 déc., 12 h"),
)


def _rows(path: str) -> list[dict[str, str]]:
    """Rows of a CSV of the Radiance validation."""
    with (ROOT / path).open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _gains(ax: Axes) -> None:
    """Panel (a): Radiance-measured gain per objective."""
    rows = _rows("v3/optimisation.csv")
    y = np.arange(len(OBJECTIVES))[::-1]
    rng = np.random.default_rng(0)
    for yi, (key, _) in zip(y, OBJECTIVES, strict=True):
        gains = np.array([float(r["gain_total"]) for r in rows if r["model"] == key])
        jitter = rng.uniform(-0.18, 0.18, gains.size)
        ax.plot(gains, yi + jitter, "o", ms=1.8, mfc=fs.LIGHT, mec="none", zorder=1)
        low, high = fs.bootstrap_ci(lambda i, g=gains: float(g[i].mean()), gains.size)
        fs.errorbar_h(ax, [yi], [gains.mean()], [low], [high])
        ax.text(
            9.3,
            yi,
            f"{'+' if gains.mean() >= 0 else ''}{fs.fr(gains.mean(), 2)} %",
            va="center",
            fontsize=6.4,
        )
    ax.axvline(0, color=fs.MID, lw=0.6, ls="--")
    ax.set_yticks(y, [label for _, label in OBJECTIVES])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(-4, 11.5)
    ax.set_xticks([-4, 0, 4, 8])
    ax.xaxis.set_major_formatter(fs.fr_formatter(0))
    ax.set_xlabel("gain mesuré par Radiance (flux total, %)")
    fs.panel_label(ax, "(a)", x=-0.95, y=1.02)


def _ranking(ax: Axes) -> None:
    """Panel (b): Spearman rho of the oracle against Radiance, per sky."""
    rows = {
        r["sky"]: r
        for r in _rows("v4/ranking_by_sky.csv")
        if r["model"] == "oracle_split_flux" and r["reading"] == "mean"
    }
    y = np.arange(len(SKIES))[::-1]
    rho = [float(rows[key]["rho"]) for key, _ in SKIES]
    low = [float(rows[key]["lo"]) for key, _ in SKIES]
    high = [float(rows[key]["hi"]) for key, _ in SKIES]
    ax.axvline(0, color=fs.MID, lw=0.6, ls="--")
    fs.errorbar_h(ax, y, rho, low, high)
    for yi, value in zip(y, rho, strict=True):
        ax.text(0.62, yi, ("+" if value >= 0 else "") + fs.fr(value, 2), va="center", fontsize=6.4)
    ax.set_yticks(y, [label for _, label in SKIES])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(-0.8, 0.8)
    ax.set_xticks([-0.5, 0, 0.5])
    ax.xaxis.set_major_formatter(fs.fr_formatter(1))
    ax.set_xlabel("$\\rho$ de Spearman, oracle contre Radiance")
    fs.panel_label(ax, "(b)", x=-0.95, y=1.02)


def main() -> None:
    """Draw both panels and write ``out/fig12_radiance.png``.

    Returns
    -------
    None
    """
    fs.apply()
    fig = fs.plt.figure(figsize=(fs.COLUMN, 2.75))
    top = fig.add_axes((0.47, 0.6, 0.5, 0.36))
    bottom = fig.add_axes((0.47, 0.11, 0.5, 0.33))
    _gains(top)
    _ranking(bottom)
    fs.save(fig, "fig12_radiance")


if __name__ == "__main__":
    main()
