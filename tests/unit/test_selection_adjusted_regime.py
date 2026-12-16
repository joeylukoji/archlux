"""The ``selection_adjusted`` regime in the certificate (PLAN.md 6.4).

Only the weighted procedure issues it; the passive and policy calibrations keep their
regimes. Its coverage is guaranteed under named assumptions, and the report says which.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

import archlux
from archlux.api import legalize_policy_settings
from archlux.certify.bound import (
    SelectionCalibration,
    bound_selection_adjusted,
    calibrate_policy,
    calibrate_selection,
    check_calibration,
)
from archlux.errors import InvalidInput, InvariantViolation
from archlux.io.json_io import from_dict, to_dict
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.objective import Daylight
from archlux.types import REGIMES, Certificate, GeometricProof, PerformanceBound
from archlux.uq.conformal import ConformalCalibrator, bound
from archlux.uq.weighted import SoftSelection
from tests.properties.strategies import DEFAULT_CONTEXT


def _objective() -> Daylight:
    return Daylight(AnalyticSurrogate(), q_hat=1.0)


def _plan() -> archlux.Plan:
    return archlux.Plan(
        rooms=(
            archlux.Room(id="a", type="living_room", x=0.0, y=0.0, w=5.0, h=9.0),
            archlux.Room(id="b", type="bedroom", x=5.0, y=0.0, w=7.0, h=9.0),
        ),
        walls=(),
        openings=(),
        outline=DEFAULT_CONTEXT.outline,
    )


def _data(n: int = 80) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(3)
    predictions = rng.normal(50.0, 5.0, n)
    return predictions, predictions + rng.normal(0.0, 1.0, n), np.ones(n)


def _selection(rule: SoftSelection | None = None, **settings: object) -> SelectionCalibration:
    predictions, truths, sigma = _data()
    return calibrate_selection(
        predictions,
        truths,
        sigma,
        rule=rule or SoftSelection(threshold=50.0, scale=5.0),
        indicator="sDA",
        settings=legalize_policy_settings(_objective(), **settings),  # type: ignore[arg-type]
    )


def _proof() -> GeometricProof:
    return GeometricProof(True, False, False, True, True, 0.0)


def test_the_new_regime_extends_the_old_ones() -> None:
    assert REGIMES == ("exchangeable", "selected", "policy_calibrated", "selection_adjusted")


def test_the_selection_adjusted_regime_is_guaranteed_the_selected_one_is_not() -> None:
    fields = {"indicator": "sDA", "value": 50.0, "lower": 45.0, "upper": 55.0}
    common = {**fields, "coverage": 0.9, "n_calibration": 50}
    assert PerformanceBound(**common, regime="selection_adjusted").coverage_guaranteed  # type: ignore[arg-type]
    assert not PerformanceBound(**common, regime="selected").coverage_guaranteed  # type: ignore[arg-type]


def test_an_unweighted_calibration_cannot_claim_the_selection_adjusted_regime() -> None:
    predictions, truths, sigma = _data()
    calibrator = ConformalCalibrator()
    calibrator.fit(predictions, truths, sigma)
    with pytest.raises(InvariantViolation, match="weighted"):
        calibrator.bound(50.0, 1.0, regime="selection_adjusted")
    with pytest.raises(InvariantViolation, match="weighted"):
        bound(50.0, calibrator.snapshot(), uncertainty=1.0, regime="selection_adjusted")


def test_the_selection_bound_weights_the_plan_by_its_keep_probability() -> None:
    calibration = _selection()
    out = bound_selection_adjusted(60.0, calibration, uncertainty=1.0)
    assert out is not None and out.regime == "selection_adjusted"
    assert out.n_calibration == 80 and out.coverage == pytest.approx(0.9)


def test_a_rule_that_keeps_everything_gives_the_policy_interval() -> None:
    predictions, truths, sigma = _data()
    settings = legalize_policy_settings(_objective())
    policy = calibrate_policy(predictions, truths, sigma, indicator="sDA", settings=settings)
    everything = _selection(rule=SoftSelection(threshold=-1e9, scale=1.0))
    adjusted = bound_selection_adjusted(52.0, everything, uncertainty=2.0)
    assert adjusted is not None
    reference = bound(52.0, policy.calibration, uncertainty=2.0, regime="policy_calibrated")
    assert (adjusted.lower, adjusted.upper) == pytest.approx((reference.lower, reference.upper))


@pytest.mark.parametrize("uncertainty", [0.0, -1.0, math.nan, math.inf])
def test_no_selection_bound_without_a_positive_finite_sigma(uncertainty: float) -> None:
    assert bound_selection_adjusted(50.0, _selection(), uncertainty=uncertainty) is None


def test_no_selection_bound_when_the_weights_leave_no_finite_quantile() -> None:
    rng = np.random.default_rng(0)
    predictions = rng.normal(0.0, 1.0, 12)
    rule = SoftSelection(threshold=10.0, scale=0.2, sharpness=1.0)  # calibration weights ~0
    calibration = calibrate_selection(
        predictions,
        predictions + 0.1,
        np.ones(12),
        rule=rule,
        indicator="sDA",
        settings=legalize_policy_settings(_objective()),
    )
    assert bound_selection_adjusted(10.0, calibration, uncertainty=1.0) is None


def test_check_calibration_accepts_a_selection_calibration() -> None:
    check_calibration(_selection())


def test_the_report_names_the_selection_rule_and_its_assumptions() -> None:
    performance = bound_selection_adjusted(60.0, _selection(), uncertainty=1.0)
    text = Certificate(geometry=_proof(), performance=performance).report()
    assert "[PREDICTION: selection-adjusted, coverage 90 %]" in text
    assert "kept by the randomized selection" in text
    assert "NOT guaranteed" not in text


def test_a_selection_adjusted_bound_survives_json() -> None:
    performance = bound_selection_adjusted(60.0, _selection(), uncertainty=1.0)
    plan = archlux.Plan(
        rooms=_plan().rooms,
        walls=(),
        openings=(),
        outline=_plan().outline,
        certificate=Certificate(geometry=_proof(), performance=performance),
    )
    back = from_dict(to_dict(plan))
    assert back.certificate is not None and back.certificate.performance == performance


def test_legalize_issues_the_selection_adjusted_regime() -> None:
    out = archlux.legalize(
        _plan(), DEFAULT_CONTEXT, objective=_objective(), calibration=_selection()
    )
    assert out.certificate is not None
    performance = out.certificate.performance
    assert performance is not None and performance.regime == "selection_adjusted"
    assert "selection-adjusted" in out.certificate.report()


def test_legalize_refuses_a_selection_calibration_of_another_policy() -> None:
    with pytest.raises(InvalidInput, match="policy"):
        archlux.legalize(
            _plan(), DEFAULT_CONTEXT, objective=_objective(), calibration=_selection(max_iter=7)
        )


def test_a_selection_calibration_refuses_mismatched_rows() -> None:
    with pytest.raises(InvariantViolation, match="length"):
        calibrate_selection(
            np.ones(20),
            np.ones(19),
            np.ones(20),
            rule=SoftSelection(0.0, 1.0),
            indicator="sDA",
            settings=(),
        )
