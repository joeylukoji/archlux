"""Widest guillotine partition of a rectilinear polygon.

Why a second partition
----------------------
:func:`archlux.geom.rectilinear.decompose` follows a fixed cut convention (vertical
cut at the smallest abscissa first, `MILESTONE-6.md` §2), so that decompositions are
reproducible. The convention ignores the width of the rectangles it produces. On a
hallway shaped like a T or a Z, it can cut a sliver a few centimetres wide.
``Regulation.min_width`` then bounds that sliver from below like a room, and the
solver moves partitions of an already valid plan to widen a rectangle of the
decomposition that no one sees. Measured on a hand-drawn house: 0.39 m of
displacement on a plan with no defect.

This module searches every guillotine partition whose cuts start at a reflex vertex,
vertical or horizontal, and keeps the one whose narrowest feature (rectangle side or
shared seam) is the widest.
Ties go to fewer rectangles, then to the first partition found in a fixed order, so
the result is deterministic.

The search is exhaustive and memoized on the rounded polygon. A room has a handful
of reflex vertices, so it stays cheap. ``max_rectangles`` prunes it.
"""

from __future__ import annotations

from collections.abc import Callable

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import split

from archlux.errors import InvariantViolation

__all__ = ["WIDEST_MAX_REFLEX", "partition", "widest_partition"]

WIDEST_MAX_REFLEX = 8
"""Above this many reflex vertices, ``strategy="widest"`` falls back to the convention.

The widest search is exhaustive; a room has a handful of reflex vertices, a staircase
traced from pixels can have hundreds."""

_EPS = 1e-9

_Found = tuple[float, int, list[Polygon]]
_Search = Callable[[Polygon, int], "_Found | None"]


def _ring(poly: Polygon) -> list[tuple[float, float]]:
    """Counter-clockwise vertices of the exterior ring, without the closing point.

    Parameters
    ----------
    poly : Polygon
        Simple polygon.

    Returns
    -------
    list of tuple of float
        Vertices in counter-clockwise order.
    """
    coords = [(float(x), float(y)) for x, y in poly.exterior.coords[:-1]]
    return coords if poly.exterior.is_ccw else list(reversed(coords))


def _reflex(poly: Polygon) -> list[tuple[float, float]]:
    """Reflex vertices (interior angle above pi) of a polygon.

    Parameters
    ----------
    poly : Polygon
        Simple polygon.

    Returns
    -------
    list of tuple of float
        The vertices where a counter-clockwise walk turns right.
    """
    coords = _ring(poly)
    n = len(coords)
    out = []
    for i in range(n):
        (ax, ay), (bx, by), (cx, cy) = coords[i - 1], coords[i], coords[(i + 1) % n]
        if (bx - ax) * (cy - by) - (by - ay) * (cx - bx) < -_EPS:
            out.append(coords[i])
    return out


def _chord(poly: Polygon, pivot: tuple[float, float], vertical: bool) -> LineString | None:
    """Interior chord of ``poly`` through ``pivot``, along one axis.

    Parameters
    ----------
    poly : Polygon
        Polygon to cut.
    pivot : tuple of float
        Reflex vertex the chord passes through.
    vertical : bool
        ``True`` for a vertical chord, ``False`` for a horizontal one.

    Returns
    -------
    LineString or None
        The chord, or ``None`` when the line through ``pivot`` does not enter ``poly``.
    """
    minx, miny, maxx, maxy = poly.bounds
    px, py = pivot
    line = (
        LineString([(px, miny - 1.0), (px, maxy + 1.0)])
        if vertical
        else LineString([(minx - 1.0, py), (maxx + 1.0, py)])
    )
    values = _chord_values(line.intersection(poly), pivot, 1 if vertical else 0)
    if not values or max(values) - min(values) <= _EPS:
        return None
    low, high = min(values), max(values)
    return LineString([(px, low), (px, high)]) if vertical else LineString([(low, py), (high, py)])


def _chord_values(inter: object, pivot: tuple[float, float], axis: int) -> list[float]:
    """Coordinates along ``axis`` of the intersection pieces touching ``pivot``.

    Parameters
    ----------
    inter : shapely geometry
        Intersection of the cutting line with the polygon.
    pivot : tuple of float
        The reflex vertex.
    axis : int
        0 for x, 1 for y.

    Returns
    -------
    list of float
        The coordinates; empty if no segment passes through ``pivot``.
    """
    segments = getattr(inter, "geoms", [inter])
    return [
        c[axis]
        for g in segments
        if g.geom_type == "LineString" and g.length > _EPS and g.distance(Point(pivot)) < 1e-6
        for c in g.coords
    ]


def _is_rectangle(poly: Polygon) -> bool:
    """Whether ``poly`` fills its bounding box.

    Parameters
    ----------
    poly : Polygon
        Polygon to test.

    Returns
    -------
    bool
        ``True`` when the polygon is its own bounding box, up to rounding.
    """
    return bool(abs(poly.envelope.area - poly.area) <= 1e-7 * max(1.0, poly.area))


def _min_side(parts: list[Polygon]) -> float:
    """Narrowest feature of a partition: a rectangle side or a shared edge.

    Both bind the solver: ``Regulation.min_width`` bounds every side, and the seams of
    a fused room must share at least that length (:func:`overlap_constraints
    <archlux.geom.rectilinear.overlap_constraints>`).

    Parameters
    ----------
    parts : list of Polygon
        Rectangles.

    Returns
    -------
    float
        The shortest side or seam, in the polygon's units.
    """
    sides = []
    for p in parts:
        x0, y0, x1, y1 = p.bounds
        sides.append(min(x1 - x0, y1 - y0))
    for i, a in enumerate(parts):
        for b in parts[i + 1 :]:
            seam = a.boundary.intersection(b.boundary).length
            if seam > _EPS:
                sides.append(seam)
    return float(min(sides))


def _cuts(poly: Polygon) -> list[list[Polygon]]:
    """Every two-or-more-piece split of ``poly`` by one chord from a reflex vertex.

    Parameters
    ----------
    poly : Polygon
        Non-rectangular rectilinear polygon.

    Returns
    -------
    list of list of Polygon
        One entry per distinct chord, in a fixed order (vertical first, then by vertex).
    """
    out = []
    seen = set()
    for vertical in (True, False):
        for pivot in sorted(_reflex(poly)):
            chord = _chord(poly, pivot, vertical)
            if chord is None or chord.wkt in seen:
                continue
            seen.add(chord.wkt)
            parts = [g for g in split(poly, chord).geoms if g.geom_type == "Polygon"]
            parts = [Polygon(g.exterior) for g in parts if g.area > _EPS]
            if len(parts) >= 2:
                out.append(parts)
    return out


def partition(
    polygon: Polygon,
    strategy: str,
    max_rectangles: int,
    *,
    convention: Callable[[Polygon], list[Polygon]],
) -> list[Polygon]:
    """Rectangles of ``polygon`` under the chosen strategy.

    Parameters
    ----------
    polygon : Polygon
        Valid rectilinear polygon.
    strategy : {"convention", "widest"}
        Cut order: the fixed convention, or the widest guillotine partition.
    max_rectangles : int
        Cap passed to the widest search.
    convention : callable
        The conventional partition, used for ``"convention"`` and for a staircase of
        more than :data:`WIDEST_MAX_REFLEX` reflex vertices.

    Returns
    -------
    list of Polygon
        The rectangles.

    Raises
    ------
    InvariantViolation
        On an unknown strategy.
    """
    if strategy not in ("convention", "widest"):
        raise InvariantViolation((f"unknown decomposition strategy: {strategy!r}",))
    if strategy == "widest" and len(_reflex(polygon)) <= WIDEST_MAX_REFLEX:
        return widest_partition(polygon, max_rectangles=max_rectangles)
    return convention(polygon)


def widest_partition(poly: Polygon, *, max_rectangles: int) -> list[Polygon]:
    """Guillotine partition into rectangles whose narrowest side is the widest.

    Parameters
    ----------
    poly : Polygon
        Valid rectilinear polygon.
    max_rectangles : int
        Largest number of rectangles allowed.

    Returns
    -------
    list of Polygon
        The rectangles, in no particular order.

    Raises
    ------
    InvariantViolation
        If no guillotine partition fits in ``max_rectangles`` rectangles.

    Examples
    --------
    A T whose stem is 1 m wide is cut into the stem and the bar, not into slivers:

    >>> from shapely.geometry import Polygon
    >>> t = Polygon([(0, 0), (1, 0), (1, 2), (3, 2), (3, 3), (-2, 3), (-2, 2), (0, 2)])
    >>> sorted(round(p.area, 6) for p in widest_partition(t, max_rectangles=4))
    [2.0, 5.0]
    """
    memo: dict[str, _Found | None] = {}

    def best(p: Polygon, budget: int) -> _Found | None:
        key = f"{Polygon(p.exterior).normalize().wkt}|{budget}"
        if key in memo:
            return memo[key]
        result: _Found | None = None
        if budget < 1:
            result = None
        elif _is_rectangle(p):
            result = (_min_side([p]), 1, [p])
        elif budget >= 2:
            for parts in _cuts(p):
                result = _better(result, _combine(parts, budget, best))
        memo[key] = result
        return result

    found = best(Polygon(poly.exterior), max_rectangles)
    if found is None:
        raise InvariantViolation((f"no guillotine partition within {max_rectangles} rectangles",))
    return found[2]


def _combine(parts: list[Polygon], budget: int, best: _Search) -> _Found | None:
    """Best partitions of each piece, joined, if they fit in ``budget`` rectangles.

    Parameters
    ----------
    parts : list of Polygon
        Pieces of one cut.
    budget : int
        Rectangles available for all parts together.
    best : callable
        The memoized search, ``best(part, budget)``.

    Returns
    -------
    tuple or None
        ``(narrowest side, rectangle count, rectangles)``, or ``None`` if over budget.
    """
    rects: list[Polygon] = []
    for k, part in enumerate(parts):
        # Each part still to come needs at least one rectangle.
        sub = best(part, budget - len(rects) - (len(parts) - k - 1))
        if sub is None:
            return None
        rects.extend(sub[2])
    return (_min_side(rects), len(rects), rects)


def _better(a: _Found | None, b: _Found | None) -> _Found | None:
    """The wider candidate, then the one with fewer rectangles; ``a`` on a full tie.

    Parameters
    ----------
    a, b : tuple or None
        Candidates ``(narrowest side, rectangle count, rectangles)``.

    Returns
    -------
    tuple or None
        The preferred candidate.
    """
    if b is None:
        return a
    if a is None:
        return b
    if b[0] > a[0] + 1e-9 or (abs(b[0] - a[0]) <= 1e-9 and b[1] < a[1]):
        return b
    return a
