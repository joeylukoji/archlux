"""Per-room gradients and the explicit scalarisations (PLAN.md 6.1).

The per-room surrogate returns one value per room; Frank-Wolfe still maximises one
scalar. These tests pin that scalar: its value for each scalarisation, its gradient
against centred finite differences, and the default adapter that gives a per-room
Jacobian to a surrogate that only exposes ``evaluate_rooms``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pytest

from archlux.light.analytic import AnalyticSurrogate
from archlux.light.objective import Daylight
from archlux.light.protocol import PerRoomGradientSurrogate, PerRoomSurrogate, room_jacobian
from archlux.light.scalarisation import Scalarisation, room_intensities
from archlux.light.split_flux import SplitFluxOracle
from archlux.types import SCALARISATIONS, Orientation

SURROGATES = [AnalyticSurrogate(), SplitFluxOracle(), AnalyticSurrogate(target_indicator="ASE")]
AZIMUTHS = [Orientation(deg=0.0), Orientation(deg=143.0), Orientation(deg=250.0)]
STEP = 1e-6


def _plan(n: int, seed: int = 5) -> np.ndarray:
    """Decision vector of ``n`` rooms with sides well away from the depth kink."""
    rng = np.random.default_rng(seed)
    rooms = [
        (rng.uniform(0.0, 8.0), rng.uniform(0.0, 6.0), rng.uniform(1.0, 4.5), rng.uniform(1.0, 4.5))
        for _ in range(n)
    ]
    return np.array([v for room in rooms for v in room], dtype=float)


def _numeric_gradient(f: object, x: np.ndarray) -> np.ndarray:
    grad = np.empty_like(x)
    for i in range(x.size):
        plus, minus = x.copy(), x.copy()
        plus[i] += STEP
        minus[i] -= STEP
        grad[i] = (f(plus) - f(minus)) / (2.0 * STEP)  # type: ignore[operator]
    return grad


def _spec(kind: str) -> Scalarisation:
    return Scalarisation(kind, temperature=0.2, threshold=1.0 if kind == "share_above" else None)  # type: ignore[arg-type]


@pytest.mark.parametrize("surrogate", SURROGATES, ids=repr)
@pytest.mark.parametrize("orientation", AZIMUTHS, ids=lambda o: f"{o.deg:g}")
def test_the_room_jacobian_matches_finite_differences(
    surrogate: PerRoomGradientSurrogate, orientation: Orientation
) -> None:
    x = _plan(4)
    jacobian = surrogate.gradient_rooms(x, orientation)
    assert jacobian.shape == (4, x.size)
    for room in range(4):
        numeric = _numeric_gradient(
            lambda v, k=room: surrogate.evaluate_rooms(v, orientation)[k], x
        )
        assert jacobian[room] == pytest.approx(numeric, rel=1e-5, abs=1e-6)


@pytest.mark.parametrize("surrogate", SURROGATES, ids=repr)
def test_the_rows_of_the_jacobian_sum_to_the_plan_gradient(
    surrogate: PerRoomGradientSurrogate,
) -> None:
    x, orientation = _plan(5), Orientation(deg=143.0)
    total = surrogate.gradient_rooms(x, orientation).sum(axis=0)
    assert total == pytest.approx(surrogate.gradient(x, orientation), rel=1e-12, abs=1e-12)


@dataclass(frozen=True)
class _ValuesOnly:
    """A per-room surrogate without ``gradient_rooms``: the adapter must cope."""

    inner: AnalyticSurrogate

    def evaluate_rooms(
        self, x: np.ndarray, orientation: Orientation, *, glazing: object = None
    ) -> np.ndarray:
        del glazing
        return self.inner.evaluate_rooms(x, orientation)


def test_the_default_adapter_differentiates_a_surrogate_without_room_gradients() -> None:
    x, orientation = _plan(3), Orientation(deg=80.0)
    values_only = _ValuesOnly(AnalyticSurrogate())
    assert isinstance(values_only, PerRoomSurrogate)
    assert not isinstance(values_only, PerRoomGradientSurrogate)
    adapted = room_jacobian(values_only, x, orientation)
    exact = AnalyticSurrogate().gradient_rooms(x, orientation)
    assert adapted == pytest.approx(exact, rel=1e-5, abs=1e-6)


def test_the_area_weighted_mean_is_the_sum_over_the_total_area() -> None:
    surrogate, x, orientation = SplitFluxOracle(), _plan(4), Orientation(deg=143.0)
    areas = x[2::4] * x[3::4]
    expected = surrogate.evaluate_rooms(x, orientation).sum() / areas.sum()
    objective = Daylight(surrogate, q_hat=0.0, pessimistic=False, scalarisation="area_mean")
    assert objective.evaluate(x, orientation) == pytest.approx(expected, rel=1e-12)
    intensities = room_intensities(surrogate, x, orientation)
    assert float(areas @ intensities / areas.sum()) == pytest.approx(expected, rel=1e-12)


@pytest.mark.parametrize("temperature", [1.0, 0.1, 1e-3])
def test_the_soft_minimum_brackets_the_minimum(temperature: float) -> None:
    surrogate, x, orientation = SplitFluxOracle(), _plan(6), Orientation(deg=30.0)
    lowest = float(room_intensities(surrogate, x, orientation).min())
    objective = Daylight(
        surrogate,
        q_hat=0.0,
        pessimistic=False,
        scalarisation=Scalarisation("soft_min", temperature),
    )
    value = objective.evaluate(x, orientation)
    assert lowest - temperature * np.log(6) - 1e-12 <= value <= lowest + 1e-12


def test_the_smoothed_share_tends_to_the_counted_share() -> None:
    surrogate, x, orientation = SplitFluxOracle(), _plan(8), Orientation(deg=180.0)
    intensities = room_intensities(surrogate, x, orientation)
    threshold = float(np.median(intensities)) + 1e-3
    counted = float(np.mean(intensities > threshold))
    sharp = Scalarisation("share_above", temperature=1e-6, threshold=threshold)
    value = Daylight(surrogate, q_hat=0.0, pessimistic=False, scalarisation=sharp).evaluate(
        x, orientation
    )
    assert 0.0 <= value <= 1.0
    assert value == pytest.approx(counted, abs=1e-6)


@pytest.mark.parametrize("surrogate", SURROGATES, ids=repr)
@pytest.mark.parametrize("kind", SCALARISATIONS)
@pytest.mark.parametrize("orientation", AZIMUTHS, ids=lambda o: f"{o.deg:g}")
def test_the_scalarised_gradient_matches_finite_differences(
    surrogate: PerRoomGradientSurrogate, kind: str, orientation: Orientation
) -> None:
    x = _plan(4, seed=9)
    objective = Daylight(surrogate, q_hat=0.0, pessimistic=False, scalarisation=_spec(kind))
    numeric = _numeric_gradient(lambda v: objective.evaluate(v, orientation), x)
    assert objective.gradient(x, orientation) == pytest.approx(numeric, rel=1e-5, abs=1e-6)


def test_without_scalarisation_the_objective_is_unchanged() -> None:
    surrogate, x, orientation = AnalyticSurrogate(), _plan(3), Orientation(deg=10.0)
    plain = Daylight(surrogate, q_hat=0.0, pessimistic=False)
    assert plain.evaluate(x, orientation) == surrogate.evaluate(x, orientation)
    assert np.array_equal(plain.gradient(x, orientation), surrogate.gradient(x, orientation))


def test_a_name_and_a_spec_give_the_same_objective() -> None:
    surrogate, x, orientation = AnalyticSurrogate(), _plan(3), Orientation(deg=10.0)
    by_name = Daylight(surrogate, q_hat=0.0, pessimistic=False, scalarisation="soft_min")
    by_spec = Daylight(
        surrogate, q_hat=0.0, pessimistic=False, scalarisation=Scalarisation("soft_min")
    )
    assert by_name.evaluate(x, orientation) == by_spec.evaluate(x, orientation)


def test_the_rescaled_room_surrogate_has_the_scaled_jacobian() -> None:
    from archlux.bench.room_selection import RoomAffineSurrogate

    x, orientation = _plan(3), Orientation(deg=60.0)
    rescaled = RoomAffineSurrogate(base=AnalyticSurrogate(), scale=1.7, offset=0.4)
    assert isinstance(rescaled, PerRoomGradientSurrogate)
    numeric = np.stack(
        [
            _numeric_gradient(lambda v, k=k: rescaled.evaluate_rooms(v, orientation)[k], x)
            for k in range(3)
        ]
    )
    assert rescaled.gradient_rooms(x, orientation) == pytest.approx(numeric, rel=1e-5, abs=1e-6)


def test_the_value_alone_matches_the_value_with_gradient() -> None:
    from archlux.light.scalarisation import scalarise

    x, orientation = _plan(4), Orientation(deg=60.0)
    for kind in SCALARISATIONS:
        spec = _spec(kind)
        full = scalarise(spec, SplitFluxOracle(), x, orientation)[0]
        alone = scalarise(spec, SplitFluxOracle(), x, orientation, with_gradient=False)[0]
        assert alone == full
