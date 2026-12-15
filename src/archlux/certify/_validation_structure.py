"""Checks of the validator on walls, openings and the displacement budget.

Split from :mod:`archlux.certify.validation` (tech-debt D1); import from there.
"""

from __future__ import annotations

from collections.abc import Iterator
from fractions import Fraction
from math import isfinite

from shapely.geometry import LineString

from archlux.certify._validation_model import (  # noqa: F401  (split, re-exported)
    _FIELDS,
    _REPORT_VERSION,
    _T,
    NOT_COVERED,
    ConstraintKind,
    ConstraintResult,
    ConstraintSpec,
    ConstraintStatus,
    ExtraConstraint,
    Method,
    ValidationReport,
    _box,
    _finite_rooms,
    _hard,
    _Linear,
    _listing,
    _literal,
    _merged_ids,
    _q,
    _result,
    _unknown,
    linear_constraint,
    plan_fingerprint,
)
from archlux.certify.proof import (
    _interiors,
    _same_wall,
)
from archlux.geom.rectilinear import RectilinearRoom
from archlux.tolerances import SNAP_M, WALL_M
from archlux.types import Context, Opening, Plan, Room, Wall


def _check_walls(plan: Plan, ctx: Context) -> ConstraintResult:
    spec = _hard(
        "walls.non_degenerate",
        "every wall has a length above the snapping tolerance",
        "exact_rational",
        SNAP_M,
        "m",
    )
    walls = (*plan.walls, *ctx.structure.load_bearing_walls)
    if not walls:
        return _result(spec, True, None, "no wall")
    lengths = {w.id: _wall_length(w) for w in walls}
    bad = [wid for wid, length in lengths.items() if length <= SNAP_M]
    return _result(
        spec,
        not bad,
        min(lengths.values()),
        f"degenerate walls: {_listing(bad)}" if bad else "every wall has a length",
    )


def _wall_length(wall: Wall) -> float:
    """Length of a wall, exact for an axis-aligned one.

    Parameters
    ----------
    wall : Wall
        Wall to measure.

    Returns
    -------
    float
        ``|dx| + |dy|`` when the wall is axis-aligned (no square root), else
        ``wall.length``.
    """
    (ax, ay), (bx, by) = wall.a, wall.b
    return float(abs(bx - ax) + abs(by - ay)) if ax == bx or ay == by else wall.length


def _check_not_moved(plan: Plan, ctx: Context) -> ConstraintResult:
    spec = _hard(
        "structure.not_moved",
        "a load-bearing wall the plan declares matches the structure",
        "exact_rational",
        WALL_M,
        "m",
    )
    declared = {w.id: w for w in plan.walls}
    moved = [
        w.id
        for w in ctx.structure.load_bearing_walls
        if w.id in declared and not _same_wall(w, declared[w.id])
    ]
    return _result(
        spec,
        not moved,
        float(len(moved)),
        f"moved: {_listing(moved)}" if moved else "no load-bearing wall moved",
    )


def _axis_crossing(wall: Wall, room: Room) -> Fraction:
    """Exact length of an axis-aligned wall inside the room shrunk by ``WALL_M``.

    Parameters
    ----------
    wall : Wall
        Axis-aligned load-bearing wall.
    room : Room
        Plain rectangular room.

    Returns
    -------
    Fraction
        Length of the wall strictly inside the shrunk room, in metres.
    """
    tol = _q(WALL_M)
    x0, y0, x1, y1 = _box(room)
    x0, y0, x1, y1 = x0 + tol, y0 + tol, x1 - tol, y1 - tol
    (ax, ay), (bx, by) = (tuple(map(_q, wall.a)), tuple(map(_q, wall.b)))
    if ax == bx:
        inside = x0 < ax < x1
        lo, hi = min(ay, by), max(ay, by)
        return max(Fraction(0), min(hi, y1) - max(lo, y0)) if inside else Fraction(0)
    inside = y0 < ay < y1
    lo, hi = min(ax, bx), max(ax, bx)
    return max(Fraction(0), min(hi, x1) - max(lo, x0)) if inside else Fraction(0)


def _crossings(
    plan: Plan, walls: tuple[Wall, ...], merges: tuple[RectilinearRoom, ...]
) -> Iterator[tuple[str, str, float]]:
    """``(room id, wall id, length inside)`` for every room-wall pair.

    Exact for an axis-aligned wall against a plain rectangle; GEOS for an oblique wall,
    and for a fused room, whose interior includes the seams between its parts.

    Parameters
    ----------
    plan : Plan
        Plan to check.
    walls : tuple of Wall
        Load-bearing walls.
    merges : tuple of RectilinearRoom
        Fused rooms.

    Yields
    ------
    tuple of (str, str, float)
        Room id, wall id and length of the wall inside the room, in metres.
    """
    fused_ids = {f.id for f in merges}
    fused_parts = _merged_ids(merges)
    interiors = dict(_interiors(plan, merges, WALL_M)) if merges or not _all_axis(walls) else {}
    for wall in walls:
        line = LineString([wall.a, wall.b])
        for room in plan.rooms:
            if room.id in fused_parts:
                continue
            if _is_axis(wall):
                yield room.id, wall.id, float(_axis_crossing(wall, room))
            elif room.id in interiors:
                yield room.id, wall.id, float(line.intersection(interiors[room.id]).length)
        for room_id in fused_ids & interiors.keys():
            yield room_id, wall.id, float(line.intersection(interiors[room_id]).length)


def _is_axis(wall: Wall) -> bool:
    return wall.a[0] == wall.b[0] or wall.a[1] == wall.b[1]


def _all_axis(walls: tuple[Wall, ...]) -> bool:
    return all(_is_axis(w) for w in walls)


def _check_not_crossed(
    plan: Plan, ctx: Context, merges: tuple[RectilinearRoom, ...]
) -> ConstraintResult:
    walls = ctx.structure.load_bearing_walls
    exact = not merges and _all_axis(walls)
    method: Method = "exact_rational" if exact else "geos_tolerance"
    spec = _hard(
        "structure.not_crossed",
        "no room interior contains a stretch of load-bearing wall",
        method,
        WALL_M,
        "m",
    )
    if not walls:
        return _result(spec, True, None, "no load-bearing wall")
    worst, offenders = 0.0, []
    for room_id, wall_id, length in _crossings(plan, walls, merges):
        worst = max(worst, length)
        if length > WALL_M:
            offenders.append(f"{room_id} x {wall_id} ({length:.3g} m)")
    return _result(
        spec,
        not offenders,
        worst,
        f"crossings: {_listing(offenders)}" if offenders else "no room crosses the structure",
    )


def _wall_index(plan: Plan, ctx: Context) -> dict[str, Wall]:
    """Every wall an opening may refer to, by id.

    Parameters
    ----------
    plan : Plan
        Plan whose walls are indexed.
    ctx : Context
        Context whose load-bearing walls are indexed first.

    Returns
    -------
    dict of str to Wall
        Load-bearing walls of the structure, then the plan's walls (which win on a
        shared id).
    """
    return {w.id: w for w in (*ctx.structure.load_bearing_walls, *plan.walls)}


def _check_on_known_wall(plan: Plan, ctx: Context) -> ConstraintResult:
    spec = _hard(
        "openings.on_known_wall",
        "every opening refers to an existing, non-degenerate wall",
        "exact_rational",
        SNAP_M,
        "m",
    )
    walls = _wall_index(plan, ctx)
    bad = [
        o.id
        for o in plan.openings
        if o.wall_id not in walls or _wall_length(walls[o.wall_id]) <= SNAP_M
    ]
    return _result(
        spec,
        not bad,
        float(len(bad)),
        f"orphan openings: {_listing(bad)}" if bad else "every opening has its wall",
    )


def _extent(opening: Opening, wall: Wall) -> tuple[Fraction, Fraction]:
    """Ends of the opening along the wall, in metres from ``wall.a``, exactly.

    Parameters
    ----------
    opening : Opening
        Opening, relative to its wall.
    wall : Wall
        Its wall.

    Returns
    -------
    tuple of Fraction
        ``(start, end)`` along the wall, in metres.
    """
    length = _q(_wall_length(wall))
    middle, half = _q(opening.s) * length, _q(opening.relative_width) * length / 2
    return middle - half, middle + half


def _check_within_wall(plan: Plan, ctx: Context) -> ConstraintResult:
    spec = _hard(
        "openings.within_wall",
        "every opening lies entirely on its wall",
        "exact_rational",
        SNAP_M,
        "m",
    )
    walls = _wall_index(plan, ctx)
    worst, bad = Fraction(0), []
    for o in plan.openings:
        wall = walls.get(o.wall_id)
        if wall is None:
            continue  # reported by openings.on_known_wall
        start, end = _extent(o, wall)
        excess = max(Fraction(0), -start, end - _q(_wall_length(wall)))
        worst = max(worst, excess)
        if excess > _q(SNAP_M):
            bad.append(f"{o.id} ({float(excess):.3g} m beyond)")
    return _result(
        spec,
        not bad,
        float(worst),
        f"overhanging openings: {_listing(bad)}" if bad else "every opening on its wall",
    )


def _check_openings_disjoint(plan: Plan, ctx: Context) -> ConstraintResult:
    spec = _hard(
        "openings.disjoint",
        "two openings on the same wall do not overlap",
        "exact_rational",
        SNAP_M,
        "m",
    )
    walls = _wall_index(plan, ctx)
    spans: dict[str, list[tuple[str, Fraction, Fraction]]] = {}
    for o in plan.openings:
        if o.wall_id in walls:
            spans.setdefault(o.wall_id, []).append((o.id, *_extent(o, walls[o.wall_id])))
    worst, bad = Fraction(0), []
    for items in spans.values():
        for i, (a, a0, a1) in enumerate(items):
            for b, b0, b1 in items[i + 1 :]:
                shared = min(a1, b1) - max(a0, b0)
                worst = max(worst, shared)
                if shared > _q(SNAP_M):
                    bad.append(f"{a}|{b} ({float(shared):.3g} m)")
    return _result(
        spec,
        not bad,
        float(worst),
        f"overlapping openings: {_listing(bad)}" if bad else "no two openings overlap",
    )


def _check_sill(plan: Plan) -> ConstraintResult:
    spec = _hard(
        "openings.sill_below_head",
        "0 <= sill height < head height for every opening",
        "exact_rational",
        0.0,
        "m",
    )
    bad = [
        o.id
        for o in plan.openings
        if not (isfinite(o.sill_height) and isfinite(o.head_height))
        or o.sill_height < 0.0
        or o.sill_height >= o.head_height
    ]
    return _result(
        spec,
        not bad,
        float(len(bad)),
        f"inconsistent heights: {_listing(bad)}" if bad else "heights consistent",
    )


def _check_budget(plan: Plan, reference: Plan | None, budget: float) -> ConstraintResult:
    spec = _hard(
        "displacement.budget",
        "no room coordinate moved more than the budget",
        "exact_rational",
        SNAP_M,
        "m",
        budget=budget,
    )
    if reference is None:
        return _unknown(spec, "a budget was given without the reference plan to measure it")
    by_id = {r.id: r for r in reference.rooms}
    worst = Fraction(0)
    for room in plan.rooms:
        origin = by_id.get(room.id)
        if origin is None:
            continue
        for name in _FIELDS:
            worst = max(worst, abs(_q(getattr(room, name)) - _q(getattr(origin, name))))
    ok = worst <= _q(budget) + _q(SNAP_M)
    return _result(spec, ok, float(worst), f"max displacement {float(worst):.6g} m vs {budget:g} m")
