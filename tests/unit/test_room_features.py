"""Per-room descriptors with openings (PLAN.md 6.3): tiny synthetic plans, no corpus."""

from __future__ import annotations

import math

import numpy as np
import pytest

from archlux.errors import InvariantViolation
from archlux.light.protocol import Glazing
from archlux.light.room_features import FEATURE_NAMES, assign_openings, room_features
from archlux.types import Opening, Orientation, Wall

# Two rooms side by side: A = [0, 4] x [0, 5], B = [4, 7] x [0, 3].
X = np.array([0.0, 0.0, 4.0, 5.0, 4.0, 0.0, 3.0, 3.0])
# A 2 m window on the bottom facade of A (y = 0), a 1 m window on the right facade of B.
WALLS = (Wall(id="s", a=(0.0, 0.0), b=(4.0, 0.0)), Wall(id="e", a=(7.0, 0.0), b=(7.0, 3.0)))
OPENINGS = (
    Opening(id="o1", wall_id="s", s=0.5, relative_width=0.5),
    Opening(id="o2", wall_id="e", s=0.5, relative_width=1.0 / 3.0),
)
GLAZING = Glazing(walls=WALLS, openings=OPENINGS)


def _column(name: str) -> int:
    return FEATURE_NAMES.index(name)


def test_one_row_per_room_and_one_column_per_name() -> None:
    features = room_features(X, Orientation(deg=0.0), GLAZING)
    assert features.shape == (2, len(FEATURE_NAMES))
    assert np.all(np.isfinite(features))


def test_area_and_window_width_land_in_the_right_room() -> None:
    features = room_features(X, Orientation(deg=0.0), GLAZING)
    assert features[:, _column("area")] == pytest.approx([20.0, 9.0])
    assert features[:, _column("n_windows")] == pytest.approx([1.0, 1.0])
    assert features[:, _column("window_width")] == pytest.approx([2.0, 1.0])


def test_depth_is_the_extent_of_the_room_away_from_its_window() -> None:
    features = room_features(X, Orientation(deg=0.0), GLAZING)
    # A is lit from y = 0: depth along y is 5 m. B is lit from x = 7: depth along x is 3 m.
    assert features[:, _column("depth")] == pytest.approx([5.0, 3.0])


def test_facing_points_away_from_the_room_and_turns_with_the_plan() -> None:
    plain = room_features(X, Orientation(deg=0.0), GLAZING)
    # The window of A faces -y (angle -90 degrees): width-weighted sine = -2.
    assert plain[0, _column("facing_sin")] == pytest.approx(-2.0)
    assert plain[0, _column("facing_cos")] == pytest.approx(0.0, abs=1e-12)
    turned = room_features(X, Orientation(deg=90.0), GLAZING)
    # Turned by +90 degrees, the same window faces +x (angle 0).
    assert turned[0, _column("facing_cos")] == pytest.approx(2.0)


def test_no_glazing_gives_zero_window_features_and_unchanged_geometry() -> None:
    bare = room_features(X, Orientation(deg=0.0), None)
    empty = room_features(X, Orientation(deg=0.0), Glazing())
    np.testing.assert_array_equal(bare, empty)
    assert bare[:, _column("n_windows")] == pytest.approx([0.0, 0.0])
    assert bare[:, _column("area")] == pytest.approx([20.0, 9.0])


def test_an_opening_on_an_unknown_wall_is_ignored() -> None:
    stray = Glazing(
        walls=WALLS, openings=(Opening(id="o3", wall_id="missing", s=0.5, relative_width=0.5),)
    )
    np.testing.assert_array_equal(
        room_features(X, Orientation(deg=0.0), stray), room_features(X, Orientation(deg=0.0), None)
    )


def test_assign_openings_returns_room_width_and_local_facing() -> None:
    assigned = assign_openings(X, GLAZING)
    assert [a.room for a in assigned] == [0, 1]
    assert assigned[0].width == pytest.approx(2.0)
    assert assigned[1].facing == pytest.approx(0.0)
    assert assigned[0].facing == pytest.approx(-math.pi / 2)


def test_a_vector_that_is_not_four_fields_per_room_is_refused() -> None:
    with pytest.raises(InvariantViolation):
        room_features(np.ones(5), Orientation(deg=0.0), None)
