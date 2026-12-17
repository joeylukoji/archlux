"""Figure: repair rate of generated plans against the size of the implicit grid (B8).

The 740 generated plans of B8 at repair budget 16 and ``min_width`` 0.50 m
(``results/j8_{etoile,plausible,divers}_raw.csv``). Points: seven equal-count bins of
the number of cells, with Wilson 95 % intervals. Curve: logistic regression of the
outcome on ``log2(cells)``, fitted by iteratively reweighted least squares; the odds
ratio per doubling of the grid gets a cluster-bootstrap interval over programme slots
(an *etoile* and a *plausible* plan of one slot stay together), seed 17.
"""

from __future__ import annotations

import csv

import figstyle as fs
import numpy as np

SEED = 17
BINS = 7


def load() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cells, outcome and slot of each of the 740 plans.

    Returns
    -------
    tuple of ndarray
        Number of cells, success (0 or 1) and slot identifier, one entry per plan.
    """
    cells, success, slots = [], [], []
    for name in ("etoile", "plausible", "divers"):
        with (fs.RESULTS / f"j8_{name}_raw.csv").open(encoding="utf-8") as handle:
            for r in csv.DictReader(handle):
                if r["mode"] == "pavage" and r["budget"] == "16" and r["min_width"] == "0.50":
                    cells.append(float(r["cells"]))
                    success.append(r["valid_after"] == "True")
                    slots.append(r["plan_id"] if name != "divers" else f"divers/{r['plan_id']}")
    return np.array(cells), np.array(success, dtype=float), np.array(slots)


def logistic(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Intercept and slope of a logistic regression, by Newton iterations.

    Parameters
    ----------
    x : ndarray
        Predictor.
    y : ndarray
        Outcome, 0 or 1.

    Returns
    -------
    ndarray of shape (2,)
        Intercept and slope.
    """
    design = np.column_stack([np.ones_like(x), x])
    beta = np.zeros(2)
    for _ in range(30):
        p = 1.0 / (1.0 + np.exp(-design @ beta))
        hessian = design.T @ (design * (p * (1 - p))[:, None])
        beta = beta + np.linalg.solve(hessian, design.T @ (y - p))
    return beta


def odds_ratio_interval(
    x: np.ndarray, y: np.ndarray, slots: np.ndarray, n_replications: int = 2000
) -> tuple[float, float]:
    """Cluster-bootstrap 95 % interval of the odds ratio per doubling.

    Parameters
    ----------
    x, y : ndarray
        Predictor (``log2`` cells) and outcome.
    slots : ndarray
        Cluster of each plan.
    n_replications : int, optional
        Bootstrap replicates. Default 2000.

    Returns
    -------
    tuple of float
        Lower and upper bounds of ``exp(slope)``.
    """
    rng = np.random.default_rng(SEED)
    names, index = np.unique(slots, return_inverse=True)
    members = [np.flatnonzero(index == k) for k in range(names.size)]
    ratios = []
    for _ in range(n_replications):
        rows = np.concatenate([members[k] for k in rng.integers(0, names.size, names.size)])
        ratios.append(np.exp(logistic(x[rows], y[rows])[1]))
    low, high = np.quantile(ratios, [0.025, 0.975])
    return float(low), float(high)


def main() -> None:
    """Fit, draw and write ``out/fig08_grid_size.png``.

    Returns
    -------
    None
    """
    fs.apply()
    cells, success, slots = load()
    x = np.log2(cells)
    beta = logistic(x, success)
    low, high = odds_ratio_interval(x, success, slots)
    order = np.argsort(cells, kind="stable")
    fig, ax = fs.plt.subplots(figsize=(fs.COLUMN, 1.75))
    for chunk in np.array_split(order, BINS):
        k, n = int(success[chunk].sum()), chunk.size
        lo, hi = fs.wilson(k, n)
        centre = float(np.median(x[chunk]))
        ax.plot([centre, centre], [100 * lo, 100 * hi], color=fs.BLACK, lw=0.7)
        ax.plot(centre, 100 * k / n, "o", ms=3.2, mfc=fs.WHITE, mec=fs.BLACK, mew=0.8)
    grid = np.linspace(x.min(), x.max(), 200)
    ax.plot(grid, 100 / (1 + np.exp(-(beta[0] + beta[1] * grid))), color=fs.BLACK, lw=1.0)
    ax.text(
        0.98,
        0.95,
        f"logistique : rapport de cotes {fs.fr(np.exp(beta[1]), 2)}\n"
        f"par doublement [{fs.fr(low, 2)} ; {fs.fr(high, 2)}]",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=6.4,
    )
    sizes = sorted({chunk.size for chunk in np.array_split(order, BINS)})
    ax.text(
        0.98,
        0.72,
        f"{BINS} classes d'effectif égal (n = {' ou '.join(map(str, sizes))}),\n"
        "IC de Wilson à 95 %",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=6.0,
        color=fs.DARK,
    )
    ticks = [16, 32, 64, 128]
    ax.set_xticks(np.log2(ticks), [str(t) for t in ticks])
    ax.set_xlim(np.log2(11), np.log2(190))
    ax.set_ylim(-8, 62)
    ax.set_yticks([0, 20, 40, 60])
    ax.set_xlabel("cellules de la trame implicite (échelle $\\log_2$)")
    ax.set_ylabel("plans réparés (%)")
    fs.save(fig, "fig08_grid_size")


if __name__ == "__main__":
    main()
