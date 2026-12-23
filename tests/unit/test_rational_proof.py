"""Tiling proved in exact rational arithmetic (PLAN.md batch 1.5b).

Edges closer than ``SNAP_M`` (1e-7 m) are identified: that is the only tolerance, on
lengths. Everything else is exact (``fractions.Fraction``): pairwise disjoint interiors,
inclusion in the outline, and the sum of room areas equal to the outline area, which
together imply that the rooms tile the outline.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings

from archlux.certify.proof import rational_tiling, verify_exactly
from archlux.types import Context, Orientation, Plan, Regulation, Room, Structure
from tests.properties.strategies import DEFAULT_CONTEXT, valid_plans

_OUTLINE = ((0.0, 0.0), (0.6, 0.0), (0.6, 1.0), (0.0, 1.0))


def _ctx(outline: tuple[tuple[float, float], ...] = _OUTLINE) -> Context:
    return Context(
        structure=Structure(load_bearing_walls=()),
        orientation=Orientation(deg=0.0),
        outline=outline,
        regulation=Regulation(min_areas=(), min_width=0.05),
    )


def _plan(*rooms: Room, outline: tuple[tuple[float, float], ...] = _OUTLINE) -> Plan:
    return Plan(rooms=rooms, walls=(), openings=(), outline=outline)


def _room(rid: str, x: float, y: float, w: float, h: float) -> Room:
    return Room(id=rid, type="bedroom", x=x, y=y, w=w, h=h)


def test_decimal_inputs_tile_exactly_despite_binary_floats() -> None:
    """0.1 + 0.2 != 0.3 in binary floating point; the identified edges make it exact."""
    plan = _plan(
        _room("a", 0.0, 0.0, 0.1, 1.0),
        _room("b", 0.1, 0.0, 0.2, 1.0),
        _room("c", 0.3, 0.0, 0.3, 1.0),
    )
    assert 0.1 + 0.2 != 0.3
    assert rational_tiling(plan, _ctx()) == ()


def test_a_real_overlap_is_reported_with_its_exact_area() -> None:
    plan = _plan(_room("a", 0.0, 0.0, 0.35, 1.0), _room("b", 0.3, 0.0, 0.3, 1.0))
    (violation, *_) = rational_tiling(plan, _ctx())
    assert violation.startswith("overlap a|b:")


def test_a_gap_wider_than_the_identification_tolerance_is_reported() -> None:
    plan = _plan(_room("a", 0.0, 0.0, 0.3, 1.0), _room("b", 0.3 + 1e-6, 0.0, 0.3 - 1e-6, 1.0))
    assert any(v.startswith("gap:") for v in rational_tiling(plan, _ctx()))


def test_edges_closer_than_the_tolerance_are_the_same_line() -> None:
    plan = _plan(_room("a", 0.0, 0.0, 0.3, 1.0), _room("b", 0.3 + 5e-8, 0.0, 0.3 - 5e-8, 1.0))
    assert rational_tiling(plan, _ctx()) == ()


def test_a_room_outside_the_outline_is_reported() -> None:
    plan = _plan(_room("a", 0.0, 0.0, 0.3, 1.0), _room("b", 0.3, 0.0, 0.4, 1.0))
    assert any("outside the outline" in v for v in rational_tiling(plan, _ctx()))


def test_a_rectilinear_outline_is_handled_rationally() -> None:
    l_shape = ((0.0, 0.0), (2.0, 0.0), (2.0, 1.0), (1.0, 1.0), (1.0, 2.0), (0.0, 2.0))
    plan = _plan(_room("a", 0.0, 0.0, 2.0, 1.0), _room("b", 0.0, 1.0, 1.0, 1.0), outline=l_shape)
    assert rational_tiling(plan, _ctx(l_shape)) == ()


def test_an_oblique_outline_is_not_handled_rationally() -> None:
    oblique = ((0.0, 0.0), (2.0, 0.0), (2.0, 1.0), (0.0, 1.5))
    plan = _plan(_room("a", 0.0, 0.0, 2.0, 1.0), outline=oblique)
    assert rational_tiling(plan, _ctx(oblique)) is None


@settings(max_examples=300, deadline=None, derandomize=True)
@given(plan=valid_plans())
def test_every_guillotine_tiling_passes_the_rational_check(plan: Plan) -> None:
    assert rational_tiling(plan, DEFAULT_CONTEXT) == ()


def test_the_proof_uses_the_rational_check_on_rectangular_outlines() -> None:
    overlap = _plan(_room("a", 0.0, 0.0, 0.35, 1.0), _room("b", 0.3, 0.0, 0.3, 1.0))
    proof = verify_exactly(overlap, _ctx())
    assert not proof.valid and proof.overlap
    assert any(v.startswith("overlap a|b:") for v in proof.violations)


@pytest.mark.parametrize("width", [1e-10, 5e-10])
def test_a_sliver_below_the_tolerance_is_not_an_overlap(width: float) -> None:
    """A float sliver from the LP noise must not fail an otherwise exact tiling."""
    plan = _plan(_room("a", 0.0, 0.0, 0.3 + width, 1.0), _room("b", 0.3, 0.0, 0.3, 1.0))
    assert verify_exactly(plan, _ctx()).valid


def test_a_sliver_above_the_overlap_tolerance_is_refused() -> None:
    """Review M2: 3e-8 m x 1 m = 3e-8 m2 exceeds OVERLAP_M2, as it did before batch 1.5b."""
    plan = _plan(_room("a", 0.0, 0.0, 0.3 + 3e-8, 1.0), _room("b", 0.3, 0.0, 0.3, 1.0))
    proof = verify_exactly(plan, _ctx())
    assert not proof.valid and proof.overlap


# --- Review of batch 1.5 -------------------------------------------------------------


def test_a_program_that_fills_the_outline_exactly_is_still_legalized() -> None:
    """Review M1: two 4.5 m² bedrooms in 3 m x 3 m leave no room for an area margin.

    Batch 1.5a aimed every deficit room 1e-6 m² above its minimum and refused this
    feasible program with InvariantViolation; the loop must fall back on the exact minimum.
    """
    import archlux

    outline = ((0.0, 0.0), (3.0, 0.0), (3.0, 3.0), (0.0, 3.0))
    ctx = Context(
        structure=Structure(load_bearing_walls=()),
        orientation=Orientation(deg=0.0),
        outline=outline,
        regulation=Regulation(min_areas=(("bedroom", 4.5),), min_width=0.5),
    )
    plan = _plan(_room("a", 0.0, 0.0, 1.0, 3.0), _room("b", 1.0, 0.0, 2.0, 3.0), outline=outline)
    result = archlux.legalize(plan, ctx)
    assert result.certificate is not None and result.certificate.geometry.valid
    widths = sorted(round(room.w, 6) for room in result.rooms)
    assert widths == [1.5, 1.5]


def test_the_proof_bounds_what_edge_identification_erases() -> None:
    """Review M2: a 0.9e-7 m gap along 100 m is 9e-6 m² of uncovered floor. Identifying
    the edges must not hide it: the erased area stays bounded by the area tolerances."""
    outline = ((0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0))
    plan = _plan(
        _room("a", 0.0, 0.0, 50.0, 100.0),
        _room("b", 50.0 + 0.9e-7, 0.0, 50.0 - 0.9e-7, 100.0),
        outline=outline,
    )
    proof = verify_exactly(plan, _ctx(outline))
    assert not proof.valid and proof.gaps


_L_SHAPE = ((0.0, 0.0), (2.0, 0.0), (2.0, 1.0), (1.0, 1.0), (1.0, 2.0), (0.0, 2.0))


def test_the_proof_accepts_a_tiling_of_a_non_rectangular_outline() -> None:
    """Outlines that are not rectangles are proved exactly too."""
    plan = _plan(_room("a", 0.0, 0.0, 2.0, 1.0), _room("b", 0.0, 1.0, 1.0, 1.0), outline=_L_SHAPE)
    assert verify_exactly(plan, _ctx(_L_SHAPE)).valid


@pytest.mark.parametrize(
    ("rooms", "overlap", "gaps"),
    [
        ((("a", 0.0, 0.0, 2.0, 1.0), ("b", 0.0, 0.5, 1.0, 1.5)), True, False),
        ((("a", 0.0, 0.0, 2.0, 1.0), ("b", 0.0, 1.0, 1.0, 0.5)), False, True),
        ((("a", 0.0, 0.0, 2.0, 1.0), ("b", 0.0, 1.0, 1.5, 1.0)), False, True),
    ],
    ids=["overlap", "uncovered", "overhang"],
)
def test_the_proof_detects_faults_on_a_non_rectangular_outline(
    rooms: tuple[tuple[str, float, float, float, float], ...], overlap: bool, gaps: bool
) -> None:
    plan = _plan(*(_room(*room) for room in rooms), outline=_L_SHAPE)
    proof = verify_exactly(plan, _ctx(_L_SHAPE))
    assert not proof.valid
    assert (proof.overlap, proof.gaps) == (overlap, gaps)


def test_box_violations_are_reported_before_pairwise_overlaps() -> None:
    """``rational_tiling`` lists per-room violations first, then pairwise overlaps."""
    plan = _plan(_room("A", 0.0, 0.0, 0.6, 0.6), _room("B", 0.0, 0.5, 0.6, 0.6))
    violations = rational_tiling(plan, _ctx())
    assert violations is not None
    assert violations[0] == "gap: room B lies partly outside the outline"
    assert violations[1].startswith("overlap A|B: ")


def test_coverage_violation_none_on_exact_tiling_and_reported_on_gap() -> None:
    """``_coverage_violation`` is ``None`` iff the boxes cover the outline exactly."""
    from fractions import Fraction

    from archlux.certify.proof import _coverage_violation

    zero, half, one = Fraction(0), Fraction(1, 2), Fraction(1)
    outline = (zero, one, zero, one)
    tiled = [("A", zero, half, zero, one), ("B", half, one, zero, one)]
    assert _coverage_violation(tiled, [outline]) is None
    gapped = [("A", zero, half, zero, one)]
    assert _coverage_violation(gapped, [outline]) == "gap: uncovered area 0.5 m² (exact)"


# --- Rectilinear outlines ------------------------------------------------------------

_U_SHAPE = (
    (0.0, 0.0),
    (3.0, 0.0),
    (3.0, 2.0),
    (2.0, 2.0),
    (2.0, 1.0),
    (1.0, 1.0),
    (1.0, 2.0),
    (0.0, 2.0),
)
_U_ROOMS = (("a", 0.0, 0.0, 3.0, 1.0), ("b", 0.0, 1.0, 1.0, 1.0), ("c", 2.0, 1.0, 1.0, 1.0))


def _u_plan(*rooms: tuple[str, float, float, float, float]) -> Plan:
    return _plan(*(_room(*room) for room in rooms), outline=_U_SHAPE)


@pytest.mark.parametrize("outline", [_U_SHAPE, _U_SHAPE[::-1], (*_U_SHAPE[3:], *_U_SHAPE[:3])])
def test_a_u_shape_is_tiled_whatever_its_orientation(outline: tuple) -> None:
    assert rational_tiling(_u_plan(*_U_ROOMS), _ctx(outline)) == ()


def test_a_room_in_the_notch_of_a_u_shape_is_outside() -> None:
    plan = _u_plan(*_U_ROOMS, ("d", 1.0, 1.0, 1.0, 1.0))
    violations = rational_tiling(plan, _ctx(_U_SHAPE))
    assert violations == ("gap: room d lies partly outside the outline",)


def test_a_missing_arm_and_an_overlap_are_reported_exactly() -> None:
    ctx = _ctx(_U_SHAPE)
    assert rational_tiling(_u_plan(*_U_ROOMS[:2]), ctx) == ("gap: uncovered area 1 m² (exact)",)
    doubled = _u_plan(*_U_ROOMS, ("d", 0.0, 1.0, 0.5, 1.0))
    assert rational_tiling(doubled, ctx) == ("overlap b|d: 0.5 m² (exact)",)


def test_a_gap_below_the_identification_is_still_bounded_on_a_u_shape() -> None:
    """The raw residual bound holds on every outline, not only on a rectangle."""
    scale = 100.0
    outline = tuple((x * scale, y * scale) for x, y in _U_SHAPE)
    rooms = [_room(i, x * scale, y * scale, w * scale, h * scale) for i, x, y, w, h in _U_ROOMS]
    rooms[1] = _room("b", 0.0, scale, scale - 0.9e-7, scale)
    proof = verify_exactly(_plan(*rooms, outline=outline), _ctx(outline))
    assert not proof.valid and proof.gaps


@pytest.mark.parametrize(("offset", "valid"), [(2e-7, True), (2e-6, False)])
def test_off_a_rectangle_the_exact_areas_decide(offset: float, valid: bool) -> None:
    """An edge 2e-7 m short is a 2e-7 m² gap, within GAP_M2; 2e-6 m is not."""
    rooms = [_room(*room) for room in _U_ROOMS]
    rooms[1] = _room("b", 0.0, 1.0, 1.0 - offset, 1.0)
    plan = _plan(*rooms, outline=_U_SHAPE)
    assert verify_exactly(plan, _ctx(_U_SHAPE)).valid is valid
