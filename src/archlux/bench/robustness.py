"""Robustness tools for clustered binary outcomes (sixteen corruptions per dwelling...).

A row-level interval treats rows as independent; these helpers keep the cluster (the
dwelling, the source program) as the statistical unit.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from archlux.bench.stats import cluster_bootstrap_proportion

__all__ = ["cluster_difference", "cluster_row", "design_effect"]


def _groups(clusters: Sequence[str]) -> tuple[np.ndarray, int]:
    _, inverse = np.unique(np.asarray(clusters), return_inverse=True)
    return inverse, int(inverse.max()) + 1


def cluster_difference(
    first: Sequence[bool],
    second: Sequence[bool],
    clusters: Sequence[str],
    *,
    seed: int,
    n_replications: int = 2000,
    alpha: float = 0.05,
) -> tuple[float, float, float]:
    """Paired difference of two proportions with a cluster-bootstrap interval.

    Parameters
    ----------
    first, second : Sequence[bool]
        Outcomes of two methods on the same rows (paired).
    clusters : Sequence[str]
        Cluster identifier of each row.
    seed : int
        Random seed.
    n_replications : int
        Bootstrap replications.
    alpha : float
        Error level of the interval.

    Returns
    -------
    tuple[float, float, float]
        ``mean(first) - mean(second)``, then the lower and upper bounds.
    """
    inverse, k = _groups(clusters)
    diff = np.asarray(first, dtype=float) - np.asarray(second, dtype=float)
    sums = np.bincount(inverse, weights=diff, minlength=k)
    sizes = np.bincount(inverse, minlength=k).astype(float)
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, k, size=(n_replications, k))
    boot = sums[picks].sum(axis=1) / sizes[picks].sum(axis=1)
    lo, hi = np.quantile(boot, [alpha / 2, 1 - alpha / 2])
    return float(sums.sum() / sizes.sum()), float(lo), float(hi)


def design_effect(successes: Sequence[bool], clusters: Sequence[str]) -> float:
    """Kish design effect ``1 + (m - 1) rho`` with the one-way ANOVA intraclass correlation.

    Parameters
    ----------
    successes : Sequence[bool]
        One outcome per row.
    clusters : Sequence[str]
        Cluster identifier of each row.

    Returns
    -------
    float
        Design effect, at least 1: a row-level interval is too narrow by its square root.
    """
    inverse, k = _groups(clusters)
    y = np.asarray(successes, dtype=float)
    n = len(y)
    sizes = np.bincount(inverse, minlength=k).astype(float)
    means = np.bincount(inverse, weights=y, minlength=k) / sizes
    msb = float((sizes * (means - y.mean()) ** 2).sum() / (k - 1))
    msw = float(((y - means[inverse]) ** 2).sum() / (n - k))
    m0 = (n - float((sizes**2).sum()) / n) / (k - 1)
    rho = max(0.0, (msb - msw) / (msb + (m0 - 1.0) * msw)) if msb + msw > 0 else 0.0
    return 1.0 + (n / k - 1.0) * rho


def cluster_row(bench: str, label: str, ok: Sequence[bool], unit: Sequence[str]) -> str:
    """Markdown table row: rate, cluster-bootstrap interval and design effect.

    Parameters
    ----------
    bench : str
        Bench name (first column).
    label : str
        Quantity description (second column).
    ok : Sequence[bool]
        One outcome per row.
    unit : Sequence[str]
        Cluster identifier of each row.

    Returns
    -------
    str
        The row, ``| bench | label | rate | n | [low ; high] | deff |``.
    """
    ci = cluster_bootstrap_proportion(list(ok), list(unit), seed=17)
    return (
        f"| {bench} | {label} | {sum(ok) / len(ok):.1%} | {len(ok)} "
        f"| [{ci.low:.1%} ; {ci.high:.1%}] | {design_effect(ok, unit):.2f} |"
    )
