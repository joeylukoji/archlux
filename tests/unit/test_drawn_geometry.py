"""Geometry fixes exposed by drawn plans: widest partition, seam floor, thin strips."""

from __future__ import annotations

import pytest
from shapely.geometry import Polygon

from archlux.errors import InvariantViolation
from archlux.geom.grid_repair import _merge_thin_strips
from archlux.geom.rectilinear import decompose, seam_floor
from archlux.geom.rectilinear_widest import widest_partition

# --- widest partition -------------------------------------------------------------

# A T-shaped hallway whose conventional cut leaves a 0.19 m sliver.
_T = Polygon(
    [(0, 0), (1.2, 0), (1.2, 2.0), (3.0, 2.0), (3.0, 3.2), (-1.81, 3.2), (-1.81, 2.0), (0, 2.0)]
)


def test_widest_partition_avoids_the_sliver_of_the_convention() -> None:
    parts = widest_partition(_T, max_rectangles=4)
    narrowest = min(min(p.bounds[2] - p.bounds[0], p.bounds[3] - p.bounds[1]) for p in parts)
    assert narrowest >= 1.0
    assert sum(p.area for p in parts) == pytest.approx(_T.area)


def test_decompose_rejects_an_unknown_strategy() -> None:
    with pytest.raises(InvariantViolation):
        decompose(_T, strategy="random")


def test_seam_floor_keeps_a_short_drawn_seam() -> None:
    # The arm (x 3..4) meets the body along 0.28 m only: the convention cuts at x = 3.
    l_room = Polygon([(0, 0), (4, 0), (4, 0.28), (3, 0.28), (3, 3), (0, 3)])
    room = decompose(l_room)
    assert seam_floor(room, 0.6) == pytest.approx(0.28)


def test_seam_floor_is_the_regulation_when_every_seam_is_longer() -> None:
    l_room = Polygon([(0, 0), (4, 0), (4, 0.28), (3, 0.28), (3, 3), (0, 3)])
    assert seam_floor(decompose(l_room), 0.2) == pytest.approx(0.2)
    assert seam_floor(decompose(Polygon([(0, 0), (2, 0), (2, 2), (0, 2)])), 0.6) == 0.6


# --- thin strips ------------------------------------------------------------------


def test_a_five_centimetre_strip_no_room_owns_is_merged() -> None:
    lines = [0.0, 4.30, 4.35, 8.0]
    borders = [(0, 1), (2, 3)]
    merged, new_borders, _ = _merge_thin_strips(lines, borders, {0, 3}, 0.6)
    assert len(merged) == 3
    assert new_borders[0][1] == new_borders[1][0]


def test_a_thin_strip_owned_by_a_room_is_kept() -> None:
    lines = [0.0, 4.30, 4.35, 8.0]
    borders = [(0, 1), (1, 2), (2, 3)]
    merged, _, _ = _merge_thin_strips(lines, borders, {0, 3}, 0.6)
    assert merged == lines
