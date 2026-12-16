"""Weighted conformal prediction under a known selection shift (PLAN.md 6.4).

Why the passive calibration fails on a selected plan
----------------------------------------------------
Split conformal covers ``1 - alpha`` of the plans **exchangeable** with the calibration
set. Frank-Wolfe moves each plan to where the surrogate predicts more daylight, and a
designer then keeps the plans that predict best: both steps look at the prediction, so the
plans that come out sit where the surrogate overestimates (winner's curse). Measured on
synthetic two-room plans: 76.0 % [71.9 ; 80.0] at a nominal 90 %
(``results/j5_selection.md``).

What this module does, and the assumptions that make it valid
-------------------------------------------------------------
The *covariate* is the **start plan** ``Z`` (decision vector and azimuth), not the plan
Frank-Wolfe returns. The score of a calibration point is computed at the plan the
**frozen** policy returns from it, ``s(Z) = |y(pi(Z)) - y_hat(pi(Z))| / sigma(pi(Z))``.
The deterministic move ``Z -> pi(Z)`` is then part of the score, not a shift: no density
of the returned plans is needed (it has none: Frank-Wolfe lands on faces of the
polytope). What remains is the designer's choice of which returned plans to keep. It is
randomized with a **known** probability ``p(Z) = SoftSelection.probability(y_hat(pi(Z)))``
(:func:`archlux.solve.selection.select_randomized`), so a kept start plan has density
``p(Z) P(dZ) / E[p]``: a covariate shift with likelihood ratio proportional to ``p``.
Weighted split conformal (Tibshirani, Foygel Barber, Candès & Ramdas 2019) with weights
``p(Z_i)`` on the calibration points and ``p(Z)`` on the test point then covers
``>= 1 - alpha``, marginally over the calibration draw, the start plan and the coin of
the selection. This is the split-conformal case of feedback covariate shift (Fannjiang,
Bates, Angelopoulos, Listgarten & Jordan 2022): the selection depends on the data, but
only on data disjoint from the calibration set (the surrogate's training set, and the
passive calibration that fixed the policy's ``q_hat`` and the rule's threshold).

The coverage holds when all of the following hold, and only then:

1. the calibration start plans and the start plans of use are drawn from one
   distribution (exchangeable sources, as for the passive regime);
2. the policy ``pi`` (surrogate, its ``q_hat``, budget, Frank-Wolfe settings) and the
   rule ``p`` were frozen before the calibration set was looked at;
3. the plan was kept by the **randomized** rule with exactly these probabilities, which
   are all ``> 0``.

It does **not** hold for a plan kept by any other rule: a hard threshold (``p`` zero
below it: no likelihood ratio exists), a hand-picked plan, the best of a batch, or a
rule fitted on the calibration set. It is not a coverage conditional on the plan, nor on
an orientation or a level of prediction. With heavy weights the effective calibration
size shrinks (:func:`effective_sample_size`); when the test weight carries more than
``alpha`` of the mass, the quantile is infinite and no bound is published.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass

import numpy as np

from archlux.errors import InvariantViolation
from archlux.types import INDICATOR_SENSE, Indicator, PerformanceBound
from archlux.uq.conformal import dataset_fingerprint

__all__ = [
    "SoftSelection",
    "WeightedCalibration",
    "bound_weighted",
    "effective_sample_size",
    "fit_weighted",
    "weighted_conformal_quantile",
]

_RELATIVE_TOLERANCE = 1e-12
"""Rounding slack on the cumulated weights: ``9 * 0.1`` must reach ``0.9``."""

_SIGMA_MIN = 1e-12


def _finite(name: str, value: float) -> float:
    """Return ``value`` as a float, or raise if it is not finite.

    Parameters
    ----------
    name : str
        Name reported in the error.
    value : float
        Value to check.

    Returns
    -------
    float
        The value.

    Raises
    ------
    InvariantViolation
        ``value`` is ``nan`` or infinite.
    """
    number = float(value)
    if not math.isfinite(number):
        raise InvariantViolation((f"{name} must be finite, got {value!r}",))
    return number


@dataclass(frozen=True, slots=True)
class SoftSelection:
    """Randomized keep rule: ``p = min(1, exp(sharpness * (y_hat - threshold) / scale))``.

    Every plan predicted at or above ``threshold`` is kept; below it, a plan is kept with
    a probability that decays exponentially with its shortfall. Every probability is
    ``> 0``, so the likelihood ratio of kept to unselected plans exists and is known
    exactly: it is ``p`` itself, up to a constant. ``sharpness = 0`` keeps everything.

    Attributes
    ----------
    threshold : float
        Prediction above which a plan is always kept (unit of the indicator).
    scale : float
        Unit of the shortfall, ``> 0`` (unit of the indicator).
    sharpness : float
        ``>= 0``; larger keeps fewer plans below the threshold and weights more unevenly.
    """

    threshold: float
    scale: float
    sharpness: float = 1.0

    def __post_init__(self) -> None:
        """Refuse a non-finite threshold, a non-positive scale or a negative sharpness."""
        _finite("threshold", self.threshold)
        if not (_finite("scale", self.scale) > 0.0):
            raise InvariantViolation((f"scale must be > 0, got {self.scale!r}",))
        if _finite("sharpness", self.sharpness) < 0.0:
            raise InvariantViolation((f"sharpness must be >= 0, got {self.sharpness!r}",))

    @classmethod
    def from_predictions(cls, predictions: np.ndarray, *, sharpness: float = 1.0) -> SoftSelection:
        """Median and standard deviation of predictions **disjoint** from the calibration.

        Parameters
        ----------
        predictions : numpy.ndarray
            Predictions at plans returned by the frozen policy, from start plans that are
            neither calibration nor test plans (assumption 2 of the module).
        sharpness : float, optional
            See the class.

        Returns
        -------
        SoftSelection
            ``threshold = median``, ``scale = std (ddof=1)``.

        Raises
        ------
        InvariantViolation
            Fewer than two predictions, a non-finite one, or no spread.
        """
        values = np.asarray(predictions, dtype=float).ravel()
        if values.size < 2 or not bool(np.all(np.isfinite(values))):
            raise InvariantViolation(("need >= 2 finite predictions to fix a rule",))
        spread = float(np.std(values, ddof=1))
        if spread <= 0.0:
            raise InvariantViolation(("predictions without spread cannot fix a scale",))
        return cls(float(np.median(values)), spread, sharpness)

    def probability(self, predictions: np.ndarray) -> np.ndarray:
        """Keep probability of each prediction.

        Parameters
        ----------
        predictions : numpy.ndarray
            Surrogate predictions at the returned plans.

        Returns
        -------
        numpy.ndarray
            Probabilities in ``]0, 1]`` (``exp`` underflow is floored at the smallest
            positive float, so that a weight is never exactly zero).

        Raises
        ------
        InvariantViolation
            A non-finite prediction.
        """
        values = np.asarray(predictions, dtype=float).ravel()
        if not bool(np.all(np.isfinite(values))):
            raise InvariantViolation(("predictions must be finite",))
        exponent = np.minimum(0.0, self.sharpness * (values - self.threshold) / self.scale)
        return np.maximum(np.exp(exponent), np.finfo(float).tiny)


def _check_weights(weights: np.ndarray) -> np.ndarray:
    """Flatten ``weights`` and refuse any that is not finite and ``> 0``.

    Parameters
    ----------
    weights : numpy.ndarray
        Calibration weights.

    Returns
    -------
    numpy.ndarray
        The flat float vector.

    Raises
    ------
    InvariantViolation
        Empty, non-finite or non-positive weights.
    """
    vector = np.asarray(weights, dtype=float).ravel()
    if vector.size == 0 or not bool(np.all(np.isfinite(vector) & (vector > 0.0))):
        raise InvariantViolation(("weights must be non-empty, finite and > 0",))
    return vector


def effective_sample_size(weights: np.ndarray) -> float:
    """Kish effective size ``(sum w)^2 / sum w^2`` of a weighted calibration.

    Parameters
    ----------
    weights : numpy.ndarray
        Calibration weights, finite and ``> 0``.

    Returns
    -------
    float
        ``n`` for equal weights, close to 1 when one weight dominates.
    """
    w = _check_weights(weights)
    return float(w.sum() ** 2 / np.sum(w * w))


def weighted_conformal_quantile(
    scores: np.ndarray, weights: np.ndarray, test_weight: float, alpha: float
) -> float:
    """Level ``1 - alpha`` quantile of ``sum_i p_i delta(s_i) + p_test delta(+inf)``.

    ``p_i = w_i / (sum_j w_j + w_test)`` (Tibshirani et al. 2019, Theorem 2). With equal
    weights it is the split-conformal rank ``ceil((n + 1)(1 - alpha))``
    (:func:`archlux.uq.conformal.conformal_quantile`).

    Parameters
    ----------
    scores : numpy.ndarray
        Calibration scores, finite.
    weights : numpy.ndarray
        Their likelihood ratios (up to a common constant), finite and ``> 0``.
    test_weight : float
        Likelihood ratio of the point to bound, finite and ``>= 0``.
    alpha : float
        Target level in ``]0, 1[``.

    Returns
    -------
    float
        A calibration score, or ``inf`` when the scores carry less than ``1 - alpha`` of
        the mass: then no finite interval has the guarantee.

    Raises
    ------
    InvariantViolation
        Empty or misaligned arrays, non-finite scores, bad weights or ``alpha``.
    """
    s = np.asarray(scores, dtype=float).ravel()
    if s.size == 0:
        raise InvariantViolation(("empty calibration set",))
    if np.asarray(weights).size != s.size:
        raise InvariantViolation((f"length mismatch: {s.size} scores, {np.size(weights)} weights",))
    if not bool(np.all(np.isfinite(s))):
        raise InvariantViolation(("scores must be finite",))
    w = _check_weights(weights)
    w_test = float(test_weight)
    if not (math.isfinite(w_test) and w_test >= 0.0):
        raise InvariantViolation((f"test weight must be finite and >= 0, got {test_weight!r}",))
    if not 0.0 < alpha < 1.0:
        raise InvariantViolation((f"alpha outside ]0, 1[: {alpha}",))
    order = np.argsort(s, kind="stable")
    total = float(w.sum()) + w_test
    reached = np.cumsum(w[order]) >= (1.0 - alpha) * total * (1.0 - _RELATIVE_TOLERANCE)
    if not bool(reached.any()):
        return math.inf
    return float(s[order][int(np.argmax(reached))])


@dataclass(frozen=True, slots=True)
class WeightedCalibration:
    """Scores and weights of a weighted calibration, validated at construction.

    Attributes
    ----------
    scores : numpy.ndarray
        ``|y - y_hat| / sigma`` at the plans the frozen policy returned.
    weights : numpy.ndarray
        Keep probability of each calibration point under the selection rule.
    alpha : float
        Target level.
    indicator : Indicator
        Indicator of the scores.
    data_fingerprint : str
        SHA-256 of the data set **and** the weights (:func:`fit_weighted`).
    """

    scores: np.ndarray
    weights: np.ndarray
    alpha: float
    indicator: Indicator
    data_fingerprint: str

    def __post_init__(self) -> None:
        """Refuse misaligned, non-finite or non-positive inputs and unknown indicators."""
        if np.size(self.scores) != np.size(self.weights):
            raise InvariantViolation(("scores and weights differ in length",))
        if self.indicator not in INDICATOR_SENSE:
            raise InvariantViolation((f"unknown indicator: {self.indicator!r}",))
        weighted_conformal_quantile(self.scores, self.weights, 0.0, self.alpha)

    @property
    def n(self) -> int:
        """Size of the calibration set.

        Returns
        -------
        int
            Number of scores.
        """
        return int(np.size(self.scores))


def fit_weighted(
    predictions: np.ndarray,
    truths: np.ndarray,
    uncertainties: np.ndarray,
    weights: np.ndarray,
    *,
    alpha: float,
    indicator: Indicator,
) -> WeightedCalibration:
    """Normalized scores of the frozen policy's outputs, with their keep probabilities.

    Parameters
    ----------
    predictions, truths, uncertainties : numpy.ndarray
        At the plan the policy **returned** from each calibration start plan: the
        surrogate's prediction, the reference value, ``sigma`` (finite, ``>= 0``).
    weights : numpy.ndarray
        Keep probability of each of these plans under the rule (``> 0``).
    alpha : float
        Target level.
    indicator : Indicator
        Indicator of the surrogate.

    Returns
    -------
    WeightedCalibration
        Ready for :func:`bound_weighted`.

    Raises
    ------
    InvariantViolation
        Columns of different lengths, empty, non-finite values, bad weights.
    """
    pred, truth, raw = (
        np.asarray(a, dtype=float).ravel() for a in (predictions, truths, uncertainties)
    )
    if not pred.size == truth.size == raw.size == np.size(weights):
        raise InvariantViolation(
            ("predictions, truths, uncertainties and weights differ in length",)
        )
    if not all(bool(np.all(np.isfinite(a))) for a in (pred, truth, raw)) or bool(np.any(raw < 0)):
        raise InvariantViolation(
            ("predictions, truths and uncertainties must be finite, sigma >= 0",)
        )
    w = _check_weights(weights)
    digest = hashlib.sha256(dataset_fingerprint(pred, truth, raw).encode())
    digest.update(np.ascontiguousarray(w.astype("<f8")).tobytes())
    return WeightedCalibration(
        scores=np.abs(truth - pred) / np.maximum(raw, _SIGMA_MIN),
        weights=w,
        alpha=float(alpha),
        indicator=indicator,
        data_fingerprint=digest.hexdigest(),
    )


def bound_weighted(
    value: float, calibration: WeightedCalibration, *, uncertainty: float, weight: float
) -> PerformanceBound:
    """Weighted conformal interval of a plan kept by the randomized rule.

    Parameters
    ----------
    value : float
        Surrogate prediction at the returned plan.
    calibration : WeightedCalibration
        Scores and weights of the same frozen policy and rule.
    uncertainty : float
        ``sigma`` at the returned plan, finite and ``> 0``.
    weight : float
        Keep probability of this plan under the rule.

    Returns
    -------
    PerformanceBound
        ``value +/- q * sigma`` with ``regime="selection_adjusted"``: coverage
        ``>= 1 - alpha`` under the three assumptions of the module docstring, marginally.

    Raises
    ------
    InvariantViolation
        A bad ``uncertainty`` or ``weight``, or an infinite quantile (the weights leave
        less than ``1 - alpha`` of the mass on the calibration scores).
    """
    sigma = float(uncertainty)
    if not (math.isfinite(sigma) and sigma > 0.0):
        raise InvariantViolation((f"uncertainty must be finite and > 0, got {uncertainty!r}",))
    q = weighted_conformal_quantile(
        calibration.scores, calibration.weights, weight, calibration.alpha
    )
    if math.isinf(q):
        raise InvariantViolation(("infinite weighted quantile: the test weight is too heavy",))
    margin = q * sigma
    return PerformanceBound(
        indicator=calibration.indicator,
        value=float(value),
        lower=float(value) - margin,
        upper=float(value) + margin,
        coverage=1.0 - calibration.alpha,
        n_calibration=calibration.n,
        regime="selection_adjusted",
    )
