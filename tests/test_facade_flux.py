"""Facade-aware split-flux oracle: the glazing, not the room shape, sets the orientation."""

from __future__ import annotations

import numpy as np
import pytest

from archlux.errors import InvariantViolation
from archlux.light.facade_flux import FacadeFluxOracle, facing_weight
from archlux.light.protocol import Glazing
from archlux.types import Opening, Orientation, Wall

# Two 4 m x 3 m rooms side by side; +y is north at azimuth 0.
X = np.array([0.0, 0.0, 4.0, 3.0, 4.0, 0.0, 4.0, 3.0])


def _glazing(*segments: tuple[tuple[float, float], tuple[float, float]]) -> Glazing:
    walls = tuple(Wall(id=f"w{k}", a=a, b=b) for k, (a, b) in enumerate(segments))
    openings = tuple(
        Opening(id=f"o{k}", wall_id=f"w{k}", s=0.5, relative_width=1.0)
        for k in range(len(segments))
    )
    return Glazing(walls=walls, openings=openings)


SOUTH_0 = ((1.0, 0.0), (3.0, 0.0))  # south wall of room 0
NORTH_1 = ((5.0, 3.0), (7.0, 3.0))  # north wall of room 1
NORTH_0 = ((1.0, 3.0), (3.0, 3.0))  # north wall of room 0


def test_south_window_beats_north_window_at_azimuth_zero() -> None:
    values = FacadeFluxOracle().evaluate_rooms(
        X, Orientation(0.0), glazing=_glazing(SOUTH_0, NORTH_1)
    )
    assert values[0] > values[1] > 0.0


def test_half_turn_swaps_the_exposures() -> None:
    values = FacadeFluxOracle().evaluate_rooms(
        X, Orientation(180.0), glazing=_glazing(SOUTH_0, NORTH_1)
    )
    assert values[1] > values[0]


def test_the_room_shape_alone_does_not_set_the_orientation() -> None:
    """Same room, same window area: only the facing of the glass changes the value."""
    oracle = FacadeFluxOracle()
    south = oracle.evaluate_rooms(X, Orientation(0.0), glazing=_glazing(SOUTH_0))[0]
    north = oracle.evaluate_rooms(X, Orientation(0.0), glazing=_glazing(NORTH_0))[0]
    ratio = facing_weight(-np.pi / 2, Orientation(0.0)) / facing_weight(np.pi / 2, Orientation(0.0))
    assert south / north == pytest.approx(ratio)


def test_a_room_without_windows_gets_no_daylight() -> None:
    values = FacadeFluxOracle().evaluate_rooms(X, Orientation(0.0), glazing=_glazing(SOUTH_0))
    assert values[1] == 0.0
    assert FacadeFluxOracle().evaluate(X, Orientation(0.0), glazing=None) == 0.0


def test_plan_value_is_the_sum_of_the_rooms() -> None:
    oracle, glazing = FacadeFluxOracle(), _glazing(SOUTH_0, NORTH_1)
    total = oracle.evaluate(X, Orientation(30.0), glazing=glazing)
    assert total == pytest.approx(
        oracle.evaluate_rooms(X, Orientation(30.0), glazing=glazing).sum()
    )


def test_more_glass_means_more_daylight_and_a_deeper_room_less() -> None:
    oracle = FacadeFluxOracle()
    small = oracle.daylight_factors(X, Orientation(0.0), glazing=_glazing(((1.5, 0.0), (2.5, 0.0))))
    large = oracle.daylight_factors(X, Orientation(0.0), glazing=_glazing(SOUTH_0))
    assert large[0] > small[0]
    deep = X.copy()
    deep[3] = 6.0
    assert oracle.daylight_factors(deep, Orientation(0.0), glazing=_glazing(SOUTH_0))[0] < large[0]


def test_gradient_matches_finite_differences() -> None:
    oracle, glazing, orientation = FacadeFluxOracle(), _glazing(SOUTH_0, NORTH_1), Orientation(20.0)
    grad = oracle.gradient(X, orientation, glazing=glazing)
    step = 1e-6
    for k in range(X.size):
        up, down = X.copy(), X.copy()
        up[k] += step
        down[k] -= step
        numeric = (
            oracle.evaluate(up, orientation, glazing=glazing)
            - oracle.evaluate(down, orientation, glazing=glazing)
        ) / (2 * step)
        assert grad[k] == pytest.approx(numeric, rel=1e-5, abs=1e-8)
    jacobian = oracle.gradient_rooms(X, orientation, glazing=glazing)
    assert jacobian.sum(axis=0) == pytest.approx(grad)


def test_facing_weights_are_calibratable() -> None:
    """A climate where north light is worth as much as south removes the preference."""
    flat = FacadeFluxOracle(facing_weights=(1.0, 0.0, 0.0))
    values = flat.evaluate_rooms(X, Orientation(0.0), glazing=_glazing(SOUTH_0, NORTH_1))
    assert values[0] == pytest.approx(values[1])


def test_rejects_a_non_positive_facing_weight() -> None:
    with pytest.raises(InvariantViolation):
        FacadeFluxOracle(facing_weights=(0.2, 0.5, 0.0))
