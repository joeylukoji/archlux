"""Every refusal of :mod:`archlux.uq.conformal`, with the message that names it.

A conformal bound is only as sound as its inputs; each check below is a way a caller
could otherwise get an interval that looks valid and is not.
"""

from __future__ import annotations

import numpy as np
import pytest

from archlux.errors import InvariantViolation
from archlux.uq.conformal import (
    INDICATOR_SENSE,
    Calibration,
    ConformalCalibrator,
    bound,
    conformal_quantile,
    dataset_fingerprint,
    minimal_n_conformal,
)


def _fitted(indicator: str = "sDA") -> ConformalCalibrator:
    calibrator = ConformalCalibrator(indicator=indicator)  # type: ignore[arg-type]
    rng = np.random.default_rng(0)
    y = rng.uniform(0.0, 1.0, 40)
    calibrator.fit(y + rng.normal(0.0, 0.05, 40), y, np.full(40, 0.1))
    return calibrator


@pytest.mark.parametrize("alpha", [0.0, 1.0, -0.1, 1.5])
def test_alpha_out_of_range_is_refused(alpha: float) -> None:
    with pytest.raises(InvariantViolation, match="alpha outside"):
        minimal_n_conformal(alpha)
    with pytest.raises(InvariantViolation, match="alpha outside"):
        conformal_quantile(np.ones(50), alpha)


def test_non_finite_scores_are_refused() -> None:
    with pytest.raises(InvariantViolation, match="non-finite calibration scores"):
        conformal_quantile(np.array([1.0, np.nan] * 20), 0.1)


def test_unknown_indicator_in_a_snapshot_is_refused() -> None:
    snapshot = _fitted().snapshot()
    forged = Calibration(
        scores=snapshot.scores,
        alpha=snapshot.alpha,
        indicator="lux",
        data_fingerprint=dataset_fingerprint(np.ones(3), np.ones(3), np.ones(3)),
    )
    with pytest.raises(InvariantViolation, match="unknown indicator"):
        bound(0.5, forged, uncertainty=0.1, regime="exchangeable")


@pytest.mark.parametrize(
    ("uncertainty", "message"),
    [(float("nan"), "non-finite uncertainty"), (0.0, "must be > 0"), (-1.0, "must be > 0")],
)
def test_bad_uncertainty_is_refused(uncertainty: float, message: str) -> None:
    snapshot = _fitted().snapshot()
    with pytest.raises(InvariantViolation, match=message):
        bound(0.5, snapshot, uncertainty=uncertainty, regime="exchangeable")


def test_unknown_regime_is_refused() -> None:
    with pytest.raises(InvariantViolation, match="unknown regime"):
        _fitted().bound(0.5, 0.1, regime="adversarial")  # type: ignore[arg-type]


def test_fit_refuses_misaligned_or_empty_sets() -> None:
    calibrator = ConformalCalibrator()
    with pytest.raises(InvariantViolation, match="different lengths"):
        calibrator.fit(np.ones(3), np.ones(2), np.ones(3))
    with pytest.raises(InvariantViolation, match="empty calibration set"):
        calibrator.fit(np.ones(0), np.ones(0), np.ones(0))


def test_an_unfitted_calibrator_refuses_to_bound_or_snapshot() -> None:
    calibrator = ConformalCalibrator()
    with pytest.raises(InvariantViolation, match="not fitted"):
        calibrator.bound(0.5, 0.1, regime="exchangeable")
    with pytest.raises(InvariantViolation, match="not fitted"):
        calibrator.snapshot()


def test_bound_refuses_an_unknown_or_wrong_sense() -> None:
    calibrator = _fitted("sDA")
    with pytest.raises(InvariantViolation, match="unknown sens"):
        calibrator.bound(0.5, 0.1, "==", regime="exchangeable")
    opposite = {">=": "<=", "<=": ">="}[INDICATOR_SENSE["sDA"]]
    with pytest.raises(InvariantViolation, match="incompatible"):
        calibrator.bound(0.5, 0.1, opposite, regime="exchangeable")


def test_snapshot_round_trips_into_the_free_function() -> None:
    calibrator = _fitted()
    snapshot = calibrator.snapshot()
    assert isinstance(snapshot, Calibration)
    free = bound(0.5, snapshot, uncertainty=0.1, regime="exchangeable")
    method = calibrator.bound(0.5, 0.1, regime="exchangeable")
    assert (free.lower, free.upper) == pytest.approx((method.lower, method.upper))
