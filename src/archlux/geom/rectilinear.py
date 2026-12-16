"""Rectilinear rooms (L, U, T, Z) — decomposition into rectangles + fusions.

The polytope stays linear: the fusion constraints are equalities in ``A_eq``.
**Mandatory** cut convention (`MILESTONE-6.md` §2): among the possible vertical cuts
from a reflex vertex, choose the one with the smallest abscissa (left first); on a
tie, the smallest ordinate.

**Horizontal fallback.** A rectilinear polygon does not always admit a separating
vertical chord: a U open on one side, a lying T, a Z. The convention above keeps
priority — so the decompositions already produced are unchanged — but when no
vertical cut separates, the horizontal cut with the smallest ordinate (bottom first)
is tried before declaring failure. On the MSD corpus, this fallback raises the
decomposition rate from 45 % to nearly all aligned rooms.

Outside a dedicated branch: pass ``merges=`` to :func:`archlux.api.legalize` to
impose the solidarity equalities.

Shape and area of a fused room (PLAN.md batch 1.7): :func:`overlap_constraints` keeps
the order of the sub-rectangle ends along each shared edge and a minimum shared length,
so an L cannot slide into a Z or split; :func:`minimum_area_shares` splits the room's
minimum area across its sub-rectangles for the solver, while the proof checks it on the
union (:func:`archlux.certify.proof.verify_exactly`).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy import sparse
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import split, unary_union

from archlux._deprecation import Alias, lazy_aliases, renamed_parameters
from archlux.errors import InvariantViolation, UnsupportedInput
from archlux.geom.polytope import Polytope
from archlux.geom.rectilinear_widest import widest_partition
from archlux.tolerances import AREA_PROOF_M2
from archlux.types import Regulation, Room

__all__ = [
    "MAX_RECTANGLES",
    "MERGE_RIGHT",
    "MERGE_TOP",
    "RectilinearRoom",
    "decompose",
    "extend_merges",
    "merge_constraints",
    "minimum_area_shares",
    "overlap_constraints",
    "recompose",
]

MERGE_RIGHT = "partage_bord_droit"
"""The right edge of rectangle ``i`` coincides with the left edge of ``j``."""

MERGE_TOP = "partage_bord_haut"
"""The top edge of rectangle ``i`` coincides with the bottom edge of ``j``."""

MAX_RECTANGLES = 4
"""Historical cap on sub-rectangles per rectilinear room.

Each sub-rectangle adds 4 variables to the polytope and its fusion equalities: the
cap is a budget safeguard (`ARCHITECTURE.md` §9), not a limit of the algorithm.
`decompose(..., max_rectangles=)` raises it case by case.
"""

WIDEST_MAX_REFLEX = 8
"""Above this many reflex vertices, ``strategy="widest"`` falls back to the convention.

The widest search is exhaustive; a room has a handful of reflex vertices, a staircase
traced from pixels can have hundreds."""

_EPS = 1e-9
_TOL_RECT = 1e-7


@dataclass(frozen=True, slots=True)
class RectilinearRoom:
    """Non-rectangular room, seen as rectangles glued together.

    Attributes
    ----------
    rectangles : tuple of Room
        1 to 4 rectangles. The vertical cut on the left first makes the order
        deterministic.
    merges : tuple of (int, int, str)
        Index pairs and kind of shared edge
        (``partage_bord_droit`` / ``partage_bord_haut``).
    """

    id: str
    rectangles: tuple[Room, ...]
    merges: tuple[tuple[int, int, str], ...]


def _open_coords(poly: Polygon) -> list[tuple[float, float]]:
    """Vertices of the exterior ring, without repeating the first point.

    Parameters
    ----------
    poly
        Polygon whose exterior ring is read.

    Returns
    -------
    list of tuple of float
        Vertices of the exterior ring, the first point not repeated.
    """
    coords = list(poly.exterior.coords)
    if len(coords) >= 2 and coords[0] == coords[-1]:
        coords = coords[:-1]
    return [(float(x), float(y)) for x, y in coords]


def _is_rectilinear(poly: Polygon) -> bool:
    """Say whether every edge is parallel to an axis.

    Parameters
    ----------
    poly
        Polygon to test.

    Returns
    -------
    bool
        ``True`` when every edge is parallel to an axis.
    """
    coords = _open_coords(poly)
    if len(coords) < 4:
        return False
    for (x0, y0), (x1, y1) in zip(coords, coords[1:] + coords[:1], strict=True):
        if abs(x0 - x1) > _EPS and abs(y0 - y1) > _EPS:
            return False
    return True


def _is_rectangle(poly: Polygon) -> bool:
    """Say whether the polygon is exactly its own bounding box.

    Parameters
    ----------
    poly
        Polygon to test.

    Returns
    -------
    bool
        ``True`` when the polygon is exactly its own bounding box.
    """
    if not _is_rectilinear(poly):
        return False
    minx, miny, maxx, maxy = poly.bounds
    candidate = box(minx, miny, maxx, maxy)
    return bool(abs(poly.area - candidate.area) <= _TOL_RECT and poly.equals(candidate))


def _to_room(poly: Polygon, *, id: str, room_type: str) -> Room:
    """Convert a Shapely rectangle into a :class:`~archlux.types.Room`.

    Parameters
    ----------
    poly
        Rectangle to convert.
    id
        Identifier of the room.
    room_type
        Type of the room.

    Returns
    -------
    Room
        The room with the rectangle's lower-left corner and its width and height.
    """
    minx, miny, maxx, maxy = poly.bounds
    return Room(
        id=id,
        type=room_type,
        x=float(minx),
        y=float(miny),
        w=float(maxx - minx),
        h=float(maxy - miny),
    )


def _signed_angle(
    prev: tuple[float, float], curr: tuple[float, float], nxt: tuple[float, float]
) -> float:
    """Cross product (curr-prev)×(nxt-curr): >0 = left turn (CCW).

    Parameters
    ----------
    prev
        Previous vertex.
    curr
        Current vertex.
    nxt
        Next vertex.

    Returns
    -------
    float
        Cross product ``(curr - prev) × (nxt - curr)``: positive for a left turn.
    """
    ax, ay = curr[0] - prev[0], curr[1] - prev[1]
    bx, by = nxt[0] - curr[0], nxt[1] - curr[1]
    return ax * by - ay * bx


def _reflex_vertices(poly: Polygon) -> list[tuple[float, float]]:
    """Vertices with interior angle > π for a CCW ring (right turn).

    Parameters
    ----------
    poly
        Counter-clockwise polygon.

    Returns
    -------
    list of tuple of float
        Vertices whose interior angle exceeds π, that is the right turns.
    """
    coords = _open_coords(poly)
    if poly.exterior.is_ccw is False:
        coords = list(reversed(coords))
    n = len(coords)
    reflex: list[tuple[float, float]] = []
    for i in range(n):
        prev = coords[(i - 1) % n]
        curr = coords[i]
        nxt = coords[(i + 1) % n]
        if _signed_angle(prev, curr, nxt) < -_EPS:
            reflex.append(curr)
    return reflex


def _line_rooms(inter: BaseGeometry) -> list[LineString]:
    """Flatten a shapely intersection into its ``LineString`` pieces.

    Extracted from :func:`_coupe_verticale`/:func:`_coupe_horizontale` (PLAN.md phase
    4, block 3): GEOS returns a ``LineString``, a ``MultiLineString``, or (mixed with
    points, at a tangency) a ``GeometryCollection``, depending on the case.

    Parameters
    ----------
    inter
        Intersection geometry, of any shapely type.

    Returns
    -------
    list of LineString
        The ``LineString`` pieces of the intersection.
    """
    if inter.geom_type == "LineString":
        return [inter]
    if inter.geom_type == "MultiLineString":
        return list(inter.geoms)
    if inter.geom_type == "GeometryCollection":
        return [g for g in inter.geoms if g.geom_type == "LineString"]
    return []


def _chord_through_pivot(
    candidates: list[LineString], pivot: Point, *, axis: int
) -> tuple[float, float] | None:
    """Extent, on ``axis`` (0 for x, 1 for y), of the pieces joined through ``pivot``.

    ``None`` if the union collapses to a point. Extracted from
    :func:`_coupe_verticale`/:func:`_coupe_horizontale` (PLAN.md phase 4, block 3).
    GEOS returns the intersection in pieces: the boundary edge running along the cut
    and the interior chord arrive separately, although collinear and joined at the
    reflex vertex. Keeping the first piece amounted to proposing an edge of the
    polygon as the cut — it separates nothing. So all the pieces touching the pivot
    are joined: sharing that point on one line, their union is a single segment.

    Parameters
    ----------
    candidates
        Line pieces to consider.
    pivot
        Vertex the chord must pass through.
    axis
        0 for x, 1 for y.

    Returns
    -------
    tuple of float or None
        Extent along ``axis`` of the pieces joined through ``pivot``, or ``None`` when they
        collapse to a point.
    """
    extent_values: list[float] = []
    for seg in candidates:
        if seg.length <= _EPS or pivot.distance(seg) > 1e-6:
            continue
        extent_values.extend(c[axis] for c in seg.coords)
    if not extent_values or max(extent_values) - min(extent_values) <= _EPS:
        return None
    return min(extent_values), max(extent_values)


def _vertical_cut(poly: Polygon, x_cut: float, y_vertex: float) -> LineString | None:
    """Interior vertical chord through ``(x_cut, y_vertex)``.

    Parameters
    ----------
    poly
        Polygon to cut.
    x_cut
        Abscissa of the cut.
    y_vertex
        Ordinate of the reflex vertex the cut passes through.

    Returns
    -------
    LineString or None
        The interior vertical chord, or ``None`` when there is none.
    """
    minx, miny, maxx, maxy = poly.bounds
    if not (minx + _EPS < x_cut < maxx - _EPS):
        return None
    row = LineString([(x_cut, miny - 1.0), (x_cut, maxy + 1.0)])
    inter = row.intersection(poly)
    if inter.is_empty:
        return None
    extent = _chord_through_pivot(_line_rooms(inter), Point(x_cut, y_vertex), axis=1)
    if extent is None:
        return None
    return LineString([(x_cut, extent[0]), (x_cut, extent[1])])


def _horizontal_cut(poly: Polygon, y_cut: float, x_vertex: float) -> LineString | None:
    """Interior horizontal chord through ``(x_vertex, y_cut)``.

    Exact mirror of :func:`_coupe_verticale`, axes swapped.

    Parameters
    ----------
    poly
        Polygon to cut.
    y_cut
        Ordinate of the cut.
    x_vertex
        Abscissa of the reflex vertex the cut passes through.

    Returns
    -------
    LineString or None
        The interior horizontal chord, or ``None`` when there is none.
    """
    minx, miny, maxx, maxy = poly.bounds
    if not (miny + _EPS < y_cut < maxy - _EPS):
        return None
    row = LineString([(minx - 1.0, y_cut), (maxx + 1.0, y_cut)])
    inter = row.intersection(poly)
    if inter.is_empty:
        return None
    extent = _chord_through_pivot(_line_rooms(inter), Point(x_vertex, y_cut), axis=0)
    if extent is None:
        return None
    return LineString([(extent[0], y_cut), (extent[1], y_cut)])


def _best_vertical_cut(poly: Polygon) -> LineString | None:
    """Vertical cut from a reflex vertex, smallest abscissa (left first).

    Parameters
    ----------
    poly
        Polygon to cut.

    Returns
    -------
    LineString or None
        The vertical cut from the reflex vertex with the smallest abscissa, or ``None``.
    """
    best: list[tuple[float, float, LineString]] = []
    for x, y in _reflex_vertices(poly):
        seg = _vertical_cut(poly, x, y)
        if seg is None:
            continue
        parts = [g for g in split(poly, seg).geoms if g.geom_type == "Polygon"]
        if len(parts) < 2:
            continue
        best.append((x, y, seg))
    if not best:
        return None
    best.sort(key=lambda t: (t[0], t[1]))
    return best[0][2]


def _best_horizontal_cut(poly: Polygon) -> LineString | None:
    """Horizontal cut from a reflex vertex, smallest ordinate (bottom first).

    Consulted only if no vertical cut separates: the vertical convention of
    `MILESTONE-6.md` §2 keeps priority, so earlier decompositions are bit-for-bit
    unchanged.

    Parameters
    ----------
    poly
        Polygon to cut.

    Returns
    -------
    LineString or None
        The horizontal cut from the reflex vertex with the smallest ordinate, or ``None``.
    """
    best: list[tuple[float, float, LineString]] = []
    for x, y in _reflex_vertices(poly):
        seg = _horizontal_cut(poly, y, x)
        if seg is None:
            continue
        parts = [g for g in split(poly, seg).geoms if g.geom_type == "Polygon"]
        if len(parts) < 2:
            continue
        best.append((y, x, seg))
    if not best:
        return None
    best.sort(key=lambda t: (t[0], t[1]))
    return best[0][2]


def _cut_up(poly: Polygon) -> list[Polygon]:
    """Recursive guillotine partition: vertical on the left, then horizontal at the bottom.

    Parameters
    ----------
    poly
        Polygon to partition.

    Returns
    -------
    list of Polygon
        Rectangles of the recursive guillotine partition.
    """
    poly = Polygon(poly.exterior)
    if not poly.is_valid or poly.area <= _EPS:
        raise InvariantViolation(("invalid or zero-area polygon",))
    if _is_rectangle(poly):
        return [poly]
    parts = _guillotine(poly)
    result: list[Polygon] = []
    for part in parts:
        result.extend(_cut_up(part))
    return result


def _guillotine(poly: Polygon) -> list[Polygon]:
    """One guillotine cut, vertical first, its pieces sorted left to right, bottom to top.

    Parameters
    ----------
    poly
        Valid, non-rectangular polygon.

    Returns
    -------
    list of Polygon
        At least two pieces.

    Raises
    ------
    InvariantViolation
        No cut is found, or the cut does not split the polygon.
    """
    cut = _best_vertical_cut(poly)
    if cut is None:
        cut = _best_horizontal_cut(poly)
    if cut is None:
        raise InvariantViolation(("no reproducible guillotine cut found",))
    parts = [g for g in split(poly, cut).geoms if g.geom_type == "Polygon" and g.area > _EPS]
    if len(parts) < 2:
        raise InvariantViolation(("the cut did not split the polygon",))
    parts.sort(key=lambda g: (round(g.bounds[0], 9), round(g.bounds[1], 9)))
    return parts


def _detect_merges(rects: tuple[Room, ...]) -> tuple[tuple[int, int, str], ...]:
    """One fusion per shared edge, canonical orientation (left→right / bottom→top).

    Parameters
    ----------
    rects
        Rectangles of one room.

    Returns
    -------
    tuple of (int, int, str)
        One fusion per shared edge, as the two rectangle indices and the orientation.
    """
    clean: list[tuple[int, int, str]] = []
    for i, a in enumerate(rects):
        for j in range(i + 1, len(rects)):
            clean.extend(_shared_edges(i, a, j, rects[j]))
    clean.sort()
    return tuple(clean)


def _overlap_length(low_a: float, high_a: float, low_b: float, high_b: float) -> float:
    """Length shared by the intervals ``[low_a, high_a]`` and ``[low_b, high_b]``.

    Parameters
    ----------
    low_a, high_a
        First interval.
    low_b, high_b
        Second interval.

    Returns
    -------
    float
        Overlap length; negative when the intervals are disjoint.
    """
    return min(high_a, high_b) - max(low_a, low_b)


def _shared_edges(i: int, a: Room, j: int, b: Room) -> list[tuple[int, int, str]]:
    """Fusions between rectangles ``a`` (index ``i``) and ``b`` (index ``j``).

    Parameters
    ----------
    i, a
        Index and first rectangle.
    j, b
        Index and second rectangle.

    Returns
    -------
    list of (int, int, str)
        At most one horizontal and one vertical fusion, oriented left→right and
        bottom→top.
    """
    found: list[tuple[int, int, str]] = []
    side = _overlap_length(a.y, a.y + a.h, b.y, b.y + b.h) > _TOL_RECT
    if abs((a.x + a.w) - b.x) <= _TOL_RECT:
        found.extend([(i, j, MERGE_RIGHT)] if side else [])
    elif abs((b.x + b.w) - a.x) <= _TOL_RECT:
        found.extend([(j, i, MERGE_RIGHT)] if side else [])
    top = _overlap_length(a.x, a.x + a.w, b.x, b.x + b.w) > _TOL_RECT
    if abs((a.y + a.h) - b.y) <= _TOL_RECT:
        found.extend([(i, j, MERGE_TOP)] if top else [])
    elif abs((b.y + b.h) - a.y) <= _TOL_RECT:
        found.extend([(j, i, MERGE_TOP)] if top else [])
    return found


@renamed_parameters({"polygone": "polygon", "type_piece": "room_type"})
def decompose(
    polygon: Polygon,
    *,
    id: str = "piece",
    room_type: str = "piece",
    max_rectangles: int = MAX_RECTANGLES,
    strategy: str = "convention",
) -> RectilinearRoom:
    """Cut a rectilinear polygon into rectangles glued together.

    Recursive guillotine cut: vertical with the smallest abscissa first
    (`MILESTONE-6.md` §2), horizontal with the smallest ordinate as a fallback when no
    vertical cut separates (lying U, lying T, Z).

    Parameters
    ----------
    polygon : shapely.geometry.Polygon
        Simple outline, edges only horizontal or vertical.
    id, room_type : str, optional
        Domain identity carried over to each sub-rectangle (suffix ``__k``).
    max_rectangles : int, optional
        Cap on sub-rectangles. Default :data:`MAX_RECTANGLES` (4), the historical value
        kept so as not to change the behaviour of existing callers. Each sub-rectangle
        adds 4 variables to the polytope and its fusion equalities: raising this cap
        makes the LP heavier, hence the budget of `ARCHITECTURE.md` §9. A real corpus
        commonly needs 6 to 8.
    strategy : {"convention", "widest"}, optional
        ``"convention"`` (default) applies the fixed cut order above.
        ``"widest"`` keeps the guillotine partition whose narrowest rectangle is the
        widest (:func:`archlux.geom.rectilinear_widest.widest_partition`): use it when
        ``Regulation.min_width`` would otherwise bind a sliver of the decomposition.

    Returns
    -------
    RectilinearRoom
        Rectangles ordered (min x, then min y) and fusions of shared edges.

    Raises
    ------
    InvariantViolation
        Polygon that is non-rectilinear, invalid, not cuttable under the convention,
        or exceeding ``max_rectangles``.
    """
    if not isinstance(polygon, Polygon) or polygon.is_empty:
        raise InvariantViolation(("non-empty polygon expected",))
    if not polygon.is_valid:
        raise InvariantViolation(("invalid polygon",))
    if max_rectangles < 1:
        raise InvariantViolation((f"max_rectangles must be ≥ 1: {max_rectangles}",))
    if not _is_rectilinear(polygon):
        raise InvariantViolation(("non-rectilinear polygon: diagonal edge",))
    if strategy == "widest" and len(_reflex_vertices(polygon)) <= WIDEST_MAX_REFLEX:
        parts = widest_partition(polygon, max_rectangles=max_rectangles)
    elif strategy == "widest":
        parts = _cut_up(polygon)  # the exhaustive search would explode: convention instead
    elif strategy == "convention":
        parts = _cut_up(polygon)
    else:
        raise InvariantViolation((f"unknown decomposition strategy: {strategy!r}",))
    if len(parts) > max_rectangles:
        raise InvariantViolation((f"too many rectangles ({len(parts)}): max {max_rectangles}",))
    parts.sort(key=lambda g: (round(g.bounds[0], 9), round(g.bounds[1], 9)))
    rectangles = tuple(
        _to_room(p, id=f"{id}__{k}", room_type=room_type) for k, p in enumerate(parts)
    )
    return RectilinearRoom(id=id, rectangles=rectangles, merges=_detect_merges(rectangles))


@renamed_parameters({"piece": "room"})
def recompose(room: RectilinearRoom) -> Polygon:
    """Rebuild the original polygon from its rectangles.

    Parameters
    ----------
    room
        Room made of rectangles.

    Returns
    -------
    shapely.geometry.Polygon
        Union of the rectangles. For a partition without holes, equal to the input
        polygon of :func:`decompose`.
    """
    if not room.rectangles:
        raise InvariantViolation(("RectilinearRoom without rectangle",))
    boxes = [box(r.x, r.y, r.x + r.w, r.y + r.h) for r in room.rectangles]
    union = unary_union(boxes)
    if union.geom_type != "Polygon":
        raise InvariantViolation((f"disconnected recomposition: {union.geom_type}",))
    return union


@renamed_parameters({"piece": "room"})
def merge_constraints(
    room: RectilinearRoom, index: dict[str, int]
) -> tuple[tuple[str, dict[str, float], float], ...]:
    """Translate the fusions into affine equalities ``Σ a_k v_k = b``.

    ``partage_bord_droit``: ``x_i + w_i − x_j = 0``.
    ``partage_bord_haut``: ``y_i + h_i − y_j = 0``.

    Parameters
    ----------
    room
        Fused room.
    index
        Column index of each variable.

    Returns
    -------
    tuple of (str, dict of str to float, float)
        The affine equalities ``Σ a_k v_k = b`` that glue the sub-rectangles.
    """
    equality_rows: list[tuple[str, dict[str, float], float]] = []
    for i, j, nature in room.merges:
        a, b = room.rectangles[i], room.rectangles[j]
        if nature == MERGE_RIGHT:
            for var_name in (f"{a.id}.x", f"{a.id}.w", f"{b.id}.x"):
                if var_name not in index:
                    raise InvariantViolation((f"variable missing from the index: {var_name}",))
            equality_rows.append(
                (
                    f"fusion verticale {a.id}|{b.id}",
                    {f"{a.id}.x": 1.0, f"{a.id}.w": 1.0, f"{b.id}.x": -1.0},
                    0.0,
                )
            )
        elif nature == MERGE_TOP:
            for var_name in (f"{a.id}.y", f"{a.id}.h", f"{b.id}.y"):
                if var_name not in index:
                    raise InvariantViolation((f"variable missing from the index: {var_name}",))
            equality_rows.append(
                (
                    f"fusion horizontale {a.id}|{b.id}",
                    {f"{a.id}.y": 1.0, f"{a.id}.h": 1.0, f"{b.id}.y": -1.0},
                    0.0,
                )
            )
        else:
            raise InvariantViolation((f"unknown fusion kind: {nature!r}",))
    return tuple(equality_rows)


@renamed_parameters({"fusions": "merges", "referentiel": "regulation"})
def minimum_area_shares(
    rooms: tuple[Room, ...],
    merges: tuple[RectilinearRoom, ...],
    regulation: Regulation,
) -> dict[str, float]:
    """Split the minimum area of each fused room across its sub-rectangles.

    ``w h >= a`` is handled per rectangle by the solver (:mod:`archlux.lmo.cuts`),
    but the minimum of a fused room applies to the union of its sub-rectangles, whose
    area ``Σ w_k h_k`` is not a convex constraint. Each sub-rectangle ``k`` gets the
    share ``a · (w_k h_k) / Σ_j w_j h_j`` of the room minimum ``a``, in proportion to
    its area in ``rooms``.

    Parameters
    ----------
    rooms : tuple of Room
        Rooms of the plan whose proportions set the shares (the proposed plan, or the
        start point of an optimization).
    merges : tuple of RectilinearRoom
        Fused rooms; their sub-rectangles are found in ``rooms`` by id.
    regulation : Referentiel
        Minimum area by room type; a fused room takes the largest minimum of the types
        of its sub-rectangles.

    Returns
    -------
    dict of str to float
        Minimum area of every sub-rectangle found in ``rooms``; other rooms are absent.

    Guarantees
    ----------
    - Geometric: **exact** (sound). The shares add up to the room minimum, so
      sub-rectangles that meet their shares and do not overlap cover at least the
      minimum. It is an inner approximation: a plan moving area from one arm of the L
      to the other beyond the proposed proportions may be refused although valid.
    """
    by_id = {room.id: room for room in rooms}
    shares: dict[str, float] = {}
    for fused in merges:
        members = [by_id[r.id] for r in fused.rectangles if r.id in by_id]
        if members:
            shares.update(_fused_shares(fused.id, members, regulation))
    return shares


def _fused_shares(fused_id: str, members: list[Room], regulation: Regulation) -> dict[str, float]:
    """Shares of one fused room's minimum, in proportion to each member's area.

    Parameters
    ----------
    fused_id
        Identifier of the fused room, for the error message.
    members
        Its sub-rectangles found in the plan (at least one).
    regulation
        Minimum area by room type; the largest minimum of the members applies.

    Returns
    -------
    dict of str to float
        Minimum area of every member.

    Raises
    ------
    UnsupportedInput
        The members have no area.
    """
    minimum = max(regulation.min_area(member.type) for member in members)
    total = sum(member.w * member.h for member in members)
    if total <= 0.0:
        raise UnsupportedInput(f"fused room {fused_id} has no area in the proposed plan")
    # The solver accepts each rectangle up to AREA_PROOF_M2 below its share; the
    # proof accepts the union up to AREA_PROOF_M2 once. Adding that tolerance to
    # every share keeps k sub-rectangles from missing the minimum by k * tol.
    slack = AREA_PROOF_M2 if minimum > 0.0 else 0.0
    return {member.id: minimum * (member.w * member.h) / total + slack for member in members}


_Row = tuple[str, dict[str, float], float]
"""A labelled affine row ``(label, {variable: coefficient}, right-hand side)``."""


def _interval(room: Room, axis: str) -> tuple[float, float, dict[str, float], dict[str, float]]:
    """Proposed interval of ``room`` on ``axis`` and the affine forms of its two ends.

    Parameters
    ----------
    room
        Room whose interval is read.
    axis
        0 for x, 1 for y.

    Returns
    -------
    tuple of float, float, dict, dict
        The proposed interval of the room on the axis, and the affine forms of its two ends.
    """
    position, size = ("y", "h") if axis == "y" else ("x", "w")
    low = float(getattr(room, position))
    high = low + float(getattr(room, size))
    low_form = {f"{room.id}.{position}": 1.0}
    return low, high, low_form, {**low_form, f"{room.id}.{size}": 1.0}


def _difference(left: dict[str, float], right: dict[str, float]) -> dict[str, float]:
    """Affine form ``left - right``.

    Parameters
    ----------
    left
        Affine form of the first term.
    right
        Affine form of the second term.

    Returns
    -------
    dict of str to float
        Affine form ``left - right``.
    """
    terms = dict(left)
    for name, coefficient in right.items():
        terms[name] = terms.get(name, 0.0) - coefficient
    return terms


@renamed_parameters({"piece": "room"})
def overlap_constraints(
    room: RectilinearRoom, index: dict[str, int], *, min_contact: float = 0.0
) -> tuple[tuple[_Row, ...], tuple[_Row, ...]]:
    """Keep the shape of a fused room on the axis orthogonal to each shared edge.

    A fusion glues one edge line (:func:`merge_constraints`) but lets the two
    sub-rectangles slide along it: an L could turn into a T, a Z, or two detached
    pieces. For each fusion, with ``[a0, a1]`` and ``[b0, b1]`` the
    intervals of the two sub-rectangles along the shared edge:

    - ends that coincide in the decomposition (within ``SNAP_M``) stay equal;
    - other ends keep their order, non-strictly (``a0 < b0`` gives ``a0 <= b0``);
    - the shared edge keeps a length of at least ``min_contact``:
      ``min(a1, b1) - max(a0, b0) >= min_contact``, linear since the order is fixed.

    The generator decides the order, the solver the dimensions: an L stays an L (or
    degenerates into a rectangle when its step closes), a T stays a T or an L.

    Parameters
    ----------
    room : RectilinearRoom
        Fused room; its rectangles give the order to keep.
    index : dict of str to int
        Variables of the polytope.
    min_contact : float, optional
        Minimum length of every shared edge, in metres.

    Returns
    -------
    tuple
        ``(equalities, inequalities)``: rows ``Σ a_k v_k = b`` and ``Σ a_k v_k <= b``.

    Raises
    ------
    InvariantViolation
        A variable is missing from ``index``, or the fusion kind is unknown.
    """
    equalities: list[_Row] = []
    inequalities: list[_Row] = []
    for i, j, kind in room.merges:
        if kind not in (MERGE_RIGHT, MERGE_TOP):
            raise InvariantViolation((f"unknown fusion kind: {kind!r}",))
        eq, ineq = _fusion_rows(
            room.rectangles[i], room.rectangles[j], kind, min_contact=min_contact
        )
        equalities.extend(eq)
        inequalities.extend(ineq)
    for _, terms, _ in (*equalities, *inequalities):
        missing = [name for name in terms if name not in index]
        if missing:
            raise InvariantViolation((f"variable missing from the index: {missing[0]}",))
    return tuple(equalities), tuple(inequalities)


def _fusion_rows(
    a: Room, b: Room, kind: str, *, min_contact: float
) -> tuple[list[_Row], list[_Row]]:
    """Rows keeping the shape of one fusion of :func:`overlap_constraints`.

    Parameters
    ----------
    a, b
        The two glued sub-rectangles, in the fusion's orientation.
    kind
        ``MERGE_RIGHT`` or ``MERGE_TOP``.
    min_contact
        Minimum length of the shared edge, in metres.

    Returns
    -------
    tuple of list
        ``(equalities, inequalities)`` for this fusion.
    """
    axis = "y" if kind == MERGE_RIGHT else "x"
    a0, a1, a_low, a_high = _interval(a, axis)
    b0, b1, b_low, b_high = _interval(b, axis)
    pair = f"{a.id}|{b.id}"
    equalities: list[_Row] = []
    inequalities: list[_Row] = []
    for end, (va, vb, fa, fb) in (
        ("low", (a0, b0, a_low, b_low)),
        ("high", (a1, b1, a_high, b_high)),
    ):
        if abs(va - vb) <= _TOL_RECT:
            equalities.append((f"fusion {pair}: aligned {end} ends", _difference(fa, fb), 0.0))
        else:
            first, second = (fa, fb) if va < vb else (fb, fa)
            label = f"fusion {pair}: {end} end order"
            inequalities.append((label, _difference(first, second), 0.0))
    max_low = a_low if a0 >= b0 else b_low
    min_high = a_high if a1 <= b1 else b_high
    inequalities.append(
        (f"fusion {pair}: minimum contact", _difference(max_low, min_high), -min_contact)
    )
    return equalities, inequalities


def _rows(rows: tuple[_Row, ...], index: dict[str, int]) -> tuple[sparse.csr_matrix, np.ndarray]:
    """Sparse matrix and right-hand side of labelled rows.

    Parameters
    ----------
    rows
        Labelled rows, each a mapping of variable to coefficient plus the right-hand side.
    index
        Column index of each variable.

    Returns
    -------
    tuple of csr_matrix and ndarray
        Sparse matrix and right-hand side of the rows.
    """
    lines: list[int] = []
    columns: list[int] = []
    values: list[float] = []
    for rank, (_, terms, _) in enumerate(rows):
        for name, coefficient in terms.items():
            if coefficient != 0.0:
                lines.append(rank)
                columns.append(index[name])
                values.append(coefficient)
    matrix = sparse.coo_matrix((values, (lines, columns)), shape=(len(rows), len(index))).tocsr()
    return matrix, np.asarray([rhs for _, _, rhs in rows], dtype=float)


def _stack(
    matrix: sparse.csr_matrix, rhs: np.ndarray, rows: tuple[_Row, ...], index: dict[str, int]
) -> tuple[sparse.csr_matrix, np.ndarray]:
    """Append labelled rows to a system; unchanged when there are none.

    Parameters
    ----------
    matrix, rhs
        Existing system.
    rows
        Rows to append.
    index
        Column index of each variable.

    Returns
    -------
    tuple of csr_matrix and ndarray
        The system with the rows appended.
    """
    if not rows:
        return matrix, rhs
    extra, extra_rhs = _rows(rows, index)
    if not matrix.shape[0]:
        return extra, extra_rhs
    return sparse.vstack([matrix, extra], format="csr"), np.concatenate([rhs, extra_rhs])


@renamed_parameters({"piece": "room"})
def extend_merges(poly: Polytope, room: RectilinearRoom, *, min_contact: float = 0.0) -> Polytope:
    """Add the fusion equalities and the overlap constraints of a fused room.

    Parameters
    ----------
    poly : Polytope
        System already assembled for the sub-rectangles.
    room : RectilinearRoom
        Fusions to impose. The ids of the sub-rectangles must be in ``poly.index``.
    min_contact : float, optional
        Minimum length of every shared edge, in metres
        (:func:`overlap_constraints`). :func:`archlux.api.legalize` passes
        ``regulation.min_width``.

    Returns
    -------
    Polytope
        New instance: fusion equalities and aligned ends in ``A_eq`` (labelled in
        ``origins_eq``), end order and minimum contact in ``A`` (labelled in
        ``origins``).
    """
    merges = tuple(
        (f"fusion {label}", terms, rhs) for label, terms, rhs in merge_constraints(room, poly.index)
    )
    aligned, ordered = overlap_constraints(room, poly.index, min_contact=min_contact)
    equalities = merges + aligned
    if not equalities and not ordered:
        return poly
    a_eq, b_eq = _stack(poly.A_eq, poly.b_eq, equalities, poly.index)
    a, b = _stack(poly.A, poly.b, ordered, poly.index)
    return replace(
        poly,
        A=a,
        b=b,
        A_eq=a_eq,
        b_eq=b_eq,
        origins=(*poly.origins, *(label for label, _, _ in ordered)),
        origins_eq=poly.eq_labels() + tuple(label for label, _, _ in equalities),
    )


__getattr__ = lazy_aliases(
    __name__,
    {
        "PieceRectilineaire": Alias(RectilinearRoom, "archlux.geom.rectilinear.RectilinearRoom"),
        "decomposer": Alias(decompose, "archlux.geom.rectilinear.decompose"),
        "recomposer": Alias(recompose, "archlux.geom.rectilinear.recompose"),
        "contraintes_fusion": Alias(
            merge_constraints, "archlux.geom.rectilinear.merge_constraints"
        ),
        "etendre_fusions": Alias(extend_merges, "archlux.geom.rectilinear.extend_merges"),
        "FUSION_DROIT": Alias(MERGE_RIGHT, "archlux.geom.rectilinear.MERGE_RIGHT"),
        "FUSION_HAUT": Alias(MERGE_TOP, "archlux.geom.rectilinear.MERGE_TOP"),
    },
)
