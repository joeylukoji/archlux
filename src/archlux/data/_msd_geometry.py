"""Geometry of the MSD conversion: straightening, snapping, stitching, walls, openings.

Split from :mod:`archlux.data.loaders` (tech-debt D1); import from there.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from archlux.data._msd_model import _EPS, _MAX_WALL_WIDTH
from archlux.types import (
    Opening,
    Wall,
)

if TYPE_CHECKING:
    pass


def _identifier(value: str) -> str:
    """Normalize a numeric identifier.

    MSD writes ``area_id`` as a float (``484803.0``), Swiss Dwellings as an
    integer (``484803``). Without this normalization the join yields **0%**
    instead of 99%.

    Parameters
    ----------
    value
        Identifier as written in the CSV, integer or float text.

    Returns
    -------
    str
        The identifier as an integer string; the input unchanged if it is not numeric.
    """
    text = str(value).strip()
    try:
        return str(int(float(text)))
    except ValueError:
        return text


def _angles_and_lengths(  # lang-ok: kept private identifier
    polygons: list[Polygon],
) -> tuple[list[float], list[float]]:
    """Angle and length of each edge, to estimate the grid direction.

    Parameters
    ----------
    polygons
        Polygons whose exterior edges are measured.

    Returns
    -------
    tuple of list of float
        The angle of each edge in degrees, and its length.
    """
    angles: list[float] = []
    lengths: list[float] = []
    for poly in polygons:
        coords = list(poly.exterior.coords)[:-1]
        for (x0, y0), (x1, y1) in zip(coords, coords[1:] + coords[:1], strict=True):
            length = math.hypot(x1 - x0, y1 - y0)
            if length <= _EPS:
                continue
            angles.append(math.degrees(math.atan2(y1 - y0, x1 - x0)))
            lengths.append(length)
    return angles, lengths


def _snap(poly: Polygon, tolerance: float) -> Polygon:
    """Force each near-axial edge to be exactly axial.

    The snap propagates the coordinate of the previous vertex: it closes the
    outline without creating a residual diagonal edge, which a simple rounding
    does not guarantee.

    Parameters
    ----------
    poly
        Polygon to straighten.
    tolerance
        Largest gap, in metres, still snapped onto an axis.

    Returns
    -------
    Polygon
        The polygon with every near-axial edge made exactly axial.
    """
    coords = [list(point) for point in list(poly.exterior.coords)[:-1]]
    n = len(coords)
    for i in range(n):
        j = (i + 1) % n
        dx = abs(coords[j][0] - coords[i][0])
        dy = abs(coords[j][1] - coords[i][1])
        if dx <= tolerance and dx <= dy:
            coords[j][0] = coords[i][0]
        elif dy <= tolerance:
            coords[j][1] = coords[i][1]
    return Polygon([(float(x), float(y)) for x, y in coords])


def _grid(values: list[float], tolerance: float) -> dict[float, float]:
    """Group nearby coordinates and return the representative of each group.

    Increasing sweep: a group is opened, values are aggregated into it as long
    as the gap to the **previous** value stays under ``tolerance``, and the
    representative is the mean of the group. The grouping is therefore
    transitive by construction — two values more than ``tolerance`` apart can
    end up together if a chain links them, which is the intended behaviour for
    a run of partitions.

    Parameters
    ----------
    values
        Coordinates to group.
    tolerance
        Largest gap, in metres, between consecutive values of a group.

    Returns
    -------
    dict of float to float
        Mapping from each value to the representative of its group.
    """
    if not values:
        return {}
    sorted_lines = sorted(values)
    groups: list[list[float]] = [[sorted_lines[0]]]
    for value in sorted_lines[1:]:
        if value - groups[-1][-1] <= tolerance:
            groups[-1].append(value)
        else:
            groups.append([value])
    mapping: dict[float, float] = {}
    for group in groups:
        representative = sum(group) / len(group)
        for value in group:
            mapping[value] = representative
    return mapping


def _stitch(polygons: list[Polygon], tolerance: float) -> list[Polygon]:
    r"""Snap rooms back together onto a common grid, so they tile exactly.

    In MSD an ``area`` is the **interior** surface of a room: neighbouring
    rooms are separated by the thickness of the partition (measured median
    :math:`0{,}209\\,\\mathrm{m}` of wall, :math:`0{,}067\\,\\mathrm{m}` gap
    between rooms; only 1.7% are contiguous). ``archlux``'s model, in
    contrast, assumes zero-thickness partitions and an exact tiling of the
    outline — ``certify.proof`` rejects any area gap.

    The abscissas and ordinates of every vertex of the apartment are therefore
    quantized onto a common grid: two edges less than ``tolerance`` apart
    become **the same** edge, halfway between. The rooms then touch exactly,
    and the real thickness is still carried by ``Wall.thickness``.

    This is a **transformation of the corpus**, not a correction: it moves
    partitions by at most ``tolerance / 2``. Any publication must cite the
    value used and the area bias it induces.

    Parameters
    ----------
    polygons
        Straightened room surfaces.
    tolerance
        Largest gap, in metres, merged into one edge.

    Returns
    -------
    list of Polygon
        The rooms snapped onto a common grid; empty if a room degenerates.
    """
    xs: list[float] = []
    ys: list[float] = []
    for poly in polygons:
        for x, y in list(poly.exterior.coords)[:-1]:
            xs.append(float(x))
            ys.append(float(y))
    grid_x = _grid(xs, tolerance)
    grid_y = _grid(ys, tolerance)
    stitched: list[Polygon] = []
    for poly in polygons:
        coords = [(grid_x[float(x)], grid_y[float(y)]) for x, y in list(poly.exterior.coords)[:-1]]
        clean = _distinct_vertices(coords)
        if len(clean) < 4:
            return []
        stitched.append(Polygon(clean))
    return stitched


def _distinct_vertices(coords: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Drop consecutive repeated vertices, the closing one included.

    Snapping can flatten an edge: consecutive vertices that became identical are
    removed, otherwise shapely returns an invalid polygon.

    Parameters
    ----------
    coords
        Ring vertices, without the closing repetition of the first.

    Returns
    -------
    list of tuple
        The vertices with no two consecutive ones equal, first and last included.
    """
    clean: list[tuple[float, float]] = []
    for point in coords:
        if not clean or point != clean[-1]:
            clean.append(point)
    if len(clean) >= 2 and clean[0] == clean[-1]:
        clean.pop()
    return clean


def _wall_segment(poly: Polygon) -> LineString | None:  # lang-ok: kept private identifier
    """Long axis of a partition, from its minimum rotated bounding rectangle.

    Parameters
    ----------
    poly
        Partition polygon.

    Returns
    -------
    LineString or None
        The long axis of the partition, or ``None`` when its rectangle is degenerate or thicker
        than a wall.
    """
    rect = poly.minimum_rotated_rectangle
    if not isinstance(rect, Polygon) or rect.is_empty:
        return None
    coords = list(rect.exterior.coords)[:-1]
    if len(coords) != 4:
        return None
    sides = [
        (math.dist(coords[i], coords[(i + 1) % 4]), coords[i], coords[(i + 1) % 4])
        for i in range(4)
    ]
    sides.sort(key=lambda c: c[0])
    thickness = sides[0][0]
    if thickness > _MAX_WALL_WIDTH:
        return None
    _, a, b = sides[-1]
    center = poly.centroid
    ux = (b[0] - a[0]) / max(math.dist(a, b), _EPS)
    uy = (b[1] - a[1]) / max(math.dist(a, b), _EPS)
    half = math.dist(a, b) / 2.0
    return LineString(
        [
            (center.x - half * ux, center.y - half * uy),
            (center.x + half * ux, center.y + half * uy),
        ]
    )


def _walls_from_polygons(polygons: list[Polygon], thicknesses: list[float]) -> tuple[Wall, ...]:
    """Convert solid partitions into axis segments, with stable identifiers.

    Parameters
    ----------
    polygons
        Straightened partition polygons.
    thicknesses
        Thickness of each partition, in metres.

    Returns
    -------
    tuple of Wall
        One wall per usable partition, with stable identifiers.
    """
    walls: list[Wall] = []
    for rank, (poly, thickness) in enumerate(zip(polygons, thicknesses, strict=True)):
        segment = _wall_segment(poly)  # lang-ok: kept private identifier
        if segment is None or segment.length <= _EPS:
            continue
        (ax, ay), (bx, by) = list(segment.coords)
        walls.append(
            Wall(
                id=f"m{rank:04d}",
                a=(float(ax), float(ay)),
                b=(float(bx), float(by)),
                load_bearing=False,
                thickness=float(thickness),
            )
        )
    return tuple(walls)


def _opening_from_window(window: Polygon, walls: tuple[Wall, ...], rank: int) -> Opening | None:
    """Project an opening onto the nearest wall, in **relative** coordinates.

    Parameters
    ----------
    window
        Straightened window polygon.
    walls
        Walls the window may sit on.
    rank
        Order of the window, used for its identifier.

    Returns
    -------
    Opening or None
        The opening on the nearest wall in relative coordinates, or ``None`` when there is no
        usable wall or the opening does not fit on it.
    """
    if not walls:
        return None
    center = window.centroid
    wall = min(walls, key=lambda w: LineString([w.a, w.b]).distance(center))
    axis = LineString([wall.a, wall.b])
    length = axis.length
    if length <= _EPS:
        return None
    s = float(axis.project(Point(center.x, center.y)) / length)
    relative_width = _window_length(window) / length
    if not _fits_on_wall(s, relative_width):
        return None
    return Opening(id=f"b{rank:04d}", wall_id=wall.id, s=s, relative_width=relative_width)


def _window_length(window: Polygon) -> float:
    """Opening length: the longer side of its minimum rotated bounding rectangle.

    Parameters
    ----------
    window
        Straightened window polygon.

    Returns
    -------
    float
        Longer side of the rectangle; when it is not a four-vertex ring, a quarter of
        its perimeter, or 0 for a window of null area.
    """
    rectangle = window.minimum_rotated_rectangle
    coords = list(rectangle.exterior.coords)[:-1]
    if len(coords) == 4:
        return max(math.dist(coords[i], coords[(i + 1) % 4]) for i in range(4))
    return float(rectangle.length / 4.0) if window.area > 0 else 0.0


def _fits_on_wall(s: float, relative_width: float) -> bool:
    """Whether an opening centred at ``s`` stays within its wall.

    Parameters
    ----------
    s
        Relative abscissa of the centre.
    relative_width
        Width as a share of the wall's length.

    Returns
    -------
    bool
        False when the width is out of ``]0, 1]``, the centre out of ``[0, 1]``, or the
        opening overhangs an end of its wall (the validator would refuse the plan).
    """
    if not 0.0 < relative_width <= 1.0 or not 0.0 <= s <= 1.0:
        return False
    return not (s - relative_width / 2 < -_EPS or s + relative_width / 2 > 1.0 + _EPS)


def _simple_outline(rooms: list[Polygon]) -> tuple[tuple[float, float], ...] | None:
    """Outer ring of the union of rooms, or ``None`` if it is not simple.

    A plan whose union is a ``MultiPolygon`` (apartment in two pieces) or
    pierced by an inner ring cannot be represented: ``Plan.outline`` is a
    single ring, and ``certify.proof`` compares a union area to the area of
    **this** outline. Silently plugging the hole would fabricate a gap that
    does not exist.

    Parameters
    ----------
    rooms
        Room polygons of the apartment.

    Returns
    -------
    tuple of tuple of float or None
        The outer ring of their union, or ``None`` when it is not one simple polygon.
    """
    union = unary_union(rooms)
    if not isinstance(union, Polygon) or union.is_empty:
        return None
    if list(union.interiors):
        return None
    return tuple((float(x), float(y)) for x, y in list(union.exterior.coords)[:-1])
