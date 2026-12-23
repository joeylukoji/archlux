r"""Exact verification, **independent of the solver**.

Formula
=======
Boolean predicates, whose conjunction is ``valid``. None of them is probabilistic.

Overlap
-------
For two rectangles :math:`R_i, R_j`, the intersection area :math:`|R_i \\cap R_j|`
(GEOS / Shapely; :math:`O(n^2)` pairs, accepted). Overlap iff
:math:`|R_i \\cap R_j| > 0` beyond the numerical tolerance.

Gaps
----
Let :math:`U = \\bigcup_i R_i` and :math:`C` the outline polygon. An exact tiling
satisfies :math:`U = C` up to a null measure, tested through **both** set differences:

.. math::

    \\lambda(C \\setminus U) > \\tau \\quad\\text{(uncovered gap)}, \\qquad
    \\lambda(U \\setminus C) > \\tau \\quad\\text{(overhang)}, \\qquad
    \\tau = 10^{-6}\\,\\mathrm{m}^2.

Equal areas :math:`|\\lambda(U) - \\lambda(C)| \\le \\tau` are **not enough**: a gap of
:math:`a` m² compensated by an overhang of :math:`a` m² would pass. The set differences
refuse it. Together with :math:`\\lambda(R_i \\cap R_j)=0` for :math:`i \\ne j`, the
conjunction characterizes a tiling of :math:`C`.

Areas
-----
:math:`w_p h_p \\ge a_{\\min}(\\mathrm{type}(p))` for every room. A fused room (L, T, U,
Z), decomposed into sub-rectangles :math:`R_k`, is checked as a whole:
:math:`\\lambda(\\bigcup_k R_k) \\ge a_{\\min}`, the union being a single polygon.

Structure
---------
No room interior contains a stretch of a load-bearing wall of :math:`\\mathrm{ctx}`
(rooms shrunk by a metric tolerance, so that a room bounded by the wall is accepted;
oblique walls included). A wall the plan declares with the same ``id`` must match the
structure. Columns (``Structure.columns``) are fixed data and are not checked.

Displacement
------------
:math:`\\delta_\\infty = \\max_p \\max\\bigl(|\\Delta x|,|\\Delta y|,|\\Delta w|,|\\Delta h|\\bigr)`
in metres, relative to the reference plan; checked against an optional budget.

Derivation, tolerances and use cases: ``docs/formulas/exact-proof.md``.
"""

from __future__ import annotations

from fractions import Fraction
from math import inf, isfinite, isnan

from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

from archlux._deprecation import renamed_parameters
from archlux.certify._outline import OutlineBox, exact_vertices, is_rectilinear, outline_boxes
from archlux.geom.rectilinear import MERGE_RIGHT, RectilinearRoom, seam_floor
from archlux.geom.width import local_width
from archlux.tolerances import AREA_PROOF_M2, GAP_M2, OVERLAP_M2, SNAP_M, WALL_M
from archlux.types import Context, GeometricProof, Plan, Room, Wall

__all__ = ["GAP_TOLERANCE_M2", "max_displacement", "rational_tiling", "verify_exactly"]

GAP_TOLERANCE_M2 = GAP_M2
"""Area tolerance of the uncovered-gap and overhang detection, in square metres."""

_WALL_TOLERANCE_M = WALL_M
_AREA_TOLERANCE_M2 = AREA_PROOF_M2
_OVERLAP_TOLERANCE_M2 = OVERLAP_M2


def _format_m2(value: float) -> str:
    """An area with four decimals: two rounded equal numbers once hid a real deficit.

    Parameters
    ----------
    value
        Area in square metres.

    Returns
    -------
    str
        The area with four decimals and the unit ``m²``.
    """
    return f"{value:.4f} m²"


def _rectangle(room: Room) -> Polygon:
    """Closed rectangle of the room: lower-left corner plus (w, h).

    Parameters
    ----------
    room
        Room whose box is taken.

    Returns
    -------
    Polygon
        Rectangle spanning ``[x, x + w] × [y, y + h]``.
    """
    return box(room.x, room.y, room.x + room.w, room.y + room.h)


def _outline_polygon(outline: tuple[tuple[float, float], ...]) -> Polygon | None:
    """Polygon of the outline, or ``None`` if it is degenerate.

    Parameters
    ----------
    outline
        Vertices of the outline, in order.

    Returns
    -------
    Polygon or None
        The polygon, or ``None`` when the outline has fewer than three vertices, is invalid, or
        has no area.
    """
    if len(outline) < 3:
        return None
    polygon = Polygon(outline)
    if not polygon.is_valid or polygon.area <= 0.0:
        return None
    return polygon


def _disjoint(a: Room, b: Room) -> bool:
    """Exact rejection of two axis-aligned rectangles, without GEOS.

    Rooms are boxes: if their intervals separate on ``x`` or on ``y``, the intersection
    area is **exactly** zero. This purely arithmetic test skips the shapely call for the
    vast majority of pairs, which keeps the certification budget of §9 without changing
    any result.

    Parameters
    ----------
    a
        First room.
    b
        Second room.

    Returns
    -------
    bool
        ``True`` when the two rectangles are separated on ``x`` or on ``y``, so their
        intersection has no area.
    """
    return a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y or b.y + b.h <= a.y


def _overlaps(rooms: tuple[Room, ...]) -> tuple[bool, tuple[str, ...]]:
    """Every pair, intersection area.

    The tolerance is ``OVERLAP_M2 = 1e-9 m²``: two rooms touching along an edge
    have a null intersection and are not reported, while a 1 m by 1 nm sliver just is.
    It differs from :data:`GAP_TOLERANCE_M2`, a thousand times looser, because a gap is
    measured over the whole union, not over one pair.

    Parameters
    ----------
    rooms
        Rooms compared pairwise.

    Returns
    -------
    tuple of bool and tuple of str
        Whether any pair overlaps by more than ``OVERLAP_M2``, and one ``overlap`` message per
        offending pair.
    """
    violations: list[str] = []
    rectangles = [_rectangle(room) for room in rooms]
    for i, a in enumerate(rooms):
        for offset, b in enumerate(rooms[i + 1 :], start=i + 1):
            if _disjoint(a, b):
                continue
            area = rectangles[i].intersection(rectangles[offset]).area
            if area > _OVERLAP_TOLERANCE_M2:
                pair = "|".join(sorted((a.id, b.id)))
                violations.append(f"overlap {pair}: {_format_m2(area)}")
    return (bool(violations), tuple(violations))


def _gaps(
    rooms: tuple[Room, ...], outline: tuple[tuple[float, float], ...]
) -> tuple[bool, tuple[str, ...]]:
    """Set differences between union and outline: uncovered gap **and** overhang.

    Comparing areas only would accept a gap compensated by a room outside the outline;
    both set differences are therefore tested separately.

    Parameters
    ----------
    rooms
        Rooms whose union is compared with the outline.
    outline
        Outline vertices.

    Returns
    -------
    tuple of bool and tuple of str
        Whether an uncovered gap or an overhang exists, and the matching messages.
    """
    envelope = _outline_polygon(outline)
    if envelope is None:
        return True, ("degenerate outline: no tiling can be defined",)
    if not rooms:
        return True, ("no room",)
    union = unary_union([_rectangle(room) for room in rooms])
    uncovered = float(envelope.difference(union).area)
    overhang = float(union.difference(envelope).area)
    violations: list[str] = []
    if uncovered > GAP_TOLERANCE_M2:
        violations.append(f"gap: uncovered area {_format_m2(uncovered)}")
    if overhang > GAP_TOLERANCE_M2:
        violations.append(f"gap: overhang outside the outline {_format_m2(overhang)}")
    return (bool(violations), tuple(violations))


def _share_an_edge(a: Room, b: Room) -> bool:
    """Edges within ``SNAP_M`` of each other, sharing more than ``SNAP_M`` of length.

    Parameters
    ----------
    a
        First room.
    b
        Second room.

    Returns
    -------
    bool
        ``True`` when the two rooms share an edge longer than ``SNAP_M``.
    """

    def touch(a0: float, a1: float, b0: float, b1: float) -> bool:
        return abs(a1 - b0) <= SNAP_M or abs(b1 - a0) <= SNAP_M

    def overlap(a0: float, a1: float, b0: float, b1: float) -> bool:
        return min(a1, b1) - max(a0, b0) > SNAP_M

    ax, ay, bx, by = (a.x, a.x + a.w), (a.y, a.y + a.h), (b.x, b.x + b.w), (b.y, b.y + b.h)
    return (touch(*ax, *bx) and overlap(*ay, *by)) or (touch(*ay, *by) and overlap(*ax, *bx))


def _edge_connected(members: list[Room]) -> bool:
    """Whether the sub-rectangles form one piece through shared edges (not corners).

    Parameters
    ----------
    members
        Sub-rectangles of one fused room.

    Returns
    -------
    bool
        ``True`` when they form one piece through shared edges.
    """
    reached = {0}
    frontier = [0]
    while frontier:
        current = members[frontier.pop()]
        for k, other in enumerate(members):
            if k not in reached and _share_an_edge(current, other):
                reached.add(k)
                frontier.append(k)
    return len(reached) == len(members)


def _recorded_seams(
    fused_room: RectilinearRoom, by_id: dict[str, Room], min_contact: float
) -> tuple[str, ...]:
    """Every seam recorded in the decomposition still holds, at least ``min_contact`` long.

    The solver keeps these seams (``geom.rectilinear.overlap_constraints``); the proof
    does not take its word for it. Connectivity alone would accept a foot that slid to
    another edge, or a neck of 1e-7 m.

    Parameters
    ----------
    fused_room
        Fused room whose recorded seams are checked.
    by_id
        Rooms of the plan, by identifier.
    min_contact
        Minimal length, in metres, a seam must keep.

    Returns
    -------
    tuple of str
        One message per seam that no longer holds.
    """
    violations: list[str] = []
    for i, j, kind in fused_room.merges:
        a, b = by_id.get(fused_room.rectangles[i].id), by_id.get(fused_room.rectangles[j].id)
        if a is None or b is None:
            continue
        if kind == MERGE_RIGHT:
            gap, span = abs(a.x + a.w - b.x), min(a.y + a.h, b.y + b.h) - max(a.y, b.y)
        else:
            gap, span = abs(a.y + a.h - b.y), min(a.x + a.w, b.x + b.w) - max(a.x, b.x)
        if gap > SNAP_M or span < min_contact - SNAP_M:
            violations.append(
                f"area {fused_room.id}: seam {a.id}|{b.id} not kept "
                f"(offset {gap:.3g} m, shared {span:.4f} m < {min_contact:g} m)"
            )
    return tuple(violations)


def _fused_area(
    fused_room: RectilinearRoom, by_id: dict[str, Room], ctx: Context
) -> tuple[str, ...]:
    """Area of the recomposed polygon of a fused room against its minimum.

    The minimum applies to the room, not to each sub-rectangle. Sub-rectangles that do
    not form a single polygon (detached, or touching at a corner only) are not one
    room, and have no area to compare; every recorded seam must also still hold.

    Parameters
    ----------
    fused_room
        Fused room to measure.
    by_id
        Rooms of the plan, by identifier.
    ctx
        Context providing the minimum areas.

    Returns
    -------
    tuple of str
        Messages for an area below its minimum, or for a seam that no longer holds.
    """
    room_id = fused_room.id
    members = [by_id[r.id] for r in fused_room.rectangles if r.id in by_id]
    minimum = max(ctx.regulation.min_area(member.type) for member in members)
    seams = _recorded_seams(
        fused_room, by_id, max(seam_floor(fused_room, ctx.regulation.min_width), SNAP_M)
    )
    if seams:
        return seams
    if not _edge_connected(members):
        return (f"area {room_id}: sub-rectangles do not form one polygon",)
    narrow = _fused_width(room_id, members, ctx.regulation.min_width)
    if narrow:
        return narrow
    area = float(unary_union([_rectangle(member) for member in members]).area)
    if minimum > 0.0 and area + _AREA_TOLERANCE_M2 < minimum:
        return (f"area {room_id}: {_format_m2(area)} < {_format_m2(minimum)}",)
    return ()


def _fused_width(room_id: str, members: list[Room], min_width: float) -> tuple[str, ...]:
    """The width violation of a fused room, measured exactly at its narrowest point.

    Parameters
    ----------
    room_id
        Identifier of the fused room.
    members
        Its sub-rectangles.
    min_width
        Minimum width, in metres.

    Returns
    -------
    tuple of str
        One message when a point of the room is narrower than ``min_width``, else empty.
    """
    boxes = [
        (Fraction(m.x), Fraction(m.y), Fraction(m.x) + Fraction(m.w), Fraction(m.y) + Fraction(m.h))
        for m in members
    ]
    width = local_width(boxes, Fraction(SNAP_M))
    if width < Fraction(min_width) - Fraction(SNAP_M):
        return (f"width {room_id}: {float(width):.3g} m < {min_width:g} m",)
    return ()


def _areas(
    rooms: tuple[Room, ...], ctx: Context, merges: tuple[RectilinearRoom, ...] = ()
) -> tuple[bool, tuple[str, ...]]:
    """Area ``w h`` against ``min_area`` of the room type; fused rooms as a whole.

    Parameters
    ----------
    rooms
        Rooms of the plan.
    ctx
        Context providing the regulation.
    merges
        Fused rooms, decomposed into sub-rectangles.

    Returns
    -------
    tuple of bool and tuple of str
        Whether every room meets its minimum area (fused rooms as a whole), and the violation
        messages.
    """
    by_id = {room.id: room for room in rooms}
    groups = _fused_groups(by_id, merges)
    violations: list[str] = []
    for fused_room, _ in groups:
        violations.extend(_fused_area(fused_room, by_id, ctx))
    fused = {member.id for _, members in groups for member in members}
    for room in rooms:
        if room.id not in fused:
            violations.extend(_room_area(room, ctx))
    return (not violations, tuple(violations))


def _fused_groups(
    by_id: dict[str, Room], merges: tuple[RectilinearRoom, ...]
) -> list[tuple[RectilinearRoom, list[Room]]]:
    """Each fused room with the plan rooms it is made of, if it has any.

    Parameters
    ----------
    by_id
        Plan rooms by id.
    merges
        Fused rooms, decomposed into sub-rectangles.

    Returns
    -------
    list of tuple
        ``(fused_room, members)`` for every fused room with at least one member.
    """
    groups = []
    for fused_room in merges:
        members = [by_id[r.id] for r in fused_room.rectangles if r.id in by_id]
        if members:
            groups.append((fused_room, members))
    return groups


def _room_area(room: Room, ctx: Context) -> tuple[str, ...]:
    """The area violation of one room that is not fused, if any.

    Parameters
    ----------
    room
        Room to check.
    ctx
        Context providing the regulation.

    Returns
    -------
    tuple of str
        One message when ``w h`` is below the type's minimum, else empty.
    """
    minimum = ctx.regulation.min_area(room.type)
    if minimum > 0.0 and room.area + _AREA_TOLERANCE_M2 < minimum:
        return (f"area {room.id}: {_format_m2(room.area)} < {_format_m2(minimum)}",)
    return ()


def _same_wall(a: Wall, b: Wall) -> bool:
    """Same geometry up to tolerance, end points possibly swapped.

    Parameters
    ----------
    a
        First wall.
    b
        Second wall.

    Returns
    -------
    bool
        ``True`` when both walls have the same geometry, end points in either order.
    """

    def close(p: tuple[float, float], q: tuple[float, float]) -> bool:
        return abs(p[0] - q[0]) <= _WALL_TOLERANCE_M and abs(p[1] - q[1]) <= _WALL_TOLERANCE_M

    return (close(a.a, b.a) and close(a.b, b.b)) or (close(a.a, b.b) and close(a.b, b.a))


def _interiors(
    plan: Plan, merges: tuple[RectilinearRoom, ...], tol: float
) -> list[tuple[str, Polygon]]:
    """Interior of every room shrunk by ``tol``; a fused room as the union of its parts.

    Shrinking each sub-rectangle alone would leave out the seam between them, where a
    wall would cut the room in two (review of batches 1.7 and 1.8, C1).

    Parameters
    ----------
    plan
        Plan whose rooms are shrunk.
    merges
        Fused rooms, decomposed into sub-rectangles.
    tol
        Shrinking distance, in metres.

    Returns
    -------
    list of tuple of str and Polygon
        ``(room id, interior)`` for each room, shrunk by ``tol``.
    """
    groups = _fused_groups({room.id: room for room in plan.rooms}, merges)
    interiors: list[tuple[str, Polygon]] = [
        (
            fused_room.id,
            unary_union([_rectangle(member) for member in members]).buffer(
                -tol, join_style="mitre"
            ),
        )
        for fused_room, members in groups
    ]
    fused = {member.id for _, members in groups for member in members}
    for room in plan.rooms:
        if room.id in fused or room.w <= 2 * tol or room.h <= 2 * tol:
            continue  # a degenerate room has no interior to cross
        interiors.append(
            (room.id, box(room.x + tol, room.y + tol, room.x + room.w - tol, room.y + room.h - tol))
        )
    return interiors


def _structure(
    plan: Plan, ctx: Context, merges: tuple[RectilinearRoom, ...] = ()
) -> tuple[bool, tuple[str, ...]]:
    """No room crosses a load-bearing wall, and no load-bearing wall was moved.

    A crossing is any stretch of the wall inside a room's interior, the room being shrunk
    by ``_WALL_TOLERANCE_M`` so that a room merely bounded by the wall is accepted. A
    fused room is one interior, seams included. The test is geometric (shapely), so it
    holds for oblique walls too.

    A plan does not have to repeat the structure in ``plan.walls``: load-bearing walls
    belong to the context. If it does declare a wall of the same id, that wall must
    match the structure, otherwise it was moved.

    Parameters
    ----------
    plan
        Plan to check.
    ctx
        Context providing the load-bearing structure.
    merges
        Fused rooms, decomposed into sub-rectangles.

    Returns
    -------
    tuple of bool and tuple of str
        Whether no room crosses a load-bearing wall and no declared wall was moved, and the
        messages.
    """
    declared = {wall.id: wall for wall in plan.walls}
    violations: list[str] = []
    tol = _WALL_TOLERANCE_M
    interiors = _interiors(plan, merges, tol)
    for wall in ctx.structure.load_bearing_walls:
        stated = declared.get(wall.id)
        if stated is not None and not _same_wall(wall, stated):
            violations.append(f"structure: load-bearing wall {wall.id} moved")
        line = LineString([wall.a, wall.b])
        for room_id, interior in interiors:
            if line.intersection(interior).length > tol:
                violations.append(f"structure: room {room_id} crosses load-bearing wall {wall.id}")
    return (not violations, tuple(violations))


def _identify(values: list[Fraction], tolerance: Fraction) -> dict[Fraction, Fraction]:
    """Map each value to the first value of its group; a group spans at most ``tolerance``.

    Two edges closer than the tolerance become the same line. Groups are anchored on
    their first value, so they never chain: every member is within the tolerance of the
    anchor.

    Parameters
    ----------
    values
        Coordinates to group.
    tolerance
        Span of a group, as an exact fraction of a metre.

    Returns
    -------
    dict
        Mapping from each value to the anchor of its group.
    """
    mapping: dict[Fraction, Fraction] = {}
    anchor: Fraction | None = None
    for value in sorted(set(values)):
        if anchor is None or value - anchor > tolerance:
            anchor = value
        mapping[value] = anchor
    return mapping


_Box = tuple[str, Fraction, Fraction, Fraction, Fraction]


def _area_inside(room: OutlineBox, outline: list[OutlineBox]) -> Fraction:
    """Exact area of a room inside the outline, summed over the disjoint outline boxes.

    Parameters
    ----------
    room
        Room box ``(x0, x1, y0, y1)``.
    outline
        Disjoint boxes of the outline.

    Returns
    -------
    Fraction
        Area of the intersection, in square metres.
    """
    return sum((_area(_intersection(room, part)) for part in outline), Fraction(0))


def _box_violations(boxes: list[_Box], outline: list[OutlineBox]) -> list[str]:
    """A room thinner than the identification tolerance, or lying outside the outline.

    Extracted from :func:`rational_tiling` (PLAN.md phase 4, block 9).

    Parameters
    ----------
    boxes
        Exact boxes ``(id, x0, x1, y0, y1)`` of the rooms.
    outline
        Disjoint boxes of the outline.

    Returns
    -------
    list of str
        One message per thin room or room outside the outline.
    """
    violations: list[str] = []
    for rid, x0, x1, y0, y1 in boxes:
        if x1 <= x0 or y1 <= y0:
            violations.append(f"gap: room {rid} is thinner than the identification tolerance")
        elif _area_inside((x0, x1, y0, y1), outline) != (x1 - x0) * (y1 - y0):
            violations.append(f"gap: room {rid} lies partly outside the outline")
    return violations


def _pairwise_overlaps(boxes: list[_Box]) -> list[str]:
    """Exact pairwise overlap area of every pair of boxes, ``O(n^2)``, accepted.

    Extracted from :func:`rational_tiling` (PLAN.md phase 4, block 9).

    Parameters
    ----------
    boxes
        Exact boxes ``(id, x0, x1, y0, y1)`` of the rooms.

    Returns
    -------
    list of str
        One ``overlap`` message per pair with a positive intersection area.
    """
    violations: list[str] = []
    for i, (a, ax0, ax1, ay0, ay1) in enumerate(boxes):
        for b, bx0, bx1, by0, by1 in boxes[i + 1 :]:
            dx, dy = min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)
            if dx > 0 and dy > 0:
                pair = "|".join(sorted((a, b)))
                violations.append(f"overlap {pair}: {float(dx * dy):.6g} m² (exact)")
    return violations


def _identified_boxes(
    plan: Plan, vertices: list[tuple[Fraction, Fraction]]
) -> tuple[list[_Box], list[_Box], list[OutlineBox]]:
    """Rooms and outline as exact ``Fraction`` boxes, edges within ``SNAP_M`` identified.

    Returns the identified boxes, the raw (pre-identification) boxes for
    :func:`_raw_residuals`, and the boxes of the identified outline.

    Extracted from :func:`rational_tiling` (PLAN.md phase 4, block 9).

    Parameters
    ----------
    plan
        Plan to check.
    vertices
        Exact vertices of the outline.

    Returns
    -------
    tuple
        The identified boxes, the raw boxes, and the boxes of the identified outline.
    """
    raw: list[_Box] = [
        (
            room.id,
            Fraction(room.x),
            Fraction(room.x) + Fraction(room.w),
            Fraction(room.y),
            Fraction(room.y) + Fraction(room.h),
        )
        for room in plan.rooms
    ]
    tolerance = Fraction(SNAP_M)
    same_x = _identify([*(x for x, _ in vertices), *(v for r in raw for v in r[1:3])], tolerance)
    same_y = _identify([*(y for _, y in vertices), *(v for r in raw for v in r[3:5])], tolerance)
    outline = outline_boxes([(same_x[x], same_y[y]) for x, y in vertices])
    boxes: list[_Box] = [
        (rid, same_x[a], same_x[b], same_y[c], same_y[d]) for rid, a, b, c, d in raw
    ]
    return boxes, raw, outline


def _coverage_violation(boxes: list[_Box], outline: list[OutlineBox]) -> str | None:
    """Uncovered area, if the rooms' area does not exactly equal the outline's.

    Extracted from :func:`rational_tiling` (PLAN.md phase 4, block 9).

    Parameters
    ----------
    boxes
        Exact boxes of the rooms.
    outline
        Disjoint boxes of the outline.

    Returns
    -------
    str or None
        The uncovered-area message, or ``None`` when the rooms cover the outline exactly.
    """
    covered = sum(((x1 - x0) * (y1 - y0) for _, x0, x1, y0, y1 in boxes), Fraction(0))
    outline_area = sum((_area(part) for part in outline), Fraction(0))
    if covered == outline_area:
        return None
    missing = float(outline_area - covered)
    return f"gap: uncovered area {missing:.6g} m² (exact)"


def rational_tiling(plan: Plan, ctx: Context) -> tuple[str, ...] | None:
    """Prove, in exact rational arithmetic, that the rooms tile a rectilinear outline.

    Edges closer than ``SNAP_M`` (1e-7 m) are identified: that is the only tolerance,
    on lengths, and it does not depend on the size of the rooms. Every coordinate is
    then an exact ``Fraction`` (a binary float is an exact rational), and the check is:

    1. every room lies inside the outline;
    2. the interiors of any two rooms are disjoint;
    3. the sum of the room areas equals the area of the outline.

    The outline may be any simple polygon with horizontal and vertical edges: it is cut
    into disjoint boxes (:mod:`archlux.certify._outline`), over which both areas are sums.

    **Theorem.** 1 and 2 give ``λ(∪ R_i) = Σ λ(R_i) ≤ λ(C)``; with 3, the part of ``C``
    left uncovered has area ``λ(C) − Σ λ(R_i) = 0``: the rooms tile ``C`` up to a null
    set (no gap, no overlap).

    The identification moves edges by less than ``SNAP_M``, which can hide up to
    ``SNAP_M`` times a perimeter of area: 9e-6 m² along a 100 m edge. The theorem is
    about the identified rectangles, so the raw plan is then bounded as well, still in
    exact arithmetic (:func:`_raw_residuals`): every raw pairwise overlap is at most
    ``OVERLAP_M2``, and the raw overhang and an upper bound of the raw uncovered area
    are at most ``GAP_M2``, the tolerances of the GEOS path and of the test checker.

    On an outline that is not a rectangle, these raw bounds decide alone, as the GEOS areas
    did before: an edge 2e-7 m off its line is accepted while the areas stay within the
    tolerances. The verdict is the same as with GEOS, without its rounding. Violations of
    the identified plan are then reported only when a raw bound is exceeded.

    Parameters
    ----------
    plan : Plan
        Plan to check.
    ctx : Contexte
        Provides the outline.

    Returns
    -------
    tuple of str or None
        Violation messages (empty: exact tiling), or ``None`` when the outline is
        degenerate or has an oblique edge, in which case :func:`verify_exactly` falls
        back on the GEOS area checks and their tolerances.
    """
    if _outline_polygon(ctx.outline) is None or not is_rectilinear(ctx.outline):
        return None
    vertices = exact_vertices(ctx.outline)
    boxes, raw, outline = _identified_boxes(plan, vertices)

    violations = _box_violations(boxes, outline)
    violations += _pairwise_overlaps(boxes)
    if not violations:
        coverage = _coverage_violation(boxes, outline)
        if coverage is not None:
            violations.append(coverage)
    if not violations or len(outline) > 1:
        residuals = _raw_residuals(raw, outline_boxes(vertices))
        # Off a rectangle the areas decide, as they did with GEOS: no residual, no violation.
        violations = violations if violations and residuals else residuals
    return tuple(violations)


def _intersection(
    a: tuple[Fraction, Fraction, Fraction, Fraction],
    b: tuple[Fraction, Fraction, Fraction, Fraction],
) -> tuple[Fraction, Fraction, Fraction, Fraction] | None:
    """Exact intersection of two boxes ``(x0, x1, y0, y1)``, ``None`` if its area is null.

    Parameters
    ----------
    a
        First box ``(x0, x1, y0, y1)``.
    b
        Second box ``(x0, x1, y0, y1)``.

    Returns
    -------
    tuple or None
        The intersection box, or ``None`` when its area is null.
    """
    x0, x1 = max(a[0], b[0]), min(a[1], b[1])
    y0, y1 = max(a[2], b[2]), min(a[3], b[3])
    if x1 <= x0 or y1 <= y0:
        return None
    return x0, x1, y0, y1


def _area(box_: tuple[Fraction, Fraction, Fraction, Fraction] | None) -> Fraction:
    if box_ is None:
        return Fraction(0)
    return (box_[1] - box_[0]) * (box_[3] - box_[2])


def _raw_residuals(raw: list[_Box], outline: list[OutlineBox]) -> list[str]:
    """Bound, on the raw coordinates, what the identification may have erased.

    With ``C`` the outline and ``R_i`` the raw rooms, Bonferroni's inequality
    ``λ(∪ R_i ∩ C) ≥ Σ λ(R_i ∩ C) − Σ_{i<j} λ(R_i ∩ R_j ∩ C)`` bounds the uncovered area
    from above by ``λ(C) − Σ λ(R_i ∩ C) + Σ_{i<j} λ(R_i ∩ R_j ∩ C)``; the overhang, by
    ``Σ (λ(R_i) − λ(R_i ∩ C))``, the area of the rooms outside the outline.

    Parameters
    ----------
    raw
        Raw boxes of the rooms, before identification.
    outline
        Disjoint boxes of the outline, before identification.

    Returns
    -------
    list of str
        Messages for each bound the identification may have exceeded.
    """
    violations: list[str] = []
    rooms = [(x0, x1, y0, y1) for _, x0, x1, y0, y1 in raw]
    inside = sum((_area_inside(room, outline) for room in rooms), Fraction(0))
    overlaps = Fraction(0)
    for i, (a, ax0, ax1, ay0, ay1) in enumerate(raw):
        for b, bx0, bx1, by0, by1 in raw[i + 1 :]:
            common = _area(_intersection((ax0, ax1, ay0, ay1), (bx0, bx1, by0, by1)))
            if common > _OVERLAP_TOLERANCE_M2:
                pair = "|".join(sorted((a, b)))
                violations.append(f"overlap {pair}: {float(common):.6g} m² (exact, raw)")
            overlaps += common
    overhang = sum((_area(room) for room in rooms), Fraction(0)) - inside
    if overhang > GAP_TOLERANCE_M2:
        violations.append(
            f"gap: overhang outside the outline {float(overhang):.6g} m² (exact, raw)"
        )
    uncovered = sum((_area(part) for part in outline), Fraction(0)) - inside + overlaps
    if uncovered > GAP_TOLERANCE_M2:
        violations.append(f"gap: uncovered area at most {float(uncovered):.6g} m² (exact, raw)")
    return violations


def max_displacement(plan: Plan, reference: Plan | None) -> float:
    """L-infinity over (x, y, w, h) of the rooms sharing an identifier; 0 without reference.

    ``inf`` as soon as one difference is undefined (a NaN in the plan or the reference).

    Parameters
    ----------
    plan
        Plan whose rooms are measured.
    reference
        Proposed plan, or ``None``.

    Returns
    -------
    float
        Largest absolute change of ``x``, ``y``, ``w`` or ``h`` against the reference; zero
        without a reference, ``inf`` when undefined.
    """
    if reference is None:
        return 0.0
    by_id = {room.id: room for room in reference.rooms}
    delta = 0.0
    for room in plan.rooms:
        origin = by_id.get(room.id)
        if origin is None:
            continue
        gaps = (
            abs(room.x - origin.x),
            abs(room.y - origin.y),
            abs(room.w - origin.w),
            abs(room.h - origin.h),
        )
        if any(isnan(gap) for gap in gaps):
            # max() drops a NaN: an undefined displacement is never within a budget.
            return inf
        delta = max(delta, *gaps)
    return delta


def _malformed_rooms(plan: Plan) -> tuple[str, ...]:
    """Rooms whose dimensions are not finite and positive.

    Extracted from :func:`verify_exactly` (PLAN.md phase 4, block 9).

    Parameters
    ----------
    plan
        Plan to check.

    Returns
    -------
    tuple of str
        One message per room with a non-finite or non-positive dimension.
    """
    return tuple(
        f"room {room.id}: dimensions must be finite and positive "
        f"(x={room.x}, y={room.y}, w={room.w}, h={room.h})"
        for room in plan.rooms
        if not all(isfinite(v) for v in (room.x, room.y, room.w, room.h))
        or room.w <= 0.0
        or room.h <= 0.0
    )


def _overlap_and_gaps(
    plan: Plan, ctx: Context, rational: tuple[str, ...] | None
) -> tuple[bool, tuple[str, ...], bool, tuple[str, ...]]:
    """Overlap/gap verdicts and their violation messages.

    From the exact rational check when the outline is rectilinear (``rational`` is not
    ``None``), from GEOS otherwise. With overlapping rooms the sum of areas no longer
    measures coverage, so the rational check cannot see a gap: the gap diagnosis then
    falls back to GEOS too, keeping the report complete. The plan is invalid either way.

    Extracted from :func:`verify_exactly` (PLAN.md phase 4, block 9).

    Parameters
    ----------
    plan
        Plan to check.
    ctx
        Context providing the outline.
    rational
        Result of :func:`rational_tiling`, or ``None``.

    Returns
    -------
    tuple
        ``(overlap, overlap messages, gaps, gap messages)``.
    """
    if rational is None:
        overlap, v_overlap = _overlaps(plan.rooms)
        gaps, v_gaps = _gaps(plan.rooms, ctx.outline)
        return overlap, v_overlap, gaps, v_gaps
    v_overlap = tuple(v for v in rational if v.startswith("overlap"))
    v_gaps = tuple(v for v in rational if v.startswith("gap"))
    overlap, gaps = bool(v_overlap), bool(v_gaps)
    if overlap:
        geos_flag, geos_gaps = _gaps(plan.rooms, ctx.outline)
        gaps = gaps or geos_flag
        v_gaps = v_gaps + tuple(v for v in geos_gaps if v not in v_gaps)
    return overlap, v_overlap, gaps, v_gaps


@renamed_parameters({"fusions": "merges"})
def verify_exactly(
    plan: Plan,
    ctx: Context,
    *,
    reference: Plan | None = None,
    budget: float | None = None,
    merges: tuple[RectilinearRoom, ...] = (),
) -> GeometricProof:
    """Check that a plan is valid, borrowing nothing from the solver.

    Parameters
    ----------
    plan : Plan
        Plan to check.
    ctx : Contexte
        Outline, load-bearing structure and regulation.
    reference : Plan or None, optional
        Proposed plan, for ``max_displacement``. ``None`` gives ``0.0``.
    budget : float or None, optional
        Maximum displacement allowed from ``reference``, in metres. When given, a
        larger ``max_displacement`` (beyond ``SNAP_M``) makes the plan invalid. Without
        ``reference`` the displacement is 0 and the budget cannot be violated.
    merges : tuple of RectilinearRoom, optional
        Rooms decomposed into sub-rectangles (L, T, U, Z), as passed to
        :func:`archlux.api.legalize`. The minimum area of such a room applies to the
        union of its sub-rectangles found in ``plan`` (by id), which must form a single
        polygon; no sub-rectangle is checked on its own.

    Returns
    -------
    PreuveGeometrique
        The predicates and their violation messages.

    Guarantees
    ----------
    - Geometric, rectilinear outline: tiling proved in **exact rational arithmetic**
      (:func:`rational_tiling`). On a rectangle, the only tolerance is the identification
      of edges closer than ``SNAP_M`` (1e-7 m); on the others, the exact areas are held
      to ``OVERLAP_M2`` and ``GAP_M2``. Outlines with an oblique edge: GEOS areas, tolerances
      ``_AREA_TOLERANCE_M2`` and ``GAP_TOLERANCE_M2``. ``valid`` is the conjunction.
    - Performance: **none**.

    Notes
    -----
    Formulas: ``docs/formulas/exact-proof.md``.
    """
    malformed = _malformed_rooms(plan)
    if malformed:
        # Nothing is proved about a malformed plan: every predicate is reported as not
        # established, never as holding (final review of phase 1, M1).
        return GeometricProof(
            valid=False,
            overlap=True,
            gaps=True,
            areas_ok=False,
            structure_kept=False,
            max_displacement=max_displacement(plan, reference),
            violations=malformed,
        )
    rational = rational_tiling(plan, ctx)
    overlap, v_overlap, gaps, v_gaps = _overlap_and_gaps(plan, ctx, rational)
    areas_ok, v_areas = _areas(plan.rooms, ctx, merges)
    structure_ok, v_structure = _structure(plan, ctx, merges)
    moved = max_displacement(plan, reference)
    budget_ok = budget is None or moved <= budget + SNAP_M
    v_budget = () if budget_ok else (f"budget: max displacement {moved:.6f} m > {budget} m",)
    violations = v_overlap + v_gaps + v_areas + v_structure + v_budget
    valid = (not overlap) and (not gaps) and areas_ok and structure_ok and budget_ok
    return GeometricProof(
        valid=valid,
        overlap=overlap,
        gaps=gaps,
        areas_ok=areas_ok,
        structure_kept=structure_ok,
        max_displacement=moved,
        violations=violations,
    )
