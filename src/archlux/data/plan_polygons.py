"""Turn labelled room polygons into the inputs of :func:`archlux.legalize`.

Shared by the SVG reader (:mod:`archlux.data.svg_plans`) and the raster reader
(:mod:`archlux.data.raster_plans`): both end with rooms as polygons in metres, the y
axis pointing up, and a name per room. This module straightens them, types them,
cuts them into rectangles and builds the plan, its context and its fused rooms.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

from archlux.data.plan_labels import EXTERIOR_TYPES, french_house_regulation, room_type_of
from archlux.errors import InvalidInput, InvariantViolation
from archlux.geom.rectilinear import RectilinearRoom, decompose
from archlux.types import Context, Orientation, Plan, Point, Regulation, Room, Structure

__all__ = ["DrawnPlan", "RawRoom", "assemble_drawn_plan", "straighten"]

_ROUND = 6  # decimals kept on coordinates, in metres: a micrometre


@dataclass(frozen=True, slots=True)
class RawRoom:
    """A room as read from a drawing, before any interpretation.

    Attributes
    ----------
    id : str
        Identifier in the source (element id, region number).
    label : str
        Every name found for the room, possibly empty.
    points : tuple of Point
        Vertices in metres, y axis up, any origin.
    declared_area : float or None
        Area printed on the drawing, in square metres, if any.
    type : str or None
        Room type forced by the reader; ``None`` reads it from ``label``.
    """

    id: str
    label: str
    points: tuple[Point, ...]
    declared_area: float | None = None
    type: str | None = None


@dataclass(frozen=True, slots=True)
class DrawnPlan:
    """A drawn plan ready for :func:`archlux.legalize`, with what the reading found.

    Attributes
    ----------
    plan : Plan
        Rectangles of the interior rooms (``<id>__<k>`` for a cut room).
    ctx : Context
        Outline, regulation, north.
    merges : tuple of RectilinearRoom
        Fused rooms, to pass as ``legalize(..., merges=)``.
    labels : tuple of (str, str)
        Room id and the label it was read from.
    declared_areas : tuple of (str, float)
        Room id and the area printed on the drawing.
    exterior : tuple of (str, str, float)
        Exterior spaces set aside: id, type and area in square metres.
    notes : tuple of str
        What the reader had to guess or approximate.
    origin : Point
        Where the source's point ``(0, 0)`` of the plan lies in the source frame: add it
        to a plan coordinate to map it back onto the source.
    """

    plan: Plan
    ctx: Context
    merges: tuple[RectilinearRoom, ...]
    labels: tuple[tuple[str, str], ...]
    declared_areas: tuple[tuple[str, float], ...]
    exterior: tuple[tuple[str, str, float], ...]
    notes: tuple[str, ...]
    origin: Point = (0.0, 0.0)

    def room_area(self, room_id: str) -> float:
        """Area of a room of the plan, summed over its rectangles.

        Parameters
        ----------
        room_id : str
            Room id, without the ``__<k>`` suffix of its rectangles.

        Returns
        -------
        float
            Area in square metres.
        """
        return sum(r.area for r in self.plan.rooms if r.id.split("__")[0] == room_id)


def straighten(points: tuple[Point, ...], tolerance: float) -> tuple[Point, ...]:
    """Make every edge within ``tolerance`` of an axis exactly axial.

    The coordinate of the previous vertex is carried to the next one, so the ring
    closes without a residual diagonal. Repeated and collinear vertices are removed.

    Parameters
    ----------
    points : tuple of Point
        Vertices of a ring, not repeating the first.
    tolerance : float
        Largest deviation, in metres, snapped onto an axis.

    Returns
    -------
    tuple of Point
        The straightened ring.

    Examples
    --------
    >>> straighten(((0, 0), (4, 0.02), (4.01, 3), (0, 3)), 0.05)
    ((0.0, 0.0), (4.0, 0.0), (4.0, 3.0), (0.0, 3.0))
    """
    pts = [(round(float(x), _ROUND), round(float(y), _ROUND)) for x, y in points]
    for i in range(1, len(pts) + 1):
        (ax, ay), (bx, by) = pts[i - 1], pts[i % len(pts)]
        if abs(bx - ax) <= tolerance and abs(by - ay) > tolerance:
            bx = ax
        elif abs(by - ay) <= tolerance and abs(bx - ax) > tolerance:
            by = ay
        if i < len(pts):
            pts[i] = (bx, by)
        elif (bx, by) != pts[0]:  # closing edge: move the last vertex, not the first
            lx, ly = pts[-1]
            pts[-1] = (lx, by) if abs(bx - lx) <= tolerance else (bx, ly)
    return _drop_collinear(pts)


def _drop_collinear(pts: list[Point]) -> tuple[Point, ...]:
    """Remove repeated vertices and vertices in the middle of a straight run.

    Parameters
    ----------
    pts : list of Point
        Vertices of a ring.

    Returns
    -------
    tuple of Point
        The ring without redundant vertices.
    """
    ring = [p for i, p in enumerate(pts) if p != pts[i - 1]] or pts[:1]
    changed = True
    while changed and len(ring) > 3:
        changed = False
        for i, (bx, by) in enumerate(ring):
            (ax, ay), (cx, cy) = ring[i - 1], ring[(i + 1) % len(ring)]
            if abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx)) <= 1e-12:
                del ring[i]
                changed = True
                break
    return tuple(ring)


def _slug(text: str, fallback: str) -> str:
    """Identifier made of lower-case letters, digits and underscores.

    Parameters
    ----------
    text : str
        Source identifier.
    fallback : str
        Used when ``text`` holds nothing usable.

    Returns
    -------
    str
        The identifier, without the ``__`` reserved for rectangles of a cut room.
    """
    slug = re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", text.lower())).strip("_")
    return slug or fallback


def _polygon(points: tuple[Point, ...], snap: float, notes: list[str], rid: str) -> Polygon:
    """Straightened polygon of a room; its bounding box if it stays non-rectilinear.

    Parameters
    ----------
    points : tuple of Point
        Vertices in metres.
    snap : float
        Straightening tolerance, in metres.
    notes : list of str
        Receives a note when the room is replaced by its bounding box.
    rid : str
        Room id, for the note.

    Returns
    -------
    Polygon
        A valid rectilinear polygon.
    """
    poly = Polygon(straighten(points, snap))
    edges = list(zip(poly.exterior.coords[:-1], poly.exterior.coords[1:], strict=True))
    axial = all(abs(a[0] - b[0]) < 1e-9 or abs(a[1] - b[1]) < 1e-9 for a, b in edges)
    if poly.is_valid and axial and poly.area > 0:
        return poly
    notes.append(f"{rid}: shape is not rectilinear after straightening, bounding box used")
    return Polygon(points).envelope


def _outline(polys: list[Polygon], given: tuple[Point, ...] | None, snap: float) -> Polygon:
    """Outline of the plan: the given one straightened, or the union of the rooms.

    Parameters
    ----------
    polys : list of Polygon
        Interior rooms.
    given : tuple of Point or None
        Outline drawn in the file, if any.
    snap : float
        Straightening tolerance; also the half-width of the gaps the union closes.

    Returns
    -------
    Polygon
        The outline.
    """
    if given is not None:
        return Polygon(straighten(given, snap))
    closed = unary_union(polys).buffer(snap * 4, join_style="mitre")
    closed = closed.buffer(-snap * 4, join_style="mitre")
    if isinstance(closed, MultiPolygon):
        closed = max(closed.geoms, key=lambda g: g.area)
    return Polygon(straighten(tuple(closed.exterior.coords[:-1]), snap))


def _type_of(raw: RawRoom, notes: list[str]) -> str:
    """Room type of a raw room, ``"room"`` with a note when the label names nothing.

    Parameters
    ----------
    raw : RawRoom
        The room.
    notes : list of str
        Receives a note when the type is unknown.

    Returns
    -------
    str
        The room type.
    """
    found = raw.type or room_type_of(raw.label)
    if found is None:
        notes.append(f"{raw.id}: no known room name in {raw.label!r}, typed 'room'")
        return "room"
    return found


def assemble_drawn_plan(
    raw: list[RawRoom],
    *,
    outline: tuple[Point, ...] | None = None,
    regulation: Regulation | None = None,
    snap: float = 0.05,
    north_deg: float = 0.0,
    max_rectangles: int = 8,
) -> DrawnPlan:
    """Build plan, context and fused rooms from labelled room polygons.

    Parameters
    ----------
    raw : list of RawRoom
        Rooms in metres, y axis up.
    outline : tuple of Point or None, optional
        Outline drawn on the plan; ``None`` derives it from the rooms.
    regulation : Regulation or None, optional
        ``None`` takes :func:`archlux.data.plan_labels.french_house_regulation`.
    snap : float, optional
        Straightening tolerance, in metres.
    north_deg : float, optional
        Orientation of north, in degrees.
    max_rectangles : int, optional
        Largest number of rectangles per room.

    Returns
    -------
    DrawnPlan
        The plan, its context, its fused rooms and the reading notes.

    Raises
    ------
    InvalidInput
        If no interior room remains.
    """
    notes: list[str] = []
    origin = _origin(raw, outline)
    read = _read_rooms(raw, origin, snap, notes)
    interior = [poly for _, poly, room_type, _ in read if room_type not in EXTERIOR_TYPES]
    if not interior:
        raise InvalidInput("rooms", "no interior room: only exterior spaces were found")
    shifted = tuple((x - origin[0], y - origin[1]) for x, y in outline) if outline else None
    ring_polygon = _outline(interior, shifted, snap)
    kept, exterior = _split_exterior(read, ring_polygon, snap, notes)
    rooms, merges = _cut_all(kept, max_rectangles, notes)
    ring = tuple(ring_polygon.exterior.coords[:-1])
    plan = Plan(rooms=tuple(rooms), walls=(), openings=(), outline=ring)
    ctx = _context(plan, ring, regulation, north_deg)
    labels = tuple((rid, item.label) for rid, _, _, item in kept)
    areas = _declared(kept)
    return DrawnPlan(plan, ctx, tuple(merges), labels, areas, tuple(exterior), tuple(notes), origin)


def _origin(raw: list[RawRoom], outline: tuple[Point, ...] | None) -> Point:
    """Lower-left corner of everything drawn.

    Parameters
    ----------
    raw : list of RawRoom
        The rooms.
    outline : tuple of Point or None
        The outline, if drawn.

    Returns
    -------
    Point
        Smallest abscissa and ordinate.
    """
    every = [p for r in raw for p in r.points] + list(outline or ())
    return (min(p[0] for p in every), min(p[1] for p in every))


def _declared(kept: list[tuple[str, Polygon, str, RawRoom]]) -> tuple[tuple[str, float], ...]:
    """Areas written on the plan, per room.

    Parameters
    ----------
    kept : list of (str, Polygon, str, RawRoom)
        The rooms of the tiling.

    Returns
    -------
    tuple of (str, float)
        ``(id, area)`` of every room whose label states an area.
    """
    return tuple(
        (rid, item.declared_area) for rid, _, _, item in kept if item.declared_area is not None
    )


def _split_exterior(
    read: list[tuple[str, Polygon, str, RawRoom]],
    ring: Polygon,
    snap: float,
    notes: list[str],
) -> tuple[list[tuple[str, Polygon, str, RawRoom]], list[tuple[str, str, float]]]:
    """Separate the spaces outside the outline from those of the tiling.

    Parameters
    ----------
    read : list of (str, Polygon, str, RawRoom)
        Every room read.
    ring : Polygon
        The outline.
    snap : float
        Straightening tolerance, in metres.
    notes : list of str
        Receives the reading notes.

    Returns
    -------
    tuple
        The rooms of the tiling, and ``(id, type, area)`` of each exterior space.
    """
    kept, exterior = [], []
    for rid, poly, room_type, item in read:
        outside = room_type in EXTERIOR_TYPES
        if outside and not _enclosed(poly, ring, snap):
            exterior.append((rid, room_type, round(poly.area, 4)))
            continue
        if outside:
            notes.append(f"{rid}: {room_type} enclosed by the rooms, kept in the tiling")
        kept.append((rid, poly, room_type, item))
    return kept, exterior


def _context(
    plan: Plan, ring: tuple[Point, ...], regulation: Regulation | None, north_deg: float
) -> Context:
    """Context of a drawn plan: no load-bearing wall, the program of its room types.

    Parameters
    ----------
    plan : Plan
        The plan.
    ring : tuple of Point
        Its outline.
    regulation : Regulation or None
        ``None`` takes :func:`archlux.data.plan_labels.french_house_regulation`.
    north_deg : float
        Orientation of north, in degrees.

    Returns
    -------
    Context
        The context.
    """
    return Context(
        structure=Structure(load_bearing_walls=()),
        orientation=Orientation(deg=north_deg),
        regulation=regulation if regulation is not None else french_house_regulation(),
        program=tuple(sorted({r.type for r in plan.rooms})),
        outline=ring,
    )


def _cut_all(
    kept: list[tuple[str, Polygon, str, RawRoom]], max_rectangles: int, notes: list[str]
) -> tuple[list[Room], list[RectilinearRoom]]:
    """Rectangles and fusions of every kept room.

    Parameters
    ----------
    kept : list of (str, Polygon, str, RawRoom)
        Identifier, polygon, type and source of each room of the tiling.
    max_rectangles : int
        Largest number of rectangles per room.
    notes : list of str
        Receives the reading notes.

    Returns
    -------
    tuple of (list of Room, list of RectilinearRoom)
        All rectangles, and the fusions of the rooms cut into several.
    """
    rooms: list[Room] = []
    merges: list[RectilinearRoom] = []
    for rid, poly, room_type, _ in kept:
        rooms_of, merged = _cut(poly, rid, room_type, max_rectangles, notes)
        rooms.extend(rooms_of)
        merges.extend(merged)
    return rooms, merges


def _read_rooms(
    raw: list[RawRoom], origin: Point, snap: float, notes: list[str]
) -> list[tuple[str, Polygon, str, RawRoom]]:
    """Identifier, straightened polygon and type of every raw room.

    Parameters
    ----------
    raw : list of RawRoom
        Rooms as read.
    origin : Point
        Point moved to ``(0, 0)``.
    snap : float
        Straightening tolerance, in metres.
    notes : list of str
        Receives the reading notes.

    Returns
    -------
    list of (str, Polygon, str, RawRoom)
        One entry per raw room, in the same order.
    """
    out = []
    seen: set[str] = set()
    for rank, item in enumerate(raw):
        rid = _slug(item.id, f"room{rank}")
        rid = rid if rid not in seen else f"{rid}_{rank}"
        seen.add(rid)
        shifted = tuple((x - origin[0], y - origin[1]) for x, y in item.points)
        out.append((rid, _polygon(shifted, snap, notes, rid), _type_of(item, notes), item))
    return out


def _enclosed(poly: Polygon, outline: Polygon, snap: float) -> bool:
    """Whether an exterior space lies inside the outline (a patio, an inner courtyard).

    Parameters
    ----------
    poly : Polygon
        The exterior space.
    outline : Polygon
        Outline of the plan.
    snap : float
        Tolerance, in metres.

    Returns
    -------
    bool
        ``True`` if the space is inside the outline.
    """
    return bool(outline.buffer(snap).contains(poly))


def _cut(
    poly: Polygon, rid: str, room_type: str, max_rectangles: int, notes: list[str]
) -> tuple[list[Room], list[RectilinearRoom]]:
    """Rectangles of one room and, if it has several, its fusion.

    Parameters
    ----------
    poly : Polygon
        Rectilinear room polygon.
    rid, room_type : str
        Identity of the room.
    max_rectangles : int
        Largest number of rectangles.
    notes : list of str
        Receives a note when the room has to fall back to its bounding box.

    Returns
    -------
    tuple of (list of Room, list of RectilinearRoom)
        The rectangles, and the fusion when there are several.
    """
    try:
        fragment = decompose(
            poly, id=rid, room_type=room_type, max_rectangles=max_rectangles, strategy="widest"
        )
    except InvariantViolation as failure:
        notes.append(f"{rid}: {failure}; bounding box used")
        x0, y0, x1, y1 = poly.bounds
        return [Room(id=rid, type=room_type, x=x0, y=y0, w=x1 - x0, h=y1 - y0)], []
    if len(fragment.rectangles) == 1:
        only = fragment.rectangles[0]
        return [Room(id=rid, type=room_type, x=only.x, y=only.y, w=only.w, h=only.h)], []
    return list(fragment.rectangles), [fragment]
