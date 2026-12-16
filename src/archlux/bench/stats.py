"""Pure bench statistical tests (bootstrap, TOST, Holm, power)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy import stats as scipy_stats

from archlux._deprecation import Alias, lazy_aliases, renamed_parameters
from archlux.errors import InvariantViolation

__all__ = [
    "Interval",
    "benjamini_hochberg",
    "cluster_bootstrap_proportion",
    "holm",
    "holm_adjusted",
    "mcnemar_exact",
    "nadeau_bengio",
    "paired_bootstrap",
    "power",
    "tost",
]


@dataclass(frozen=True, slots=True)
class Interval:
    """Point estimate and interval bounds."""

    value: float
    low: float
    high: float


def paired_bootstrap(
    a: Sequence[float],
    b: Sequence[float],
    *,
    seed: int,
    n_replications: int = 9999,
    alpha: float = 0.05,
) -> Interval:
    """Bootstrap confidence interval on the mean of paired differences.

    Parameters
    ----------
    a
        First sample.
    b
        Second sample, paired with ``a``.
    seed
        Random seed.
    n_replications
        Number of bootstrap replications.
    alpha
        Error level of the interval.

    Returns
    -------
    Interval
        Mean paired difference and its ``1 - alpha`` interval.
    """
    if len(a) != len(b) or len(a) < 1:
        raise InvariantViolation(("a and b must have the same length >= 1",))
    if n_replications < 1:
        raise InvariantViolation(("n_replications must be >= 1",))
    diffs = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    rng = np.random.default_rng(seed)
    n = len(diffs)
    sample = rng.choice(diffs, size=(n_replications, n), replace=True)
    means = sample.mean(axis=1)
    lo, hi = np.quantile(means, [alpha / 2.0, 1.0 - alpha / 2.0])
    return Interval(value=float(diffs.mean()), low=float(lo), high=float(hi))


def cluster_bootstrap_proportion(
    successes: Sequence[bool],
    clusters: Sequence[str],
    *,
    seed: int,
    n_replications: int = 2000,
    alpha: float = 0.05,
) -> Interval:
    """Bootstrap interval on a proportion, resampling **whole clusters**.

    Sixteen corruptions of one dwelling, or eight azimuths of one plan, are not sixteen
    or eight independent observations. A Wilson interval computed on the rows treats
    them as such and comes out too narrow. Resampling the clusters (the dwellings, the
    plans) with replacement keeps the within-cluster correlation inside each replicate.

    Parameters
    ----------
    successes : Sequence[bool]
        One outcome per row.
    clusters : Sequence[str]
        Cluster identifier of each row (the statistical unit: dwelling, source plan).
    seed : int
        Random seed. Mandatory: an implicit seed is a lost seed.
    n_replications : int, optional
        Number of bootstrap replicates.
    alpha : float, optional
        Error level of the percentile interval.

    Returns
    -------
    Interval
        Row-level proportion and its ``1 - alpha`` cluster-bootstrap interval.

    Raises
    ------
    InvariantViolation
        Lengths differ, empty sample, or ``n_replications < 1``.

    Complexity
    ----------
    ``O(n_replications * k)`` for ``k`` clusters, after an ``O(n)`` grouping.
    """
    if len(successes) != len(clusters) or len(successes) < 1:
        raise InvariantViolation(("successes and clusters must have the same length >= 1",))
    if n_replications < 1:
        raise InvariantViolation(("n_replications must be >= 1",))
    names = sorted(set(clusters))
    index = {name: i for i, name in enumerate(names)}
    hits = np.zeros(len(names))
    sizes = np.zeros(len(names))
    for ok, name in zip(successes, clusters, strict=True):
        hits[index[name]] += bool(ok)
        sizes[index[name]] += 1
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(names), size=(n_replications, len(names)))
    rates = hits[draws].sum(axis=1) / sizes[draws].sum(axis=1)
    lo, hi = np.quantile(rates, [alpha / 2.0, 1.0 - alpha / 2.0])
    return Interval(value=float(hits.sum() / sizes.sum()), low=float(lo), high=float(hi))


def tost(
    a: Sequence[float],
    b: Sequence[float],
    *,
    delta: float,
    alpha: float = 0.05,
) -> tuple[bool, float]:
    """Equivalence TOST on the mean of paired differences.

    Parameters
    ----------
    a
        First sample.
    b
        Second sample, paired with ``a``.
    delta
        Equivalence margin, positive.
    alpha
        Error level.

    Returns
    -------
    tuple
        ``(equivalent, p)`` where ``p = max(p_inf, p_sup)``.
    """
    if len(a) != len(b) or len(a) < 2:
        raise InvariantViolation(("a and b must have the same length >= 2",))
    if delta <= 0.0:
        raise InvariantViolation(("delta must be > 0",))
    diffs = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    n = len(diffs)
    mean = float(diffs.mean())
    gap = float(diffs.std(ddof=1))
    if gap == 0.0:
        equivalent = abs(mean) < delta
        return equivalent, 0.0 if equivalent else 1.0
    se = gap / np.sqrt(n)
    t_inf = (mean - (-delta)) / se
    t_sup = (delta - mean) / se
    ddl = n - 1
    p_inf = float(1.0 - scipy_stats.t.cdf(t_inf, ddl))
    p_sup = float(1.0 - scipy_stats.t.cdf(t_sup, ddl))
    p = max(p_inf, p_sup)
    return p < alpha, p


@renamed_parameters({"p_valeurs": "p_values"})
def holm(p_values: Sequence[float], *, alpha: float = 0.05) -> tuple[bool, ...]:
    """Holm-Bonferroni correction for multiple comparisons.

    A paper table typically compares several methods across several orientation
    strata. Without correction, the probability that at least one of the ``m``
    tests comes out significant by chance tends to 1: at ``m = 16`` and
    ``alpha = 0.05``, it is already ``1 - 0.95**16 ~= 0.56``. Holm controls the
    **family-wise** error rate (FWER) without an independence assumption, unlike
    Benjamini-Hochberg which only controls the FDR.

    Parameters
    ----------
    p_values : Sequence[float]
        The ``m`` p-values of the family, in ``[0, 1]``.
    alpha : float, optional
        Targeted family-wise error rate.

    Returns
    -------
    tuple of bool
        ``rejected[i]`` for each p-value, **in input order**.

    Raises
    ------
    InvariantViolation
        Empty family, ``alpha`` outside ``]0, 1[``, or a p-value outside ``[0, 1]``.

    Complexity
    ----------
    ``O(m log m)`` (the sort dominates).

    Examples
    --------
    >>> from archlux.bench.stats import holm
    >>> holm([0.001, 0.04, 0.6])
    (True, False, False)
    """
    p = np.asarray(p_values, dtype=float)
    if p.size == 0:
        raise InvariantViolation(("empty family of p-values",))
    if not 0.0 < alpha < 1.0:
        raise InvariantViolation((f"alpha outside ]0, 1[: {alpha}",))
    if bool(np.any(p < 0.0) or np.any(p > 1.0)) or bool(np.any(np.isnan(p))):
        raise InvariantViolation(("p-values outside [0, 1]",))
    m = p.size
    order = np.argsort(p, kind="stable")
    thresholds = alpha / (m - np.arange(m))
    below_threshold = p[order] <= thresholds
    # Holm stops at the **first** failure: everything after is kept, even if its
    # p-value falls back under its own threshold. The monotone cumulation forces
    # this stop.
    sorted_rejections = np.logical_and.accumulate(below_threshold)
    rejections = np.empty(m, dtype=bool)
    rejections[order] = sorted_rejections
    return tuple(bool(v) for v in rejections)


def holm_adjusted(p_values: Sequence[float]) -> tuple[float, ...]:
    """Holm-adjusted p-values, in input order: reject ``i`` iff ``adjusted[i] <= alpha``.

    Same decisions as :func:`holm` at every ``alpha``; the adjusted value is what a table
    reports. ``adjusted_(k) = max_{j <= k} min(1, (m - j + 1) p_(j))`` on the sorted
    p-values (Holm 1979; Wright 1992).

    Parameters
    ----------
    p_values : Sequence[float]
        The ``m`` p-values of the family, in ``[0, 1]``.

    Returns
    -------
    tuple of float
        One adjusted p-value per input, in ``[0, 1]``.

    Raises
    ------
    InvariantViolation
        Empty family or a p-value outside ``[0, 1]``.

    Examples
    --------
    >>> from archlux.bench.stats import holm_adjusted
    >>> tuple(round(p, 6) for p in holm_adjusted([0.01, 0.04, 0.03]))
    (0.03, 0.06, 0.06)
    """
    p = np.asarray(p_values, dtype=float)
    if p.size == 0:
        raise InvariantViolation(("empty family of p-values",))
    if bool(np.any(p < 0.0) or np.any(p > 1.0)) or bool(np.any(np.isnan(p))):
        raise InvariantViolation(("p-values outside [0, 1]",))
    m = p.size
    order = np.argsort(p, kind="stable")
    scaled = np.minimum(1.0, p[order] * (m - np.arange(m)))
    adjusted = np.empty(m, dtype=float)
    adjusted[order] = np.maximum.accumulate(scaled)
    return tuple(float(v) for v in adjusted)


def mcnemar_exact(only_first: int, only_second: int) -> float:
    """Two-sided exact McNemar p-value on the discordant pairs.

    Under the null, each discordant pair falls on either side with probability 1/2: the
    p-value is the two-sided binomial test of ``only_first`` successes in
    ``only_first + only_second`` trials. No discordant pair gives ``1.0``.

    Parameters
    ----------
    only_first : int
        Pairs where only the first condition holds (``b``).
    only_second : int
        Pairs where only the second condition holds (``c``).

    Returns
    -------
    float
        Exact two-sided p-value, in ``[0, 1]``.

    Raises
    ------
    InvariantViolation
        A negative count.

    Examples
    --------
    >>> from archlux.bench.stats import mcnemar_exact
    >>> round(mcnemar_exact(8, 1), 4)
    0.0391
    """
    if only_first < 0 or only_second < 0:
        raise InvariantViolation(("discordant counts must be >= 0",))
    trials = only_first + only_second
    if trials == 0:
        return 1.0
    return float(min(1.0, scipy_stats.binomtest(only_first, trials, 0.5).pvalue))


def benjamini_hochberg(p_values: Sequence[float], *, q: float = 0.05) -> tuple[bool, ...]:
    """Benjamini-Hochberg step-up procedure: controls the false discovery rate.

    A less strict error control than :func:`holm` (which controls the family-wise
    error rate), hence more discoveries, and the right
    choice when several hypotheses are screened and a share of false discoveries is
    acceptable. Valid under independence or positive regression dependence.

    Parameters
    ----------
    p_values : Sequence[float]
        The ``m`` p-values of the family, in ``[0, 1]``.
    q : float, optional
        Targeted false discovery rate.

    Returns
    -------
    tuple of bool
        ``rejected[i]`` for each p-value, **in input order**.

    Raises
    ------
    InvariantViolation
        Empty family, ``q`` outside ``]0, 1[``, or a p-value outside ``[0, 1]``.

    Examples
    --------
    >>> from archlux.bench.stats import benjamini_hochberg
    >>> benjamini_hochberg([0.01, 0.02, 0.03, 0.5])
    (True, True, True, False)
    """
    p = np.asarray(p_values, dtype=float)
    if p.size == 0:
        raise InvariantViolation(("empty family of p-values",))
    if not 0.0 < q < 1.0:
        raise InvariantViolation((f"q outside ]0, 1[: {q}",))
    if bool(np.any(p < 0.0) or np.any(p > 1.0)) or bool(np.any(np.isnan(p))):
        raise InvariantViolation(("p-values outside [0, 1]",))
    m = p.size
    order = np.argsort(p, kind="stable")
    below = p[order] <= q * np.arange(1, m + 1) / m
    # Step-up: every hypothesis up to the LAST rank under its threshold is rejected.
    last = int(np.max(np.nonzero(below)[0])) + 1 if bool(np.any(below)) else 0
    rejections = np.zeros(m, dtype=bool)
    rejections[order[:last]] = True
    return tuple(bool(v) for v in rejections)


def nadeau_bengio(
    differences: Sequence[float], *, n_train: int, n_test: int
) -> tuple[float, float]:
    """Corrected resampled t-test (Nadeau & Bengio, 2003).

    Repeated train/test splits share their data, so the per-split differences are
    correlated and the naive t-test is far too optimistic. The correction inflates the
    variance by ``1/J + n_test/n_train`` instead of ``1/J``.

    Parameters
    ----------
    differences : Sequence[float]
        Score difference between two methods on each of the ``J`` resampled splits.
    n_train, n_test : int
        Sizes of the training and test sets of one split.

    Returns
    -------
    tuple of float
        ``(t, p)``: the corrected statistic and its two-sided p-value (``J - 1``
        degrees of freedom). Constant differences give ``(+-inf, 0.0)``, or
        ``(0.0, 1.0)`` when they are all zero.

    Raises
    ------
    InvariantViolation
        Fewer than two differences, a non-finite difference, or a non-positive size.

    Examples
    --------
    >>> from archlux.bench.stats import nadeau_bengio
    >>> t, p = nadeau_bengio([0.02, 0.03, 0.01, 0.04, 0.02], n_train=80, n_test=20)
    >>> round(t, 2), p < 0.05
    (3.14, True)
    """
    d = np.asarray(differences, dtype=float).ravel()
    if d.size < 2 or not bool(np.all(np.isfinite(d))):
        raise InvariantViolation(("need at least two finite differences",))
    if n_train <= 0 or n_test <= 0:
        raise InvariantViolation((f"sizes must be positive: {n_train}, {n_test}",))
    j = d.size
    variance = float(np.var(d, ddof=1))
    mean = float(np.mean(d))
    if variance <= (np.finfo(float).eps * max(abs(mean), 1.0)) ** 2:
        return (math.copysign(math.inf, mean) if mean else 0.0, 0.0 if mean else 1.0)
    statistic = mean / math.sqrt((1.0 / j + n_test / n_train) * variance)
    return statistic, float(2.0 * scipy_stats.t.sf(abs(statistic), j - 1))


@renamed_parameters({"effet": "effect"})
def power(
    effect: float,
    sigma: float,
    *,
    n: int,
    alpha: float = 0.05,
) -> float:
    """Approximate power of a two-sided one-sample t-test.

    Parameters
    ----------
    effect
        Effect size, in the unit of the data.
    sigma
        Standard deviation, positive.
    n
        Sample size.
    alpha
        Error level.

    Returns
    -------
    float
        Approximate power, in ``[0, 1]``.
    """
    if n < 2:
        raise InvariantViolation(("n must be >= 2",))
    if sigma <= 0.0:
        raise InvariantViolation(("sigma must be > 0",))
    if not 0.0 < alpha < 1.0:
        raise InvariantViolation((f"alpha outside ]0, 1[: {alpha}",))
    ddl = n - 1
    se = sigma / np.sqrt(n)
    t_crit = float(scipy_stats.t.ppf(1.0 - alpha / 2.0, ddl))
    ncp = effect / se
    # Power = P(|T| > t_crit | ncp)
    p_low = float(scipy_stats.nct.cdf(-t_crit, ddl, ncp))
    p_high = float(1.0 - scipy_stats.nct.cdf(t_crit, ddl, ncp))
    return float(np.clip(p_low + p_high, 0.0, 1.0))


__getattr__ = lazy_aliases(
    __name__,
    {
        "Intervalle": Alias(Interval, "archlux.bench.stats.Interval"),
        "bootstrap_apparie": Alias(paired_bootstrap, "archlux.bench.stats.paired_bootstrap"),
        "puissance": Alias(power, "archlux.bench.stats.power"),
    },
)
