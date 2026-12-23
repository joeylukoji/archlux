"""Infeasibility certificates are named and checked exactly (PLAN.md batch 1.5c).

Before this batch, a conflict among the equalities of the tiling left the Farkas
auxiliary problem without an optimum: 68 of 200 noisy benchmark plans were refused with
"origines non renseignees", and no certificate was ever checked.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest
from benchmarks.guarantees.measure import MODES
from benchmarks.guarantees.scenarios import generate

import archlux
from archlux.certify.farkas import AreaTangent, verify_infeasibility
from archlux.errors import Infeasible
from archlux.geom.graph import RelativeOrder
from archlux.geom.polytope import Polytope, build_polytope
from archlux.lmo.area_certificate import area_certificate
from archlux.lmo.solver import solve
from archlux.types import Context, Orientation, Plan, Regulation, Room, Structure

_CTX = Context(
    structure=Structure(load_bearing_walls=()),
    orientation=Orientation(deg=0.0),
    outline=((0.0, 0.0), (3.0, 0.0), (3.0, 3.0), (0.0, 3.0)),
    regulation=Regulation(min_areas=(), min_width=2.0),
)
_TWO_ROOMS_IN_3M = build_polytope(
    RelativeOrder(horizontal=(("a", "b"),), vertical=(), rooms=("a", "b")), _CTX
)


def test_a_genuine_certificate_verifies_exactly() -> None:
    """Two rooms at least 2 m wide, side by side, in 3 m: no plan exists."""
    solution = solve(_TWO_ROOMS_IN_3M, np.zeros(8))
    assert solution.status == "infaisable"
    check = verify_infeasibility(
        _TWO_ROOMS_IN_3M, solution.farkas_certificate, solution.farkas_certificate_eq
    )
    assert check.verified and check.margin > 0


def test_a_forged_certificate_does_not_verify() -> None:
    """The checker trusts no one: random multipliers prove nothing."""
    forged = np.random.default_rng(3).random(_TWO_ROOMS_IN_3M.A.shape[0])
    assert not verify_infeasibility(_TWO_ROOMS_IN_3M, forged, None).verified


def test_a_feasible_system_never_verifies() -> None:
    wide = build_polytope(
        RelativeOrder(horizontal=(("a", "b"),), vertical=(), rooms=("a", "b")),
        Context(
            structure=_CTX.structure,
            orientation=_CTX.orientation,
            outline=((0.0, 0.0), (5.0, 0.0), (5.0, 3.0), (0.0, 3.0)),
            regulation=_CTX.regulation,
        ),
    )
    rng = np.random.default_rng(7)
    for _ in range(50):
        assert not verify_infeasibility(wide, rng.random(wide.A.shape[0]) * 10, None).verified


@pytest.mark.parametrize("index", range(12))
def test_tiling_conflicts_are_named_and_verified(index: int) -> None:
    """Noisy plans refused as infeasible now name their conflicting constraints."""
    mode = MODES["classic_noisy"]
    scenario = generate(17, index)
    try:
        archlux.legalize(mode.prepare(scenario), scenario.context, tiling=True)
    except Infeasible as refusal:
        assert refusal.origins, "an infeasibility must name its constraints"
        assert refusal.verified is True
    except archlux.ArchluxError:
        pass  # other refusals are not about infeasibility


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_a_non_finite_multiplier_is_not_verified(bad: float) -> None:
    """Review of batch 1.5, minor 3: a non-finite certificate fails, it does not raise."""
    y = np.ones(_TWO_ROOMS_IN_3M.A.shape[0])
    y[0] = bad
    check = verify_infeasibility(_TWO_ROOMS_IN_3M, y, None)
    assert not check.verified and check.reason == "non-finite multiplier"


# --- Certificates that need a minimum area -------------------------------------------

_SQUARE_3M = _CTX.outline


def _area_problem(area: float) -> tuple[Plan, Context]:
    """Two bedrooms side by side in 3 m x 3 m (9 m²), each at least ``area``."""
    rooms = (
        Room(id="a", type="bedroom", x=0.0, y=0.0, w=1.0, h=3.0),
        Room(id="b", type="bedroom", x=1.0, y=0.0, w=2.0, h=3.0),
    )
    ctx = Context(
        structure=_CTX.structure,
        orientation=_CTX.orientation,
        outline=_SQUARE_3M,
        regulation=Regulation(min_areas=(("bedroom", area),), min_width=0.5),
    )
    return Plan(rooms=rooms, walls=(), openings=(), outline=_SQUARE_3M), ctx


def test_a_conflict_with_a_minimum_area_is_proved_exactly() -> None:
    """2 x 5 m² do not fit in 9 m²: the rows alone do not say so, the areas do."""
    plan, ctx = _area_problem(5.0)
    with pytest.raises(Infeasible) as capture:
        archlux.legalize(plan, ctx)
    refusal = capture.value
    assert refusal.verified is True
    assert {t.room for t in refusal.area_tangents} == {"a", "b"}
    assert {"surface a", "surface b"} <= set(refusal.origins)


def _certificate(area: float) -> tuple[Polytope, dict[str, float], tuple]:
    _, ctx = _area_problem(area)
    poly = build_polytope(
        RelativeOrder(horizontal=(("a", "b"),), vertical=(), rooms=("a", "b")), ctx
    )
    minima = {"a": area, "b": area}
    found = area_certificate(poly, minima)
    assert found is not None
    y, z, raw = found
    return poly, minima, (y, z, tuple(AreaTangent(*t) for t in raw))


def test_the_tangents_are_needed_and_the_minima_are_not_taken_from_the_certificate() -> None:
    poly, minima, (y, z, tangents) = _certificate(5.0)
    assert verify_infeasibility(poly, y, z, tangents=tangents, minima=minima).verified
    assert not verify_infeasibility(poly, y, z).verified
    # The same certificate against the true minima of a feasible programme proves nothing.
    smaller = {"a": 4.0, "b": 4.0}
    assert not verify_infeasibility(poly, y, z, tangents=tangents, minima=smaller).verified
    assert not verify_infeasibility(poly, y, z, tangents=tangents).verified


def test_a_minimum_that_fits_exactly_is_never_proved_infeasible() -> None:
    """2 x 4.5 m² fill 9 m²: no tangent, right or wrong, may exclude that plan."""
    poly, _, (y, z, tangents) = _certificate(5.0)
    exact = {"a": 4.5, "b": 4.5}
    assert not verify_infeasibility(poly, y, z, tangents=tangents, minima=exact).verified
    rng = np.random.default_rng(11)
    for _ in range(300):
        forged = tuple(
            AreaTangent(room, float(rng.uniform(0.1, 9.0)), float(rng.uniform(0.0, 5.0)))
            for room in ("a", "b")
        )
        weights = rng.random(poly.A.shape[0]) * 10
        assert not verify_infeasibility(poly, weights, None, tangents=forged, minima=exact).verified


@pytest.mark.parametrize(
    "tangent",
    [
        AreaTangent("a", 0.0, 1.0),
        AreaTangent("a", -1.0, 1.0),
        AreaTangent("a", float("nan"), 1.0),
        AreaTangent("a", 1.0, float("inf")),
        AreaTangent("ghost", 1.0, 1.0),
    ],
)
def test_a_malformed_tangent_invalidates_the_certificate(tangent: AreaTangent) -> None:
    poly, minima, (y, z, tangents) = _certificate(5.0)
    minima["ghost"] = 5.0
    check = verify_infeasibility(poly, y, z, tangents=(*tangents, tangent), minima=minima)
    assert not check.verified and check.reason


def test_a_room_that_may_have_a_negative_side_cannot_use_its_area() -> None:
    """``w h >= a`` also holds for two negative sides: the tangent would then be false."""
    poly, minima, (y, z, tangents) = _certificate(5.0)
    bounds = list(poly.bounds)
    bounds[poly.index["a.w"]] = (-1.0, 3.0)
    loose = replace(poly, bounds=tuple(bounds))
    assert not verify_infeasibility(loose, y, z, tangents=tangents, minima=minima).verified


def test_no_certificate_is_claimed_for_a_feasible_programme() -> None:
    _, ctx = _area_problem(4.0)
    poly = build_polytope(
        RelativeOrder(horizontal=(("a", "b"),), vertical=(), rooms=("a", "b")), ctx
    )
    found = area_certificate(poly, {"a": 4.0, "b": 4.0})
    if found is not None:
        y, z, raw = found
        tangents = tuple(AreaTangent(*t) for t in raw)
        minima = {"a": 4.0, "b": 4.0}
        assert not verify_infeasibility(poly, y, z, tangents=tangents, minima=minima).verified
