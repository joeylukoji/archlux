"""Resemblance metrics of a repaired plan (``archlux.bench.resemblance``, PLAN.md 6.5)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from archlux.bench.resemblance import adjacency, resemblance
from archlux.types import Plan, Room

OUTLINE = ((0.0, 0.0), (6.0, 0.0), (6.0, 4.0), (0.0, 4.0))


def _plan(*rooms: Room) -> Plan:
    return Plan(rooms=rooms, outline=OUTLINE)


A = Room(id="a", type="living_room", x=0.0, y=0.0, w=3.0, h=4.0)
B = Room(id="b", type="bedroom", x=3.0, y=0.0, w=3.0, h=2.0)
C = Room(id="c", type="kitchen", x=3.0, y=2.0, w=3.0, h=2.0)


def test_identical_plans_resemble_perfectly() -> None:
    plan = _plan(A, B, C)
    got = resemblance(plan, plan)
    assert got.mean_iou == pytest.approx(1.0)
    assert got.min_iou == pytest.approx(1.0)
    assert got.adjacency_jaccard == pytest.approx(1.0)
    assert got.program_kept
    assert got.rooms_kept == 3
    assert got.mean_displacement_m == pytest.approx(0.0)
    assert got.max_displacement_m == pytest.approx(0.0)
    assert got.l1_displacement_m == pytest.approx(0.0)


def test_adjacency_reads_shared_walls_and_overlaps_but_not_corners() -> None:
    corner = Room(id="d", type="bathroom", x=6.0, y=4.0, w=1.0, h=1.0)
    assert adjacency(_plan(A, B, C, corner)) == frozenset({("a", "b"), ("a", "c"), ("b", "c")})
    overlapping = replace(B, x=2.0)  # overlaps a: an invalid input still has its neighbours
    assert ("a", "b") in adjacency(_plan(A, overlapping))


def test_a_shift_lowers_iou_and_counts_the_displacement() -> None:
    before = _plan(A, B, C)
    after = _plan(replace(A, w=2.0), replace(B, x=2.0, w=4.0), replace(C, x=2.0, w=4.0))
    got = resemblance(after, before)
    # a: 8/12; b and c: 6/8 each.
    assert got.mean_iou == pytest.approx((8 / 12 + 6 / 8 + 6 / 8) / 3)
    assert got.min_iou == pytest.approx(8 / 12)
    assert got.max_displacement_m == pytest.approx(1.0)
    assert got.mean_displacement_m == pytest.approx(1.0)
    assert got.l1_displacement_m == pytest.approx(1.0 + 2.0 + 2.0)
    assert got.adjacency_jaccard == pytest.approx(1.0)


def test_lost_adjacency_lowers_the_jaccard_index() -> None:
    before = _plan(A, B, C)
    moved = replace(C, x=0.0, y=4.0)  # c leaves b's side: a-c becomes a contact on y
    after = _plan(A, B, replace(moved, w=6.0))
    got = resemblance(after, before)
    assert got.adjacency_jaccard == pytest.approx(2 / 3)


def test_a_crushed_or_retyped_room_breaks_the_program() -> None:
    before = _plan(A, B, C)
    crushed = resemblance(_plan(A, B, replace(C, h=0.2)), before)
    assert not crushed.program_kept
    assert crushed.rooms_kept == 2
    retyped = resemblance(_plan(A, B, replace(C, type="bathroom")), before)
    assert not retyped.program_kept
    missing = resemblance(_plan(A, B), before)
    assert not missing.program_kept
    assert missing.rooms_kept == 2
    assert missing.min_iou == pytest.approx(0.0)
