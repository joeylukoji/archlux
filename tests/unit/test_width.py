"""Local width of a union of rectangles, exact (``archlux.geom.width``)."""

from __future__ import annotations

from fractions import Fraction as F

from archlux.geom.width import local_width


def test_rectangle_width_is_its_short_side() -> None:
    assert local_width([(F(0), F(0), F(3), F(2))]) == F(2)


def test_wide_l_keeps_its_arm_width() -> None:
    # An L: a 3 x 1 bar and a 1 x 3 bar sharing the corner square.
    rects = [(F(0), F(0), F(3), F(1)), (F(0), F(1), F(1), F(3))]
    assert local_width(rects) == F(1)


def test_thin_piece_glued_along_its_length_is_not_narrow() -> None:
    # A 0.35 m strip glued on its long side to a 0.40 m strip: 0.75 m wide together.
    rects = [(F(0), F(0), F("0.35"), F(2)), (F("0.35"), F(0), F("0.75"), F(2))]
    assert local_width(rects) == F("0.75")


def test_notch_sets_the_width() -> None:
    # The same strips, the first 0.6 m longer at the bottom: a 0.35 m notch.
    rects = [(F(0), F(0), F("0.35"), F("2.6")), (F("0.35"), F("0.6"), F("0.75"), F("2.6"))]
    assert local_width(rects) == F("0.35")


def test_corridor_exactly_as_wide_as_the_rule() -> None:
    rects = [(F(0), F(0), F(4), F(1)), (F(3), F(1), F(4), F(5))]
    assert local_width(rects) == F(1)


def test_empty_union_has_no_width() -> None:
    assert local_width([]) == F(0)
