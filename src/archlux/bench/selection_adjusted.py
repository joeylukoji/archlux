"""Coverage under selection, preregistration 6.4 (``docs/preregistration/``).

Each repetition reuses the split and the frozen policy of :mod:`archlux.bench.selection`
(train / validation / calibration / test sets of **source plans**, the calibration in two
halves with one variant per source) and measures, on the same test sources:

``passive``
    the *exchangeable* regime: split conformal of the passive half, on the unmoved test
    plans.
``selection_adjusted``
    the *selected* regime, new procedure: the test plans are moved by the frozen policy
    (Frank-Wolfe) and then **kept** by a randomized rule
    (:func:`archlux.solve.selection.select_randomized`, seed
    ``derive(seed, "6.4/select/<r>")``) that keeps a plan with probability
    ``SoftSelection.probability`` of its prediction; the interval is the weighted
    conformal of :mod:`archlux.uq.weighted` on the policy half, weights = keep
    probabilities. The rule's threshold and scale are the median and standard deviation
    of the predictions at the policy's outputs from the **passive** half (disjoint from
    the policy half and the test), its sharpness is :data:`SHARPNESS`.
``passive_on_selected``, ``policy``
    descriptive: the passive calibrator and the unweighted policy calibrator on the same
    kept plans. Neither is guaranteed there.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy import stats as scipy_stats

from archlux.bench.selection import (
    CoverageRow,
    PolicyFactory,
    Variant,
    _calibrate as calibrate,
    _choose_model as choose_model,
    _chosen as chosen_points,
    _Columns as Columns,
    _columns as columns,
    _cuts as cuts_of,
    _points as start_points,
    _sector as sector_of,
    _sets as sets_of,
    _tercile as tercile_of,
)
from archlux.bench.stats import tost
from archlux.data.provenance import split_by_group
from archlux.errors import InvariantViolation
from archlux.light.protocol import Surrogate
from archlux.seeds import derive
from archlux.solve.selection import select_randomized
from archlux.types import Indicator
from archlux.uq.reliability import ACCEPTANCE_BAND, CoverageReport
from archlux.uq.weighted import (
    SoftSelection,
    effective_sample_size,
    fit_weighted,
    weighted_conformal_quantile,
)

__all__ = [
    "DEVIATIONS",
    "PROCEDURES",
    "REGIMES",
    "SHARPNESS",
    "DrawResult",
    "RegimeSummary",
    "draws",
    "run_protocol",
    "summarize",
    "to_markdown",
    "verdict",
]

PROCEDURES = ("passive", "passive_on_selected", "policy", "selection_adjusted")
"""Procedures measured per repetition, see the module docstring."""

REGIMES = {"exchangeable": "passive", "selected": "selection_adjusted"}
"""The two preregistered regimes and the procedure that answers each."""

SHARPNESS = 1.0
"""Sharpness of the keep rule, fixed before the run (unspecified by the preregistration)."""

_DELTA, _TOST_ALPHA, _TARGET = 0.04, 0.05, 0.90

DEVIATIONS = """
## Deviations from the preregistration

1. **Selection rule, not specified by the preregistration.** It names "weighted
   conformal with randomised selection" without the rule. Fixed in code before the run
   (`bench.selection_adjusted.SHARPNESS`, `uq.weighted.SoftSelection`): a returned plan
   is kept with probability `min(1, exp((y_hat - t) / s))`, `t` and `s` the median and
   standard deviation of the predictions at the policy's outputs from the *passive*
   calibration half (disjoint from the weighted calibration and the test). The selected
   regime is therefore measured on the Frank-Wolfe outputs **the rule kept**, not on every
   output: without a randomized keep there is no likelihood ratio to weight by, and the
   weighted procedure reduces to the existing `policy` one (weights all equal).
2. **Raw columns.** `p64_selection_raw.csv` has exactly the columns of
   `j5_selection_raw.csv`; the keep probabilities are not a column. Each draw's rule
   (`rule_threshold`, `rule_scale`, `rule_sharpness`), its seeds and sizes are in
   `p64_selection_manifest.json` (`runs`).
3. **Pooled Clopper-Pearson.** It treats the pooled test plans as independent; they are
   clustered (4 azimuths per source, one calibration per draw), so it is narrower than
   the uncertainty of the mean coverage. The test is the TOST over draws, as
   preregistered; the pooled interval is descriptive.

Not a deviation: the reference oracle is the frozen `SplitFluxOracle`, as preregistered;
the Radiance pipeline of 6.2 is postponed, and the conclusion is about coverage of this
closed-form oracle only.
"""
"""Appended to ``results/p64_selection.md``: what the run did that the file did not fix."""


@dataclass(frozen=True, slots=True)
class DrawResult:
    """One procedure on one repetition.

    Attributes
    ----------
    repetition : int
        Repetition index.
    procedure : str
        One of :data:`PROCEDURES`.
    report : CoverageReport
        Coverage, Clopper-Pearson interval, mean width and target spread of the draw.
    """

    repetition: int
    procedure: str
    report: CoverageReport


def _margins_rows(
    repetition: int,
    procedure: str,
    tests: Sequence[Variant],
    points: Sequence[tuple[np.ndarray, object]],
    cols: Columns,
    margins: np.ndarray,
    cuts: tuple[tuple[float, float] | None, tuple[float, float] | None],
) -> list[CoverageRow]:
    """One :class:`CoverageRow` per test point, with a margin of its own.

    Parameters
    ----------
    repetition, procedure : int, str
        Labels of the rows.
    tests : Sequence[Variant]
        Test start variants.
    points : Sequence[tuple]
        Evaluated points (start or returned plans), aligned with ``tests``.
    cols : Columns
        Prediction, truth and sigma at ``points``.
    margins : numpy.ndarray
        Half-width of each interval (``inf`` allowed).
    cuts : tuple
        Tercile thresholds of the prediction and of sigma.

    Returns
    -------
    list of CoverageRow
        The rows, in the order of ``tests``.
    """
    return [
        CoverageRow(
            repetition=repetition,
            procedure=procedure,
            sample=v.id.key,
            source=v.id.source,
            azimuth=v.orientation.deg,
            sector=sector_of(v.orientation.deg),
            level=tercile_of(float(cols.prediction[i]), cuts[0]),
            sigma_level=tercile_of(float(cols.sigma[i]), cuts[1]),
            prediction=float(cols.prediction[i]),
            truth=float(cols.truth[i]),
            lower=float(cols.prediction[i] - margins[i]),
            upper=float(cols.prediction[i] + margins[i]),
            displacement=float(np.max(np.abs(points[i][0] - v.x))),
        )
        for i, v in enumerate(tests)
    ]


def _subset(cols: Columns, index: np.ndarray) -> Columns:
    """The rows ``index`` of ``cols``.

    Parameters
    ----------
    cols : Columns
        Columns to subset.
    index : numpy.ndarray
        Integer positions.

    Returns
    -------
    Columns
        The subset.
    """
    return Columns(cols.prediction[index], cols.truth[index], cols.sigma[index])


def _weighted_margins(
    policy_cols: Columns, rule: SoftSelection, kept: Columns, alpha: float, indicator: Indicator
) -> tuple[np.ndarray, float]:
    """Weighted conformal margins of the kept plans, and the calibration's Kish size.

    Parameters
    ----------
    policy_cols : Columns
        Policy half, at the policy's outputs.
    rule : SoftSelection
        Keep rule.
    kept : Columns
        Kept test plans.
    alpha : float
        Target level.
    indicator : Indicator
        Indicator of the frozen surrogate.

    Returns
    -------
    tuple
        ``(margins, effective sample size)``.
    """
    weights = rule.probability(policy_cols.prediction)
    calibration = fit_weighted(
        policy_cols.prediction,
        policy_cols.truth,
        policy_cols.sigma,
        weights,
        alpha=alpha,
        indicator=indicator,
    )
    q = np.array(
        [
            weighted_conformal_quantile(calibration.scores, weights, float(w), alpha)
            for w in rule.probability(kept.prediction)
        ]
    )
    return q * kept.sigma, effective_sample_size(weights)


def _repetition(
    r: int,
    variants: Sequence[Variant],
    *,
    base: Surrogate,
    oracle: Surrogate,
    make_policy: PolicyFactory,
    seed: int,
    alpha: float,
) -> tuple[list[CoverageRow], dict[str, object]]:
    """The four procedures on one split (see the module docstring).

    Parameters
    ----------
    r : int
        Repetition index.
    variants : Sequence[Variant]
        Population.
    base, oracle : Surrogate
        Surrogate before training, frozen reference.
    make_policy : PolicyFactory
        Builds the frozen policy.
    seed : int
        Root seed (17 in the preregistration).
    alpha : float
        Target level.

    Returns
    -------
    tuple
        ``(rows, record)``.
    """
    split = split_by_group([v.id.source for v in variants], seed=derive(seed, f"6.4/rep/{r}"))
    sets = sets_of(variants, split)
    model, record = choose_model(base, oracle, sets["train"], sets["validation"])
    passive_cols = columns(model, oracle, start_points(sets["calibration_passive"]))
    passive = calibrate(passive_cols, alpha)
    policy = make_policy(model, passive.q)
    rule = SoftSelection.from_predictions(
        columns(model, oracle, chosen_points(policy, sets["calibration_passive"])).prediction,
        sharpness=SHARPNESS,
    )
    policy_cols = columns(model, oracle, chosen_points(policy, sets["calibration_policy"]))
    tests = sets["test"]
    start, chosen = start_points(tests), chosen_points(policy, tests)
    start_cols, chosen_cols = columns(model, oracle, start), columns(model, oracle, chosen)
    keep = select_randomized(model, chosen, rule.probability, seed=derive(seed, f"6.4/select/{r}"))
    index = keep.indices
    kept_tests, kept_points = [tests[i] for i in index], [chosen[i] for i in index]
    kept = _subset(chosen_cols, index)
    weighted, ess = _weighted_margins(policy_cols, rule, kept, alpha, model.indicator)
    cuts = (cuts_of(passive_cols.prediction), cuts_of(passive_cols.sigma))
    unweighted = calibrate(policy_cols, alpha)
    margins = {
        "passive_on_selected": passive.q * kept.sigma,
        "policy": unweighted.q * kept.sigma,
        "selection_adjusted": weighted,
    }
    rows = _margins_rows(r, "passive", tests, start, start_cols, passive.q * start_cols.sigma, cuts)
    for name, margin in margins.items():
        rows += _margins_rows(r, name, kept_tests, kept_points, kept, margin, cuts)
    record.update(
        repetition=r,
        split_seed=split.seed,
        select_seed=derive(seed, f"6.4/select/{r}"),
        rule_threshold=rule.threshold,
        rule_scale=rule.scale,
        rule_sharpness=rule.sharpness,
        n_calibration_passive=passive.n,
        n_calibration_policy=unweighted.n,
        effective_calibration_policy=ess,
        n_test_variants=len(tests),
        n_kept=int(index.size),
        n_infinite=int(np.sum(~np.isfinite(weighted))),
        q_passive=passive.q,
        q_policy=unweighted.q,
    )
    return rows, record


def run_protocol(
    variants: Sequence[Variant],
    *,
    base: Surrogate,
    oracle: Surrogate,
    make_policy: PolicyFactory,
    seed: int,
    repetitions: int,
    alpha: float = 0.10,
) -> tuple[list[CoverageRow], list[dict[str, object]]]:
    """Run the preregistered protocol ``repetitions`` times.

    Parameters
    ----------
    variants : Sequence[Variant]
        Population (``two_room_variants(400, seed=derive(17, "6.4/sources"))``).
    base, oracle : Surrogate
        Surrogate before training, frozen reference.
    make_policy : PolicyFactory
        Builds the frozen policy (legalize with the pessimistic daylight objective).
    seed : int
        Root seed.
    repetitions : int
        Calibration draws (24 in the preregistration).
    alpha : float, optional
        Target level.

    Returns
    -------
    tuple
        ``(rows, records)``: one row per repetition, procedure and test plan; one record
        per repetition (rule, sizes, quantiles).

    Raises
    ------
    InvariantViolation
        ``repetitions < 1``.
    """
    if repetitions < 1:
        raise InvariantViolation(("repetitions must be >= 1",))
    rows: list[CoverageRow] = []
    records: list[dict[str, object]] = []
    for r in range(repetitions):
        new, record = _repetition(
            r, variants, base=base, oracle=oracle, make_policy=make_policy, seed=seed, alpha=alpha
        )
        rows += new
        records.append(record)
    return rows, records


def _report(rows: Sequence[CoverageRow], alpha: float) -> CoverageReport:
    """Coverage report of one procedure on one draw.

    Parameters
    ----------
    rows : Sequence[CoverageRow]
        Its rows (at least two).
    alpha : float
        Target level.

    Returns
    -------
    CoverageReport
        Clopper-Pearson interval included.
    """
    k, n = sum(r.covered for r in rows), len(rows)
    low, high = _clopper_pearson(k, n)
    return CoverageReport(
        n=n,
        coverage=k / n,
        mean_width=float(np.mean([r.upper - r.lower for r in rows])),
        target_std=float(np.std([r.truth for r in rows], ddof=1)),
        coverage_low=low,
        coverage_high=high,
        alpha=alpha,
    )


def _clopper_pearson(k: int, n: int) -> tuple[float, float]:
    """Two-sided 95 % Clopper-Pearson interval of ``k / n``.

    Parameters
    ----------
    k, n : int
        Successes and trials.

    Returns
    -------
    tuple of float
        ``(low, high)``.
    """
    low = float(scipy_stats.beta.ppf(0.025, k, n - k + 1)) if k > 0 else 0.0
    high = float(scipy_stats.beta.ppf(0.975, k + 1, n - k)) if k < n else 1.0
    return low, high


def draws(rows: Sequence[CoverageRow], *, alpha: float = 0.10) -> list[DrawResult]:
    """One :class:`CoverageReport` per repetition and procedure.

    Parameters
    ----------
    rows : Sequence[CoverageRow]
        Output of :func:`run_protocol`.
    alpha : float, optional
        Target level.

    Returns
    -------
    list of DrawResult
        Sorted by procedure (order of :data:`PROCEDURES`), then repetition.
    """
    groups: dict[tuple[str, int], list[CoverageRow]] = {}
    for row in rows:
        groups.setdefault((row.procedure, row.repetition), []).append(row)
    order = sorted(groups, key=lambda key: (PROCEDURES.index(key[0]), key[1]))
    return [DrawResult(r, p, _report(groups[(p, r)], alpha)) for p, r in order]


@dataclass(frozen=True, slots=True)
class RegimeSummary:
    """Preregistered statistics of one procedure over the calibration draws.

    Attributes
    ----------
    procedure : str
        Procedure.
    coverages : tuple of float
        Per-draw coverage.
    widths : tuple of float
        Per-draw mean width over target standard deviation.
    pooled, pooled_low, pooled_high : float
        Pooled coverage and its Clopper-Pearson 95 % interval.
    tost_p : float
        TOST p-value of the mean coverage against 0.90 with margin 0.04.
    within_share : float
        Share of draws whose ``CoverageReport.within()`` holds.
    """

    procedure: str
    coverages: tuple[float, ...]
    widths: tuple[float, ...]
    pooled: float
    pooled_low: float
    pooled_high: float
    tost_p: float
    within_share: float

    @property
    def equivalent(self) -> bool:
        """Whether the TOST concludes equivalence at level 0.05.

        Returns
        -------
        bool
            ``tost_p < 0.05``.
        """
        return self.tost_p < _TOST_ALPHA


def _mean_ci(values: Sequence[float]) -> tuple[float, float, float]:
    """Mean and Student 95 % interval over draws (``nan`` bounds with one draw).

    Parameters
    ----------
    values : Sequence[float]
        Per-draw values.

    Returns
    -------
    tuple of float
        ``(mean, low, high)``.
    """
    mean = float(np.mean(values))
    if len(values) < 2 or not math.isfinite(mean):
        return mean, math.nan, math.nan
    half = float(scipy_stats.t.ppf(0.975, len(values) - 1) * np.std(values, ddof=1))
    return mean, mean - half / math.sqrt(len(values)), mean + half / math.sqrt(len(values))


def _summary(procedure: str, reports: Sequence[CoverageReport]) -> RegimeSummary:
    """Preregistered statistics of one procedure.

    Parameters
    ----------
    procedure : str
        Procedure name.
    reports : Sequence[CoverageReport]
        One per draw, non-empty.

    Returns
    -------
    RegimeSummary
        TOST (``p = 1`` with a single draw), pooled interval, share within the band.
    """
    coverages = tuple(r.coverage for r in reports)
    k = sum(round(r.coverage * r.n) for r in reports)
    n = sum(r.n for r in reports)
    low, high = _clopper_pearson(k, n)
    p = 1.0
    if len(reports) > 1:
        p = tost(coverages, [_TARGET] * len(coverages), delta=_DELTA)[1]
    return RegimeSummary(
        procedure=procedure,
        coverages=coverages,
        widths=tuple(r.width_over_std for r in reports),
        pooled=k / n,
        pooled_low=low,
        pooled_high=high,
        tost_p=p,
        within_share=float(np.mean([r.within(ACCEPTANCE_BAND) for r in reports])),
    )


def summarize(results: Sequence[DrawResult]) -> list[RegimeSummary]:
    """TOST, pooled Clopper-Pearson, share within the band, width per procedure.

    Parameters
    ----------
    results : Sequence[DrawResult]
        Output of :func:`draws`.

    Returns
    -------
    list of RegimeSummary
        One per procedure present, in the order of :data:`PROCEDURES`.
    """
    out = []
    for procedure in PROCEDURES:
        mine = [d.report for d in results if d.procedure == procedure]
        if mine:
            out.append(_summary(procedure, mine))
    return out


def _table(summaries: Sequence[RegimeSummary]) -> list[str]:
    """Markdown rows, one per procedure.

    Parameters
    ----------
    summaries : Sequence[RegimeSummary]
        Output of :func:`summarize`.

    Returns
    -------
    list of str
        Header, separator and one row per procedure.
    """
    lines = [
        "| procedure | regime | draws | mean coverage [95 % CI over draws] | TOST p | "
        "equivalent | pooled [Clopper-Pearson 95 %] | draws within band | "
        "width / sd [95 % CI] |",
        "|---|---|--:|:--:|--:|:--:|:--:|--:|:--:|",
    ]
    regime_of = {p: r for r, p in REGIMES.items()}
    for s in summaries:
        c, w = _mean_ci(s.coverages), _mean_ci(s.widths)
        lines.append(
            f"| {s.procedure} | {regime_of.get(s.procedure, 'descriptive')} | "
            f"{len(s.coverages)} | {100 * c[0]:.1f} % [{100 * c[1]:.1f} ; {100 * c[2]:.1f}] | "
            f"{s.tost_p:.4f} | {'yes' if s.equivalent else 'no'} | {100 * s.pooled:.1f} % "
            f"[{100 * s.pooled_low:.1f} ; {100 * s.pooled_high:.1f}] | "
            f"{100 * s.within_share:.0f} % | {w[0]:.3f} [{w[1]:.3f} ; {w[2]:.3f}] |"
        )
    return lines


def verdict(summaries: Sequence[RegimeSummary]) -> tuple[bool, str]:
    """The preregistered success criterion and the paired Wilcoxon between regimes.

    Parameters
    ----------
    summaries : Sequence[RegimeSummary]
        Output of :func:`summarize` (both regimes present).

    Returns
    -------
    tuple
        ``(success, text)``: TOST equivalence in both regimes and a mean width below one
        target standard deviation in the selected regime.
    """
    by = {s.procedure: s for s in summaries}
    exchangeable, selected = by[REGIMES["exchangeable"]], by[REGIMES["selected"]]
    width = float(np.mean(selected.widths))
    success = exchangeable.equivalent and selected.equivalent and width < 1.0
    diffs = np.subtract(selected.coverages, exchangeable.coverages)
    wilcoxon = "n/a (fewer than two non-zero paired differences)"
    if np.count_nonzero(diffs) >= 2:
        result = scipy_stats.wilcoxon(selected.coverages, exchangeable.coverages)
        wilcoxon = f"statistic {float(result.statistic):.1f}, p = {float(result.pvalue):.4f}"
    text = (
        f"- TOST equivalence, exchangeable: {'yes' if exchangeable.equivalent else 'no'} "
        f"(p = {exchangeable.tost_p:.4f}); selected: "
        f"{'yes' if selected.equivalent else 'no'} (p = {selected.tost_p:.4f}).\n"
        f"- Mean width / target sd, selected regime: {width:.3f} (criterion < 1).\n"
        f"- Paired Wilcoxon, selected - exchangeable coverage (descriptive): {wilcoxon}; "
        f"mean difference {100 * float(np.mean(diffs)):+.1f} points.\n"
        f"- **Success criterion: {'met' if success else 'NOT met'}.**"
    )
    return success, text


def to_markdown(rows: Sequence[CoverageRow], records: Sequence[dict[str, object]]) -> str:
    """Tables, verdict and per-draw selection facts, in Markdown.

    Parameters
    ----------
    rows : Sequence[CoverageRow]
        Output of :func:`run_protocol`.
    records : Sequence[dict]
        Its records.

    Returns
    -------
    str
        The body of ``results/p64_selection.md`` (the caller adds the header), ending
        with :data:`DEVIATIONS`.
    """
    summaries = summarize(draws(rows))
    _, text = verdict(summaries)
    kept = [int(str(r["n_kept"])) for r in records]
    tested = [int(str(r["n_test_variants"])) for r in records]
    ess = [float(str(r["effective_calibration_policy"])) for r in records]
    infinite = sum(int(str(r["n_infinite"])) for r in records)
    facts = (
        f"Kept by the randomized rule: {sum(kept)} of {sum(tested)} test plans "
        f"({100 * sum(kept) / sum(tested):.1f} %). Policy half: "
        f"{records[0]['n_calibration_policy']} points, Kish effective size "
        f"{np.mean(ess):.1f} on average (min {np.min(ess):.1f}). "
        f"Infinite weighted intervals: {infinite}."
    )
    return "\n".join([*_table(summaries), "", text, "", facts, DEVIATIONS])
