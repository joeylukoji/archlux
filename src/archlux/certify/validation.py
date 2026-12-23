r"""Independent validation of a final plan, one explicit constraint at a time.

:func:`verify_exactly` answers *is this plan valid?* with five booleans. This module
answers *which rule was checked, how, against which tolerance, and with what result*, so
that a certificate can say exactly what it covers. It re-checks the **final** plan from
its coordinates alone: it reads nothing the solver produced (no LP status, no polytope,
no trace), and a plan the optimizer called admissible is accepted only if every hard
constraint below holds again here.

Constraint schema
=================
Every rule is a :class:`ConstraintSpec`: an identifier, a description, a kind (``hard``:
never violated by an accepted plan; ``soft``: reported, never blocking), parameters, a
severity and a verification method. Checking it yields a :class:`ConstraintResult`:
``satisfied``, ``violated`` or ``unknown``, with the measured worst case, the tolerance
and a reason. A check that cannot run (malformed input, a missing reference, a crash of
the geometry library) is ``unknown``, never ``satisfied``.

Hard constraints
----------------
``rooms.finite`` (dimensions finite, :math:`w, h > 0`), ``rooms.non_degenerate``
(:math:`\min(w, h) > \tau_s`), ``ids.unique``, ``rooms.no_overlap``
(:math:`\max_{i<j} |R_i \cap R_j| \le \tau_o`), ``outline.covered``
(:math:`\lambda(C \setminus U) \le \tau_g`), ``outline.contains_rooms``
(:math:`\lambda(U \setminus C) \le \tau_g`), ``rooms.min_area``
(:math:`w h \ge a_{\min} - \tau_a`, a fused room as a whole), ``rooms.min_width``
(:math:`\min(w, h) \ge w_{\min} - \tau_s` for every rectangle; a fused room as a
whole, at its narrowest point),
``structure.not_crossed``, ``structure.not_moved``, ``walls.non_degenerate``,
``openings.on_known_wall``, ``openings.within_wall``, ``openings.disjoint``,
``openings.sill_below_head`` and, when a budget is given, ``displacement.budget``. Any
extra constraint added during optimization (a cut, a frozen contact) is passed as an
:class:`ExtraConstraint` and checked with the same rules.

Soft constraint
---------------
``rooms.connected``: the rooms form one piece through shared edges.

Nature of the evidence
======================
Each result names its method. ``exact_rational`` means the stored floats were read as
exact rationals (:class:`fractions.Fraction`) and compared in exact arithmetic against a
declared tolerance: nothing is rounded, but the tolerance is part of the claim.
``geos_tolerance`` means a floating-point computation (GEOS / Shapely) compared with a
tolerance: a **numerical validation**, not a proof. :attr:`ValidationReport.evidence`
is ``"exact"`` only when every hard constraint was settled by ``exact_rational``.

Scope
=====
The report is about the explicit geometric model above, nothing else. It does **not**
establish compliance with a building code, accessibility, fire safety, structural
soundness or constructibility, and it says nothing about daylight
(:data:`NOT_COVERED`).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from fractions import Fraction
from itertools import pairwise
from math import isfinite

from shapely.geometry import Polygon
from shapely.ops import unary_union

from archlux.certify._outline import OutlineBox, exact_vertices, is_rectilinear, outline_boxes
from archlux.certify._validation_model import (
    _FIELDS as _FIELDS,
    _REPORT_VERSION as _REPORT_VERSION,
    _T as _T,
    NOT_COVERED as NOT_COVERED,
    ConstraintKind as ConstraintKind,
    ConstraintResult as ConstraintResult,
    ConstraintSpec as ConstraintSpec,
    ConstraintStatus as ConstraintStatus,
    ExtraConstraint as ExtraConstraint,
    Method as Method,
    ValidationReport as ValidationReport,
    _box as _box,
    _finite_rooms as _finite_rooms,
    _hard as _hard,
    _Linear as _Linear,
    _listing as _listing,
    _literal as _literal,
    _merged_ids as _merged_ids,
    _q as _q,
    _result as _result,
    _unknown as _unknown,
    linear_constraint as linear_constraint,
    plan_fingerprint as plan_fingerprint,
)
from archlux.certify._validation_structure import (
    _all_axis as _all_axis,
    _axis_crossing as _axis_crossing,
    _check_budget as _check_budget,
    _check_not_crossed as _check_not_crossed,
    _check_not_moved as _check_not_moved,
    _check_on_known_wall as _check_on_known_wall,
    _check_openings_disjoint as _check_openings_disjoint,
    _check_sill as _check_sill,
    _check_walls as _check_walls,
    _check_within_wall as _check_within_wall,
    _crossings as _crossings,
    _extent as _extent,
    _is_axis as _is_axis,
    _wall_index as _wall_index,
    _wall_length as _wall_length,
)
from archlux.certify.proof import (
    _fused_area,
    _outline_polygon,
    _rectangle,
    _share_an_edge,
)
from archlux.errors import ArchluxError, InvalidInput
from archlux.geom.rectilinear import RectilinearRoom
from archlux.geom.width import local_width
from archlux.tolerances import AREA_PROOF_M2, GAP_M2, OVERLAP_M2, SNAP_M
from archlux.types import Context, Evidence, Plan

__all__ = [
    "NOT_COVERED",
    "ConstraintKind",
    "ConstraintResult",
    "ConstraintSpec",
    "ConstraintStatus",
    "Evidence",
    "ExtraConstraint",
    "Method",
    "ValidationReport",
    "linear_constraint",
    "plan_fingerprint",
    "validate_plan",
]


# Evidence (nature of a whole report) is defined once, in archlux.types.


# --- helpers -----------------------------------------------------------------------


# --- room checks -------------------------------------------------------------------


def _check_finite(plan: Plan) -> ConstraintResult:
    spec = _hard(
        "rooms.finite",
        "every room has finite x, y and positive finite w, h",
        "exact_rational",
        0.0,
        "count",
    )
    bad = [
        r.id
        for r in plan.rooms
        if not (all(isfinite(v) for v in (r.x, r.y, r.w, r.h)) and r.w > 0.0 and r.h > 0.0)
    ]
    return _result(
        spec,
        not bad,
        float(len(bad)),
        f"malformed rooms: {_listing(bad)}" if bad else "all rooms well formed",
    )


def _check_ids(plan: Plan) -> ConstraintResult:
    spec = _hard(
        "ids.unique",
        "room, wall and opening identifiers are unique",
        "exact_rational",
        0.0,
        "count",
    )
    duplicates: list[str] = []
    for kind, ids in (
        ("room", [r.id for r in plan.rooms]),
        ("wall", [w.id for w in plan.walls]),
        ("opening", [o.id for o in plan.openings]),
    ):
        counts = Counter(ids)
        duplicates.extend(f"{kind} {i}" for i, n in sorted(counts.items()) if n > 1)
    return _result(
        spec,
        not duplicates,
        float(len(duplicates)),
        f"duplicates: {_listing(duplicates)}" if duplicates else "no duplicate",
    )


def _check_non_degenerate(plan: Plan) -> ConstraintResult:
    spec = _hard(
        "rooms.non_degenerate",
        "no room side is shorter than the snapping tolerance",
        "exact_rational",
        SNAP_M,
        "m",
    )
    if not plan.rooms:
        return _result(spec, True, None, "no room")
    smallest = min(min(_q(r.w), _q(r.h)) for r in plan.rooms)
    bad = [r.id for r in plan.rooms if min(_q(r.w), _q(r.h)) <= _q(SNAP_M)]
    return _result(
        spec,
        not bad,
        float(smallest),
        f"near-zero rooms: {_listing(bad)}" if bad else "every side is long enough",
    )


def _check_overlap(plan: Plan) -> ConstraintResult:
    spec = _hard(
        "rooms.no_overlap", "no two rooms share interior area", "exact_rational", OVERLAP_M2, "m2"
    )
    boxes = [(r.id, _box(r)) for r in plan.rooms]
    worst, offenders = Fraction(0), []
    for i, (a_id, (ax0, ay0, ax1, ay1)) in enumerate(boxes):
        for b_id, (bx0, by0, bx1, by1) in boxes[i + 1 :]:
            dx, dy = min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)
            if dx <= 0 or dy <= 0:
                continue
            area = dx * dy
            worst = max(worst, area)
            if area > _q(OVERLAP_M2):
                offenders.append(f"{a_id}|{b_id} ({float(area):.3g} m2)")
    return _result(
        spec,
        not offenders,
        float(worst),
        f"overlapping pairs: {_listing(offenders)}" if offenders else "no overlap",
    )


def _covered_lengths(
    intervals: list[tuple[Fraction, Fraction]], low: Fraction, high: Fraction
) -> tuple[Fraction, Fraction]:
    """Length of the union of ``intervals``, and of its part inside ``[low, high]``.

    Parameters
    ----------
    intervals : list of (Fraction, Fraction)
        Closed intervals, possibly overlapping.
    low, high : Fraction
        Window of the outline on the same axis.

    Returns
    -------
    tuple of Fraction
        ``(union length, union length inside the window)``, exact.
    """
    total, inside = Fraction(0), Fraction(0)
    start: Fraction | None = None
    end = Fraction(0)
    for a, b in [*sorted(intervals), (None, None)]:
        if start is not None and (a is None or a > end):
            total += end - start
            inside += max(Fraction(0), min(end, high) - max(start, low))
            start = None
        if a is None or b is None:
            break
        if start is None:
            start, end = a, b
        else:
            end = max(end, b)
    return total, inside


def _exact_coverage(
    plan: Plan, bounds: tuple[Fraction, Fraction, Fraction, Fraction]
) -> tuple[Fraction, Fraction]:
    """Exact uncovered area of one box, and exact area of the rooms outside it.

    A sweep over the x-slabs between consecutive vertical edges: in each slab, the union
    of the y-intervals of the rooms spanning it is merged exactly.

    Parameters
    ----------
    plan : Plan
        Plan whose rooms are swept.
    bounds : tuple of Fraction
        ``(x0, y0, x1, y1)`` of the box.

    Returns
    -------
    tuple of Fraction
        ``(uncovered area, overhang area)``, in square metres.
    """
    x0, y0, x1, y1 = bounds
    boxes = [_box(r) for r in plan.rooms]
    xs = sorted({x0, x1, *(b[0] for b in boxes), *(b[2] for b in boxes)})
    union, inside = Fraction(0), Fraction(0)
    for left, right in pairwise(xs):
        spans = [(b[1], b[3]) for b in boxes if b[0] <= left and b[2] >= right]
        total, within = _covered_lengths(spans, y0, y1)
        width = right - left
        union += width * total
        if x0 <= left and right <= x1:
            inside += width * within
    outline_area = (x1 - x0) * (y1 - y0)
    return outline_area - inside, union - inside


def _exact_outline(ctx: Context) -> list[OutlineBox] | None:
    """Disjoint boxes of a rectilinear outline, ``None`` for any other outline.

    Parameters
    ----------
    ctx : Context
        Context providing the outline.

    Returns
    -------
    list of OutlineBox or None
        The boxes, or ``None`` when the outline is degenerate or has an oblique edge.
    """
    if _outline_polygon(ctx.outline) is None or not is_rectilinear(ctx.outline):
        return None
    return outline_boxes(exact_vertices(ctx.outline))


def _coverage(plan: Plan, ctx: Context) -> tuple[Method, float, float]:
    """``(method, uncovered, overhang)`` areas, exact on a rectilinear outline.

    Parameters
    ----------
    plan : Plan
        Plan to measure.
    ctx : Context
        Context providing the outline.

    Returns
    -------
    tuple
        The method used and the two areas, in square metres.

    Raises
    ------
    InvalidInput
        If the outline is degenerate.
    """
    outline = _exact_outline(ctx)
    if outline is not None:
        areas = [(x1 - x0) * (y1 - y0) for x0, x1, y0, y1 in outline]
        parts = [_exact_coverage(plan, (x0, y0, x1, y1)) for x0, x1, y0, y1 in outline]
        uncovered = sum((missing for missing, _ in parts), Fraction(0))
        # Rooms' union = its part in any one box plus its part outside that box.
        union = areas[0] - parts[0][0] + parts[0][1]
        overhang = union - (sum(areas, Fraction(0)) - uncovered)
        return "exact_rational", float(uncovered), float(overhang)
    envelope = _outline_polygon(ctx.outline)
    if envelope is None:
        raise InvalidInput("ctx.outline", "degenerate outline: no tiling can be defined")
    union = unary_union([_rectangle(r) for r in plan.rooms]) if plan.rooms else Polygon()
    return (
        "geos_tolerance",
        float(envelope.difference(union).area),
        float(union.difference(envelope).area),
    )


def _check_coverage(plan: Plan, ctx: Context) -> tuple[ConstraintResult, ConstraintResult]:
    method: Method = "exact_rational" if _exact_outline(ctx) else "geos_tolerance"
    covered = _hard(
        "outline.covered", "the rooms cover the whole outline (no gap)", method, GAP_M2, "m2"
    )
    contained = _hard(
        "outline.contains_rooms", "no room lies outside the outline", method, GAP_M2, "m2"
    )
    try:
        method, uncovered, overhang = _coverage(plan, ctx)
    except (ValueError, ArithmeticError) as err:
        return _unknown(covered, str(err)), _unknown(contained, str(err))
    return (
        _result(covered, uncovered <= GAP_M2, uncovered, f"uncovered area {uncovered:.6g} m2"),
        _result(contained, overhang <= GAP_M2, overhang, f"area outside {overhang:.6g} m2"),
    )


def _plain_area_margins(
    plan: Plan, ctx: Context, fused: set[str]
) -> tuple[list[Fraction], list[str]]:
    """Exact margin ``w h - a_min`` of every plain room with a minimum, and the offenders.

    Parameters
    ----------
    plan : Plan
        Plan to check.
    ctx : Context
        Context providing the minimum areas.
    fused : set of str
        Sub-rectangles of fused rooms, checked as a whole elsewhere.

    Returns
    -------
    tuple of (list of Fraction, list of str)
        The margins, and one message per room below its minimum.
    """
    slack: list[Fraction] = []
    offenders: list[str] = []
    for room in plan.rooms:
        minimum = ctx.regulation.min_area(room.type)
        if room.id in fused or minimum <= 0.0:
            continue
        margin = _q(room.w) * _q(room.h) - _q(minimum)
        slack.append(margin)
        if margin + _q(AREA_PROOF_M2) < 0:
            offenders.append(f"{room.id} ({float(margin):.3g} m2 short)")
    return slack, offenders


def _check_min_area(
    plan: Plan, ctx: Context, merges: tuple[RectilinearRoom, ...]
) -> ConstraintResult:
    method: Method = "geos_tolerance" if merges else "exact_rational"
    spec = _hard(
        "rooms.min_area",
        "every room reaches the minimum area of its type",
        method,
        AREA_PROOF_M2,
        "m2",
    )
    slack, offenders = _plain_area_margins(plan, ctx, _merged_ids(merges))
    by_id = {room.id: room for room in plan.rooms}
    for fused_room in merges:
        if any(rect.id in by_id for rect in fused_room.rectangles):
            offenders.extend(_fused_area(fused_room, by_id, ctx))
    worst = float(min(slack)) if slack else None
    return _result(
        spec,
        not offenders,
        worst,
        f"below minimum: {_listing(offenders)}" if offenders else "every minimum met",
    )


def _check_min_width(
    plan: Plan, ctx: Context, merges: tuple[RectilinearRoom, ...] = ()
) -> ConstraintResult:
    # A rectangle of a fused room is a piece of a decomposition, not a room: a thin
    # piece glued along its length is not narrow. A fused room is measured as a whole,
    # at its narrowest point (``geom.width.local_width``), so a notch is caught.
    width = ctx.regulation.min_width
    fused = _merged_ids(merges)
    spec = _hard(
        "rooms.min_width",
        "every rectangle is at least the minimum width wide",
        "exact_rational",
        SNAP_M,
        "m",
        min_width=width,
    )
    if not plan.rooms:
        return _result(spec, True, None, "no room")
    margins = {r.id: min(_q(r.w), _q(r.h)) - _q(width) for r in plan.rooms if r.id not in fused}
    margins |= _fused_width_margins(plan, merges, _q(width))
    if not margins:
        return _result(spec, True, None, "every room is fused; seams carry the width")
    bad = [f"{rid} ({float(m):.3g} m)" for rid, m in margins.items() if m + _q(SNAP_M) < 0]
    return _result(
        spec,
        not bad,
        float(min(margins.values())),
        f"too narrow: {_listing(bad)}" if bad else f"all at least {width:g} m wide",
    )


def _fused_width_margins(
    plan: Plan, merges: tuple[RectilinearRoom, ...], width: Fraction
) -> dict[str, Fraction]:
    """Exact width margin of every fused room, measured at its narrowest point.

    Parameters
    ----------
    plan : Plan
        Plan whose rooms hold the sub-rectangles.
    merges : tuple of RectilinearRoom
        Fused rooms.
    width : Fraction
        Minimum width.

    Returns
    -------
    dict of str to Fraction
        Fused room id to its width minus ``width``.
    """
    by_id = {r.id: r for r in plan.rooms}
    margins = {}
    for fused_room in merges:
        members = [by_id[r.id] for r in fused_room.rectangles if r.id in by_id]
        boxes = [(_q(m.x), _q(m.y), _q(m.x) + _q(m.w), _q(m.y) + _q(m.h)) for m in members]
        if boxes:
            margins[fused_room.id] = local_width(boxes, _q(SNAP_M)) - width
    return margins


# --- structure and walls -----------------------------------------------------------


# --- openings ----------------------------------------------------------------------


# --- displacement and connectivity -------------------------------------------------


def _check_connected(plan: Plan) -> ConstraintResult:
    spec = ConstraintSpec(
        id="rooms.connected",
        description="the rooms form one piece through shared edges",
        kind="soft",
        severity="warning",
        method="exact_rational",
        tolerance=SNAP_M,
        unit="count",
    )
    rooms = list(plan.rooms)
    if not rooms:
        return _result(spec, True, 0.0, "no room")
    unreached, components = set(range(len(rooms))), 0
    while unreached:
        components += 1
        frontier = [unreached.pop()]
        while frontier:
            current = rooms[frontier.pop()]
            linked = {k for k in unreached if _share_an_edge(current, rooms[k])}
            unreached -= linked
            frontier.extend(linked)
    return _result(spec, components == 1, float(components), f"{components} connected component(s)")


# --- entry point -------------------------------------------------------------------

_Check = Callable[[], "ConstraintResult | tuple[ConstraintResult, ...]"]


def _guarded(spec_id: str, check: _Check) -> tuple[ConstraintResult, ...]:
    """Run one check; a crash of the check is ``unknown``, never ``satisfied``.

    Parameters
    ----------
    spec_id : str
        Identifier reported if the check crashes.
    check : callable
        The check, without arguments.

    Returns
    -------
    tuple of ConstraintResult
        Its results, or one ``unknown`` result naming the exception.
    """
    try:
        out = check()
    except (ArchluxError, ArithmeticError, ValueError, AttributeError) as err:
        spec = _hard(spec_id, "check could not run", "exact_rational", 0.0, "count")
        return (_unknown(spec, f"check failed: {type(err).__name__}: {err}"),)
    return out if isinstance(out, tuple) else (out,)


def _geometric_checks(
    plan: Plan, ctx: Context, merges: tuple[RectilinearRoom, ...]
) -> list[tuple[str, _Check]]:
    return [
        ("rooms.non_degenerate", lambda: _check_non_degenerate(plan)),
        ("rooms.no_overlap", lambda: _check_overlap(plan)),
        ("outline", lambda: _check_coverage(plan, ctx)),
        ("rooms.min_area", lambda: _check_min_area(plan, ctx, merges)),
        ("rooms.min_width", lambda: _check_min_width(plan, ctx, merges)),
        ("structure.not_crossed", lambda: _check_not_crossed(plan, ctx, merges)),
    ]


def _unknown_geometry(reason: str) -> tuple[ConstraintResult, ...]:
    ids = (
        "rooms.non_degenerate",
        "rooms.no_overlap",
        "outline.covered",
        "outline.contains_rooms",
        "rooms.min_area",
        "rooms.min_width",
        "structure.not_crossed",
    )
    return tuple(
        _unknown(_hard(i, "not checked", "exact_rational", 0.0, "count"), reason) for i in ids
    )


def validate_plan(
    plan: Plan,
    ctx: Context,
    *,
    reference: Plan | None = None,
    budget: float | None = None,
    merges: tuple[RectilinearRoom, ...] = (),
    extra: tuple[ExtraConstraint, ...] = (),
) -> ValidationReport:
    """Check every explicit constraint on a final plan, independently of the optimizer.

    Parameters
    ----------
    plan : Plan
        Final plan to check (its certificate, if any, is ignored).
    ctx : Context
        Outline, load-bearing structure and regulation the plan must respect.
    reference : Plan or None, optional
        Proposed plan, needed only to check ``budget``.
    budget : float or None, optional
        Maximum displacement of any room coordinate from ``reference``, in metres.
        ``None`` leaves ``displacement.budget`` not applicable.
    merges : tuple of RectilinearRoom, optional
        Fused rooms, checked as a whole for their minimum area.
    extra : tuple of ExtraConstraint, optional
        Constraints added during optimization (cuts, frozen contacts...).

    Returns
    -------
    ValidationReport
        One result per constraint. ``valid`` is ``False`` as soon as one hard constraint
        is violated **or unknown**.

    Guarantees
    ----------
    - Geometric: exact rational comparisons against declared tolerances on a
      rectangular outline without fused rooms; GEOS with tolerances otherwise, which the
      report labels ``numeric``. See :data:`NOT_COVERED` for what is never covered.
    - Performance: **none**.

    Examples
    --------
    >>> from archlux.types import Context, Orientation, Plan, Regulation, Room, Structure
    >>> ctx = Context(structure=Structure(()), orientation=Orientation(0.0),
    ...               regulation=Regulation((), min_width=1.0),
    ...               outline=((0.0, 0.0), (4.0, 0.0), (4.0, 3.0), (0.0, 3.0)))
    >>> plan = Plan(rooms=(Room(id="a", type="bedroom", x=0.0, y=0.0, w=4.0, h=3.0),))
    >>> report = validate_plan(plan, ctx)
    >>> report.valid, report.evidence
    (True, 'exact')
    """
    results: list[ConstraintResult] = [_check_finite(plan), _check_ids(plan)]
    if _finite_rooms(plan):
        for spec_id, check in _geometric_checks(plan, ctx, merges):
            results.extend(_guarded(spec_id, check))
    else:
        results.extend(_unknown_geometry("rooms are malformed: no geometric check is meaningful"))
    for spec_id, check in (
        ("structure.not_moved", lambda: _check_not_moved(plan, ctx)),
        ("walls.non_degenerate", lambda: _check_walls(plan, ctx)),
    ):
        results.extend(_guarded(spec_id, check))
    skipped: list[tuple[str, str]] = []
    if plan.openings:
        for spec_id, check in (
            ("openings.on_known_wall", lambda: _check_on_known_wall(plan, ctx)),
            ("openings.within_wall", lambda: _check_within_wall(plan, ctx)),
            ("openings.disjoint", lambda: _check_openings_disjoint(plan, ctx)),
            ("openings.sill_below_head", lambda: _check_sill(plan)),
        ):
            results.extend(_guarded(spec_id, check))
    else:
        skipped.append(("openings.*", "the plan has no opening"))
    if budget is None:
        skipped.append(("displacement.budget", "no budget given"))
    else:
        results.append(_check_budget(plan, reference, budget))
    for constraint in extra:
        results.extend(_guarded(constraint.spec.id, lambda c=constraint: c.check(plan, ctx)))  # type: ignore[misc]
    results.extend(_guarded("rooms.connected", lambda: _check_connected(plan)))
    return ValidationReport(
        results=tuple(results),
        not_applicable=tuple(skipped),
        plan_fingerprint=plan_fingerprint(plan),
    )
