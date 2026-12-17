"""Figure: certified-valid plans after correction, by benchmark and method.

Every count is recomputed from the raw rows of ``results/`` except the MSD idempotence
check (400/400, ``results/j7_msd_idempotence.md``: the corpus is not redistributed).
Rows that share a source are not independent: the interval then resamples whole
clusters (plan for B1, dwelling for B6, programme slot for B8), with
``archlux.bench.stats.cluster_bootstrap_proportion`` and seed 17. A rate of 0 or 1
gives a degenerate bootstrap; its interval is then a Wilson interval on the number of
clusters. Independent cases (the 40 guillotine plans) get a Wilson interval.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass

import figstyle as fs
from matplotlib.transforms import blended_transform_factory

from archlux.bench.stats import cluster_bootstrap_proportion

SEED = 17


@dataclass(frozen=True)
class Rate:
    """A success count, its interval and its label."""

    label: str
    successes: int
    total: int
    low: float
    high: float


def _read(name: str) -> list[dict[str, str]]:
    """Rows of a raw CSV of ``results/``."""
    with (fs.RESULTS / name).open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def clustered(label: str, outcomes: list[bool], clusters: list[str]) -> Rate:
    """A rate with its cluster-bootstrap interval (Wilson on clusters if degenerate).

    Parameters
    ----------
    label : str
        Text of the row.
    outcomes : list of bool
        One outcome per case.
    clusters : list of str
        Cluster of each case.

    Returns
    -------
    Rate
        Count, total and 95 % interval (proportions).
    """
    k, n = sum(outcomes), len(outcomes)
    if 0 < k < n:
        ci = cluster_bootstrap_proportion(outcomes, clusters, seed=SEED)
        low, high = ci.low, ci.high
    else:
        units = len(set(clusters))
        low, high = fs.wilson(units if k else 0, units)
    return Rate(label, k, n, low, high)


def independent(label: str, successes: int, total: int) -> Rate:
    """A rate of independent cases, with its Wilson interval.

    Parameters
    ----------
    label : str
        Text of the row.
    successes, total : int
        Counts.

    Returns
    -------
    Rate
        Count, total and 95 % Wilson interval.
    """
    return Rate(label, successes, total, *fs.wilson(successes, total))


def rates() -> list[tuple[str, list[Rate]]]:
    """The groups of rows of the figure, recomputed from the raw files.

    Returns
    -------
    list of (str, list of Rate)
        Group title and its rows, top to bottom.
    """
    b1 = _read("j2_validity_raw.csv")
    b1_rows = [
        clustered(
            f"B1, {name}",
            [r["valid_after"] == "True" for r in b1 if r["pavage"] == flag],
            [r["plan_id"] for r in b1 if r["pavage"] == flag],
        )
        for name, flag in (("légalisation seule", "False"), ("avec pavage", "True"))
    ]
    cases: dict[tuple[str, str, str], dict[str, bool]] = defaultdict(dict)
    for r in _read("j7_repair_raw.csv"):
        cases[(r["plan_id"], r["fault"], r["amplitude_m"])][r["pavage"]] = (
            r["valid_after"] == "True"
        )
    keys = sorted(cases)
    dwellings = [k[0] for k in keys]
    b6_rows = [
        independent("B6 intact, idempotence", 400, 400),
        clustered(
            "B6 altéré, légalisation seule", [cases[k].get("False", False) for k in keys], dwellings
        ),
        clustered("B6 altéré, avec pavage", [cases[k].get("True", False) for k in keys], dwellings),
        clustered("B6 altéré, repli", [any(cases[k].values()) for k in keys], dwellings),
    ]
    p65 = [
        r
        for r in _read("p65_repair_baselines_raw.csv")
        if r["set"] == "guillotine" and r["config"] == "main"
    ]
    methods = (
        ("archlux", "archlux (ordre fixé)"),
        ("grid_snap", "arrondi sur grille"),
        ("milp", "MILP CP-SAT"),
    )
    baseline_rows = [
        independent(
            name,
            sum(r["valid"] == "True" for r in p65 if r["method"] == key),
            sum(r["method"] == key for r in p65),
        )
        for key, name in methods
    ]
    b8: list[dict[str, str]] = []
    for name in ("etoile", "plausible", "divers"):
        for r in _read(f"j8_{name}_raw.csv"):
            slot = r["plan_id"] if name != "divers" else f"divers/{r['plan_id']}"
            b8.append({**r, "slot": slot})
    base = [r for r in b8 if r["mode"] == "base"]
    tiled = [
        r for r in b8 if r["mode"] == "pavage" and r["budget"] == "16" and r["min_width"] == "0.50"
    ]
    b8_rows = [
        clustered(
            "B8, légalisation seule",
            [r["valid_after"] == "True" for r in base],
            [r["slot"] for r in base],
        ),
        clustered(
            "B8, pavage, budget 16",
            [r["valid_after"] == "True" for r in tiled],
            [r["slot"] for r in tiled],
        ),
    ]
    return [
        ("Altérations contrôlées", b1_rows + b6_rows),
        ("Méthodes concurrentes (40 plans)", baseline_rows),
        ("Plans générés (HouseDiffusion)", b8_rows),
    ]


def main() -> None:
    """Draw the rates and write ``out/fig09_validity.png``.

    Returns
    -------
    None
    """
    fs.apply()
    groups = rates()
    n_rows = sum(len(rows) + 1 for _, rows in groups)
    fig, ax = fs.plt.subplots(figsize=(fs.COLUMN, 0.165 * n_rows + 0.45))
    y = n_rows - 1
    ticks, labels = [], []
    headers: list[tuple[int, str]] = []
    for title, rows in groups:
        headers.append((y, title))
        y -= 1
        for rate in rows:
            share = 100 * rate.successes / rate.total
            fs.errorbar_h(ax, [y], [share], [100 * rate.low], [100 * rate.high])
            ax.text(
                104,
                y,
                f"{fs.fr(share)} %  ({rate.successes}/{rate.total})",
                fontsize=6.2,
                va="center",
            )
            ticks.append(y)
            labels.append(rate.label)
            y -= 1
    ax.set_yticks(ticks, labels)
    ax.tick_params(axis="y", length=0, labelsize=6.6)
    ax.set_xlim(-2, 150)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_ylim(-0.7, n_rows - 0.4)
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_bounds(0, 100)
    ax.grid(axis="x", color=fs.PALE, lw=0.5)
    ax.set_axisbelow(True)
    ax.set_xlabel("plans certifiés valides après correction (%, IC 95 %)", loc="left")
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()  # type: ignore[attr-defined]
    left = min(label.get_window_extent(renderer).x0 for label in ax.get_yticklabels())
    x_fig = fig.transFigure.inverted().transform((left, 0))[0]
    for y_header, title in headers:
        ax.text(
            x_fig,
            y_header,
            title,
            fontsize=6.8,
            fontweight="bold",
            ha="left",
            va="center",
            transform=blended_transform_factory(fig.transFigure, ax.transData),
        )
    fs.save(fig, "fig09_validity")


if __name__ == "__main__":
    main()
