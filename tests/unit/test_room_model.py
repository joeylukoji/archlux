"""Per-room perceptron, its bootstrap ensemble and the per-room surrogate (PLAN.md 6.3)."""

from __future__ import annotations

import numpy as np
import pytest

from archlux.errors import InvariantViolation
from archlux.light.protocol import Glazing, PerRoomSurrogate, room_jacobian
from archlux.light.room_features import FEATURE_NAMES, room_features
from archlux.light.room_model import (
    LearnedRoomSurrogate,
    PerceptronConfig,
    fit_room_ensemble,
    fit_room_perceptron,
)
from archlux.types import Opening, Orientation, Wall

FAST = PerceptronConfig(hidden=8, epochs=60, batch=32)


def _toy(n: int = 300, seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    features = rng.normal(size=(n, 3))
    targets = 2.0 * features[:, 0] - np.tanh(features[:, 1]) + 0.05 * rng.normal(size=n)
    groups = np.repeat(np.arange(n // 10), 10)
    return features, targets, groups


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


def test_the_perceptron_learns_a_smooth_function_and_is_seeded() -> None:
    features, targets, _ = _toy()
    model = fit_room_perceptron(features, targets, seed=3, config=FAST)
    assert _spearman(model.predict(features), targets) > 0.95
    again = fit_room_perceptron(features, targets, seed=3, config=FAST)
    np.testing.assert_array_equal(model.predict(features), again.predict(features))


def test_a_constant_feature_does_not_divide_by_zero() -> None:
    features, targets, _ = _toy()
    features[:, 2] = 1.0
    model = fit_room_perceptron(features, targets, seed=0, config=FAST)
    assert np.all(np.isfinite(model.predict(features)))


def test_mismatched_inputs_are_refused() -> None:
    features, targets, _ = _toy()
    with pytest.raises(InvariantViolation):
        fit_room_perceptron(features, targets[:-1], seed=0, config=FAST)
    model = fit_room_perceptron(features, targets, seed=0, config=FAST)
    with pytest.raises(InvariantViolation):
        model.predict(features[:, :2])


def test_the_ensemble_spread_varies_per_room() -> None:
    features, targets, groups = _toy()
    ensemble = fit_room_ensemble(features, targets, groups, seed=1, n_members=4, config=FAST)
    sigma = ensemble.spread(features)
    assert sigma.shape == (features.shape[0],)
    assert np.all(sigma > 0.0)
    assert float(sigma.std()) > 0.0
    assert _spearman(ensemble.predict(features), targets) > 0.9


def test_an_ensemble_needs_two_members() -> None:
    features, targets, groups = _toy()
    with pytest.raises(InvariantViolation):
        fit_room_ensemble(features, targets, groups, seed=1, n_members=1, config=FAST)


X = np.array([0.0, 0.0, 4.0, 5.0, 4.0, 0.0, 3.0, 3.0])
GLAZING = Glazing(
    walls=(Wall(id="s", a=(0.0, 0.0), b=(4.0, 0.0)),),
    openings=(Opening(id="o", wall_id="s", s=0.5, relative_width=0.5),),
)


def _surrogate(ensemble: bool) -> LearnedRoomSurrogate:
    rng = np.random.default_rng(2)
    features = np.vstack(
        [
            room_features(X * rng.uniform(0.5, 1.5), Orientation(deg=d), GLAZING)
            for d in rng.uniform(0.0, 360.0, size=40)
        ]
    )
    targets = features[:, FEATURE_NAMES.index("window_width")] + 0.1 * features[:, 0]
    groups = np.repeat(np.arange(40), 2)
    if ensemble:
        return LearnedRoomSurrogate(
            fit_room_ensemble(features, targets, groups, seed=0, n_members=3, config=FAST)
        )
    return LearnedRoomSurrogate(fit_room_perceptron(features, targets, seed=0, config=FAST))


@pytest.mark.parametrize("ensemble", [False, True])
def test_the_surrogate_follows_the_per_room_protocol(ensemble: bool) -> None:
    surrogate = _surrogate(ensemble)
    assert isinstance(surrogate, PerRoomSurrogate)
    assert surrogate.indicator == "sDA"
    values = surrogate.evaluate_rooms(X, Orientation(deg=10.0), glazing=GLAZING)
    assert values.shape == (2,)
    jacobian = room_jacobian(surrogate, X, Orientation(deg=10.0), glazing=GLAZING)
    assert jacobian.shape == (2, 8)
    assert np.all(np.isfinite(jacobian))


def test_only_the_ensemble_reports_a_varying_sigma() -> None:
    single = _surrogate(False).uncertainty_rooms(X, Orientation(deg=10.0), glazing=GLAZING)
    assert np.all(single > 0.0)
    assert float(np.ptp(single)) == 0.0  # the training residual scale, the same everywhere
    spread = _surrogate(True).uncertainty_rooms(X, Orientation(deg=10.0), glazing=GLAZING)
    assert np.all(spread > 0.0)
