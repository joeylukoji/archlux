"""Weighted conformal under a known selection shift (PLAN.md 6.4).

A plan the designer keeps *because* its prediction is high is not exchangeable with the
calibration set. When the keeping is randomized with a known probability ``p(x)``, the
kept plans follow the calibration distribution tilted by ``p``, and the weighted split
conformal of Tibshirani et al. (2019) with weights ``p`` restores the coverage. These
tests check the quantile, the refusals, and, on synthetic data where the shift is known,
that the naive calibration under-covers while the weighted one stays in the band.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given, settings, strategies as st

from archlux.errors import InvariantViolation
from archlux.types import Indicator, Orientation
from archlux.uq.conformal import conformal_quantile, minimal_n_conformal
from archlux.uq.reliability import ACCEPTANCE_BAND
from archlux.uq.weighted import (
    SoftSelection,
    WeightedCalibration,
    bound_weighted,
    effective_sample_size,
    fit_weighted,
    weighted_conformal_quantile,
)

# --- The weighted quantile -------------------------------------------------------------


@settings(max_examples=60, deadline=None)
@given(
    n=st.integers(min_value=19, max_value=300),
    alpha=st.sampled_from([0.05, 0.10, 0.20]),
    weight=st.floats(min_value=0.01, max_value=100.0),
    seed=st.integers(min_value=0, max_value=2**16),
)
def test_equal_weights_give_the_split_conformal_quantile(
    n: int, alpha: float, weight: float, seed: int
) -> None:
    scores = np.abs(np.random.default_rng(seed).normal(size=n))
    weights = np.full(n, weight)
    assert weighted_conformal_quantile(scores, weights, weight, alpha) == pytest.approx(
        conformal_quantile(scores, alpha)
    )


@settings(max_examples=60, deadline=None)
@given(
    n=st.integers(min_value=10, max_value=200),
    seed=st.integers(min_value=0, max_value=2**16),
    test_weight=st.floats(min_value=0.0, max_value=5.0),
)
def test_the_quantile_is_a_calibration_score_or_infinite(
    n: int, seed: int, test_weight: float
) -> None:
    rng = np.random.default_rng(seed)
    scores, weights = np.abs(rng.normal(size=n)), rng.uniform(0.05, 1.0, n)
    q = weighted_conformal_quantile(scores, weights, test_weight, 0.10)
    assert math.isinf(q) or q in set(scores.tolist())


def test_a_heavier_test_weight_never_narrows_the_interval() -> None:
    rng = np.random.default_rng(1)
    scores, weights = np.abs(rng.normal(size=80)), rng.uniform(0.1, 1.0, 80)
    qs = [weighted_conformal_quantile(scores, weights, w, 0.10) for w in (0.0, 0.5, 1.0, 4.0)]
    assert qs == sorted(qs)


def test_a_test_weight_above_the_level_gives_an_infinite_quantile() -> None:
    """The point mass at +inf carries more than alpha: no finite interval covers."""
    assert math.isinf(weighted_conformal_quantile(np.ones(9), np.ones(9), 2.0, 0.10))
    assert math.isinf(weighted_conformal_quantile(np.ones(8), np.ones(8), 1.0, 0.10))
    assert minimal_n_conformal(0.10) == 9
    assert weighted_conformal_quantile(np.ones(9), np.ones(9), 1.0, 0.10) == 1.0


@pytest.mark.parametrize(
    ("scores", "weights", "test_weight", "alpha", "match"),
    [
        ([], [], 1.0, 0.1, "empty"),
        ([1.0, 2.0], [1.0], 1.0, 0.1, "length"),
        ([1.0, math.nan], [1.0, 1.0], 1.0, 0.1, "finite"),
        ([1.0, 2.0], [1.0, -1.0], 1.0, 0.1, "weights"),
        ([1.0, 2.0], [1.0, 0.0], 1.0, 0.1, "weights"),
        ([1.0, 2.0], [1.0, math.inf], 1.0, 0.1, "weights"),
        ([1.0, 2.0], [1.0, 1.0], -1.0, 0.1, "test weight"),
        ([1.0, 2.0], [1.0, 1.0], math.nan, 0.1, "test weight"),
        ([1.0, 2.0], [1.0, 1.0], 1.0, 0.0, "alpha"),
        ([1.0, 2.0], [1.0, 1.0], 1.0, 1.0, "alpha"),
    ],
)
def test_the_quantile_refuses_bad_inputs(
    scores: list[float], weights: list[float], test_weight: float, alpha: float, match: str
) -> None:
    with pytest.raises(InvariantViolation, match=match):
        weighted_conformal_quantile(np.array(scores), np.array(weights), test_weight, alpha)


def test_the_effective_sample_size_counts_equal_weights_fully() -> None:
    assert effective_sample_size(np.full(40, 0.3)) == pytest.approx(40.0)
    assert effective_sample_size(np.array([1.0, 0.0001, 0.0001])) < 1.01
    with pytest.raises(InvariantViolation, match="weights"):
        effective_sample_size(np.array([]))


# --- The selection rule ---------------------------------------------------------------


def test_the_soft_selection_keeps_every_plan_above_its_threshold() -> None:
    rule = SoftSelection(threshold=50.0, scale=10.0, sharpness=1.0)
    p = rule.probability(np.array([30.0, 40.0, 50.0, 70.0]))
    assert p[2] == p[3] == 1.0
    assert p[0] == pytest.approx(math.exp(-2.0)) and p[1] == pytest.approx(math.exp(-1.0))


@settings(max_examples=60, deadline=None)
@given(
    values=st.lists(st.floats(min_value=-1e3, max_value=1e3), min_size=1, max_size=30),
    sharpness=st.floats(min_value=0.0, max_value=5.0),
)
def test_the_soft_selection_is_a_monotone_probability(
    values: list[float], sharpness: float
) -> None:
    rule = SoftSelection(threshold=0.0, scale=50.0, sharpness=sharpness)
    ordered = np.sort(np.array(values))
    p = rule.probability(ordered)
    assert bool(np.all((p > 0.0) & (p <= 1.0)))
    assert bool(np.all(np.diff(p) >= 0.0))


@pytest.mark.parametrize(
    "fields",
    [
        {"threshold": math.nan, "scale": 1.0},
        {"threshold": 0.0, "scale": 0.0},
        {"threshold": 0.0, "scale": -1.0},
        {"threshold": 0.0, "scale": math.inf},
        {"threshold": 0.0, "scale": 1.0, "sharpness": -0.5},
        {"threshold": 0.0, "scale": 1.0, "sharpness": math.nan},
    ],
)
def test_a_bad_selection_rule_is_refused(fields: dict[str, float]) -> None:
    with pytest.raises(InvariantViolation):
        SoftSelection(**fields)


def test_the_rule_refuses_a_non_finite_prediction() -> None:
    with pytest.raises(InvariantViolation, match="finite"):
        SoftSelection(0.0, 1.0).probability(np.array([1.0, math.nan]))


def test_the_rule_is_fixed_from_predictions_it_will_not_weight() -> None:
    rule = SoftSelection.from_predictions(np.array([1.0, 2.0, 3.0, 4.0]), sharpness=2.0)
    assert rule.threshold == pytest.approx(2.5)
    assert rule.scale == pytest.approx(float(np.std([1.0, 2.0, 3.0, 4.0], ddof=1)))
    assert rule.sharpness == 2.0
    with pytest.raises(InvariantViolation, match="spread"):
        SoftSelection.from_predictions(np.ones(5))


# --- The calibration and its bound -----------------------------------------------------


def _weighted(n: int = 60, seed: int = 2) -> WeightedCalibration:
    rng = np.random.default_rng(seed)
    predictions = rng.normal(50.0, 5.0, n)
    truths = predictions + rng.normal(0.0, 1.0, n)
    return fit_weighted(
        predictions, truths, np.ones(n), rng.uniform(0.2, 1.0, n), alpha=0.10, indicator="sDA"
    )


def test_a_weighted_bound_is_labelled_selection_adjusted() -> None:
    calibration = _weighted()
    out = bound_weighted(55.0, calibration, uncertainty=2.0, weight=0.5)
    q = weighted_conformal_quantile(calibration.scores, calibration.weights, 0.5, 0.10)
    assert out.regime == "selection_adjusted" and out.coverage_guaranteed
    assert out.upper - out.value == pytest.approx(2.0 * q)
    assert out.n_calibration == 60 and out.coverage == pytest.approx(0.90)


def test_a_weighted_bound_refuses_an_infinite_margin() -> None:
    calibration = _weighted(n=10)
    with pytest.raises(InvariantViolation, match="infinite"):
        bound_weighted(55.0, calibration, uncertainty=1.0, weight=50.0)


@pytest.mark.parametrize("uncertainty", [0.0, -1.0, math.nan])
def test_a_weighted_bound_refuses_a_bad_uncertainty(uncertainty: float) -> None:
    with pytest.raises(InvariantViolation, match="uncertainty"):
        bound_weighted(55.0, _weighted(), uncertainty=uncertainty, weight=1.0)


def test_the_fingerprint_covers_the_weights() -> None:
    rng = np.random.default_rng(0)
    p, t, s = rng.normal(size=20), rng.normal(size=20), np.ones(20)
    a = fit_weighted(p, t, s, np.ones(20), alpha=0.1, indicator="sDA")
    b = fit_weighted(p, t, s, np.full(20, 0.5), alpha=0.1, indicator="sDA")
    assert a.data_fingerprint != b.data_fingerprint


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        ({"weights": np.ones(3)}, "length"),
        ({"indicator": "lux"}, "indicator"),
        ({"alpha": 1.5}, "alpha"),
        ({"weights": np.zeros(60)}, "weights"),
    ],
)
def test_a_weighted_calibration_validates_at_the_door(
    changes: dict[str, object], match: str
) -> None:
    good = _weighted()
    fields = {
        "scores": good.scores,
        "weights": good.weights,
        "alpha": good.alpha,
        "indicator": good.indicator,
        "data_fingerprint": good.data_fingerprint,
    }
    fields.update(changes)
    with pytest.raises(InvariantViolation, match=match):
        WeightedCalibration(**fields)  # type: ignore[arg-type]


# --- Coverage in simulation, where the selection shift is known ------------------------


def _simulate(draws: int, n_cal: int, n_test: int, seed: int) -> tuple[float, float, float]:
    """Mean coverage of the naive and weighted intervals on randomly kept test points.

    ``x ~ N(0, 1)``, ``y = x + (0.1 + |x|) * eps``: the error grows with ``x``. The
    predictor is ``x`` with a constant ``sigma = 1``, so the scores are not adapted. The
    designer keeps a point with probability ``SoftSelection(1.5, 0.5)`` of its
    prediction: mostly the large ``x``, where the errors are large (winner's curse).
    """
    rng = np.random.default_rng(seed)
    rule = SoftSelection(threshold=1.5, scale=0.5, sharpness=1.0)
    naive, weighted, kept = [], [], []
    for _ in range(draws):
        x_cal = rng.normal(size=n_cal)
        s_cal = np.abs((0.1 + np.abs(x_cal)) * rng.normal(size=n_cal))
        w_cal = rule.probability(x_cal)
        x = rng.normal(size=n_test)
        keep = rng.uniform(size=n_test) < rule.probability(x)
        x = x[keep]
        s = np.abs((0.1 + np.abs(x)) * rng.normal(size=x.size))
        q_naive = conformal_quantile(s_cal, 0.10)
        q_w = np.array(
            [weighted_conformal_quantile(s_cal, w_cal, float(w), 0.10) for w in rule.probability(x)]
        )
        naive.append(float(np.mean(s <= q_naive)))
        weighted.append(float(np.mean(s <= q_w)))
        kept.append(float(keep.mean()))
    return float(np.mean(naive)), float(np.mean(weighted)), float(np.mean(kept))


def test_the_weighted_procedure_covers_kept_points_where_the_naive_one_fails() -> None:
    naive, weighted, kept = _simulate(draws=300, n_cal=200, n_test=60, seed=11)
    assert 0.1 < kept < 0.5  # a real selection, not a filter that keeps everything
    assert naive < ACCEPTANCE_BAND[0] - 0.05  # 78 % measured at a nominal 90 %
    assert ACCEPTANCE_BAND[0] <= weighted <= ACCEPTANCE_BAND[1]
    assert weighted >= 0.90 - 0.01  # the guarantee, up to the simulation noise


def test_without_a_shift_the_weighted_procedure_is_split_conformal() -> None:
    """A rule that keeps everything gives weights 1: the ordinary procedure, exactly."""
    rule = SoftSelection(threshold=-1e9, scale=1.0)
    rng = np.random.default_rng(4)
    s_cal = np.abs(rng.normal(size=50))
    w = rule.probability(rng.normal(size=50))
    assert weighted_conformal_quantile(s_cal, w, 1.0, 0.10) == conformal_quantile(s_cal, 0.10)


# --- The randomized selection in ``solve`` ----------------------------------------------


class _Line:
    """A surrogate whose value is the first coordinate (protocol only)."""

    indicator: Indicator = "sDA"

    def evaluate(self, x: np.ndarray, orientation: Orientation, *, glazing: object = None) -> float:
        return float(x[0])

    def gradient(
        self, x: np.ndarray, orientation: Orientation, *, glazing: object = None
    ) -> np.ndarray:
        unit: np.ndarray = np.eye(x.size)[0]
        return unit

    def uncertainty(
        self, x: np.ndarray, orientation: Orientation, *, glazing: object = None
    ) -> float:
        return 1.0


def test_the_randomized_selection_keeps_with_the_rule_probability() -> None:
    from archlux.solve.selection import select_randomized

    rule = SoftSelection(threshold=0.0, scale=1.0)
    points = [(np.array([v, 0.0]), Orientation(180.0)) for v in np.linspace(-3, 3, 4000)]
    out = select_randomized(_Line(), points, rule.probability, seed=5)
    assert np.allclose(out.predictions, [x[0] for x, _ in points])
    assert np.allclose(out.probabilities, rule.probability(out.predictions))
    low = out.predictions < -1.0
    assert out.kept[out.predictions >= 0.0].all()
    assert abs(out.kept[low].mean() - out.probabilities[low].mean()) < 0.05
    again = select_randomized(_Line(), points, rule.probability, seed=5)
    assert np.array_equal(out.kept, again.kept)
    assert list(out.indices) == list(np.flatnonzero(out.kept))


@pytest.mark.parametrize("bad", [0.0, -0.1, 1.5, math.nan])
def test_the_randomized_selection_refuses_a_probability_outside_0_1(bad: float) -> None:
    from archlux.solve.selection import select_randomized

    points = [(np.array([1.0]), Orientation(0.0))] * 3
    with pytest.raises(InvariantViolation, match="probabilit"):
        select_randomized(_Line(), points, lambda p: np.full(p.size, bad), seed=0)
