"""Refusals of small numeric helpers: orientation statistics and acquisition.

Each one guards against an input that would otherwise produce a plausible number with
no meaning (a direction for no axes, a selection out of the pool).
"""

from __future__ import annotations

import numpy as np
import pytest

from archlux.active.selection import RandomStrategy, UncertaintyTimesDensity
from archlux.errors import InvariantViolation
from archlux.orient.circular import angular_difference, dominant_direction


@pytest.mark.parametrize(
    ("degrees", "weights", "period", "message"),
    [
        ([], None, 90.0, "no axes"),
        ([10.0], None, 0.0, "periode out of"),
        ([10.0], None, 400.0, "periode out of"),
        ([10.0, 20.0], [1.0], 90.0, "distinct le"),
        ([10.0], [-1.0], 90.0, "negative weight"),
        ([0.0, 180.0], None, 360.0, "null resultant"),
    ],
)
def test_dominant_direction_refuses(
    degrees: list[float], weights: list[float] | None, period: float, message: str
) -> None:
    with pytest.raises(InvariantViolation, match=message):
        dominant_direction(degrees, weights, period=period)


def test_angular_difference_of_opposite_directions_is_plus_180() -> None:
    assert angular_difference(0.0, 180.0) == 180.0
    assert angular_difference(180.0, 0.0) == 180.0


@pytest.mark.parametrize("strategy", [RandomStrategy(), UncertaintyTimesDensity()])
def test_selection_refuses_bad_requests(
    strategy: RandomStrategy | UncertaintyTimesDensity,
) -> None:
    ones = np.ones(4)
    with pytest.raises(InvariantViolation, match="incertitudes and densites"):
        strategy.select(ones, np.ones(3), n=1, seed=0)
    with pytest.raises(InvariantViolation, match="incertitudes and densites"):
        strategy.select(np.ones(0), np.ones(0), n=1, seed=0)
    with pytest.raises(InvariantViolation, match="n must be"):
        strategy.select(ones, ones, n=0, seed=0)
    with pytest.raises(InvariantViolation, match="number of candidates"):
        strategy.select(ones, ones, n=5, seed=0)
    with pytest.raises(InvariantViolation, match="out of bounds"):
        strategy.select(ones, ones, n=1, seed=0, excluded=np.array([4]))
    with pytest.raises(InvariantViolation, match="too few free candidates"):
        strategy.select(ones, ones, n=2, seed=0, excluded=np.array([0, 1, 2]))


@pytest.mark.parametrize("strategy", [RandomStrategy(), UncertaintyTimesDensity()])
def test_an_empty_exclusion_changes_nothing(
    strategy: RandomStrategy | UncertaintyTimesDensity,
) -> None:
    values = np.array([1.0, 2.0, 3.0, 4.0])
    plain = strategy.select(values, values, n=2, seed=3)
    empty = strategy.select(values, values, n=2, seed=3, excluded=np.array([], dtype=int))
    assert np.array_equal(plain, empty)


# --- outline pathologies of the IFC export -----------------------------------------


@pytest.mark.parametrize(
    ("outline", "codes"),
    [
        ((), []),
        (((0.0, 0.0), (1.0, 0.0)), ["solide_non_ferme:outline"]),
        (
            ((0.0, 0.0), (1.0, 0.0), (1.0, 0.0), (0.0, 1.0)),
            ["sommets_dupliques:outline"],
        ),
        (((0.0, 0.0), (2.0, 2.0), (2.0, 0.0), (0.0, 2.0)), ["auto_intersection:outline"]),
    ],
)
def test_outline_pathologies(outline: tuple[tuple[float, float], ...], codes: list[str]) -> None:
    from archlux.export.pathologies import _outline_pathologies

    assert _outline_pathologies(outline) == codes


# --- independent validator on an empty plan ----------------------------------------


def test_validator_on_a_plan_without_rooms() -> None:
    import archlux as ax
    from archlux.certify.validation import validate_plan

    plan = ax.Plan(rooms=(), walls=(), openings=(), outline=())
    ctx = ax.Context(
        structure=ax.Structure(load_bearing_walls=()),
        regulation=ax.Regulation(min_areas={}, min_width=0.0),
        orientation=0.0,
    )
    report = validate_plan(plan, ctx)
    reasons = {r.spec.id: r.reason for r in report.results}
    assert reasons["rooms.non_degenerate"] == "no room"
    assert any(reason.startswith("no room") for reason in reasons.values())
    with pytest.raises(KeyError):
        report.result("no.such.constraint")
