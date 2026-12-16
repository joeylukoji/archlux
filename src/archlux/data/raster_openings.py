"""Doors and windows of a builder's plan: read on the image, set back on a corrected plan.

A reading gives each opening as a segment of the source drawing, between two rooms or
between a room and the outside. Correction moves the walls, so the segment is not
kept: :func:`place_opening` derives it again from the corrected rooms, on the wall
they share, at the same place along it (``ARCHITECTURE.md`` §10: an opening follows
its wall, it has no absolute position of its own).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

import numpy as np
from scipy import ndimage as ndi
from shapely.geometry import LineString, Point
from shapely.geometry.base import BaseGeometry

from archlux.data.plan_labels import room_type_of
from archlux.data.raster_marks import Swing, on_leaf

__all__ = ["DrawnOpening", "place_opening", "read_openings"]

_REACH_M = 0.4  # past any wall: walls are split between the rooms on their sides
_WINDOW_M = (0.4, 0.1)  # shortest window, thinnest frame
_GARAGE_DOOR_M = 1.8
_SLACK_M = 0.15  # two corrected rooms this close share a wall
_FRAME_M = 0.3  # the two lines of a window frame lie at most this far apart

Pixel = tuple[int, int]
Coords = tuple[float, float]


@dataclass(frozen=True, slots=True)
class DrawnOpening:
    """An opening read on the drawing.

    Attributes
    ----------
    kind : str
        ``"door"``, ``"window"`` or ``"garage_door"``.
    rooms : tuple of int
        Room index on each side, as in ``RasterReading.rooms_px``; 0 is the outside,
        covered spaces included.
    ends : tuple of (float, float)
        Ends of the opening in metres, source frame, y axis up; a door's hinge first.
    swing : int
        Room index a door opens into; 0 for the outside and for windows.
    """

    kind: str
    rooms: tuple[int, int]
    ends: tuple[Coords, Coords]
    swing: int = 0

    @property
    def width(self) -> float:
        """Width of the opening, in metres.

        Returns
        -------
        float
            Distance between its ends.
        """
        (x0, y0), (x1, y1) = self.ends
        return float(np.hypot(x1 - x0, y1 - y0))


def _room_at(rooms_px: np.ndarray, pixel: tuple[float, float], interior: int) -> int:
    """Interior room index at a pixel; 0 off the image, outside or in a covered space.

    Parameters
    ----------
    rooms_px : numpy.ndarray
        Room index per pixel.
    pixel : tuple of float
        ``(row, col)``.
    interior : int
        Highest interior room index.

    Returns
    -------
    int
        The room index, or 0.
    """
    r, c = round(pixel[0]), round(pixel[1])
    if not (0 <= r < rooms_px.shape[0] and 0 <= c < rooms_px.shape[1]):
        return 0
    index = int(rooms_px[r, c])
    return index if index <= interior else 0


def _sides(
    rooms_px: np.ndarray, a: Pixel, b: Pixel, interior: int, scale: float
) -> tuple[int, int]:
    """Room on each side of the segment ``a``-``b``, looked for across the wall.

    Parameters
    ----------
    rooms_px : numpy.ndarray
        Room index per pixel, walls split between rooms.
    a, b : tuple of int
        Ends of the segment, ``(row, col)``.
    interior : int
        Highest interior room index; above it are covered spaces.
    scale : float
        Pixels per metre.

    Returns
    -------
    tuple of int
        Room index on the left and on the right of the segment; 0 for the outside.
    """
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    length = max(1.0, float(np.hypot(b[0] - a[0], b[1] - a[1])))
    normal = ((b[1] - a[1]) / length, -(b[0] - a[0]) / length)
    found = [
        _room_at(
            rooms_px,
            (
                mid[0] + sign * _REACH_M * scale * normal[0],
                mid[1] + sign * _REACH_M * scale * normal[1],
            ),
            interior,
        )
        for sign in (1, -1)
    ]
    return found[0], found[1]


def _metres(pixel: Pixel, height: int, scale: float) -> Coords:
    """Source metres, y up, of a pixel ``(row, col)``.

    Parameters
    ----------
    pixel : tuple of float
        ``(row, col)``.
    height : int
        Image height, in pixels.
    scale : float
        Pixels per metre.

    Returns
    -------
    tuple of float
        ``(x, y)`` in metres.
    """
    return pixel[1] / scale, (height - pixel[0]) / scale


def _door(
    swing: Swing, green: np.ndarray, rooms_px: np.ndarray, interior: int, scale: float
) -> DrawnOpening | None:
    """The door a swing draws: the side of its box that separates two rooms.

    The other side through the hinge is the leaf: drawn in green, it may run along a
    partition (where it is not taken for a free-standing leaf) and part two rooms too.

    Parameters
    ----------
    swing : Swing
        From :func:`~archlux.data.raster_marks.door_swings`.
    green : numpy.ndarray
        Green ink, leaves included.
    rooms_px : numpy.ndarray
        Room index per pixel, walls split between rooms.
    interior : int
        Highest interior room index.
    scale : float
        Pixels per metre.

    Returns
    -------
    DrawnOpening or None
        The door, hinge first; ``None`` if neither side of the box parts two rooms.
    """
    # not the leaf, then the far jamb (an end with a wall) first
    order = sorted(range(2), key=lambda k: (on_leaf(swing, k, green), not swing.walls[k]))
    for k in order:
        sides = _sides(rooms_px, swing.hinge, swing.ends[k], interior, scale)
        if sides[0] != sides[1]:
            height = rooms_px.shape[0]
            ends = (_metres(swing.hinge, height, scale), _metres(swing.ends[k], height, scale))
            return DrawnOpening("door", sides, ends, _room_at(rooms_px, swing.arc, interior))
    return None


def _centre_line(rows: slice, cols: slice) -> tuple[Pixel, Pixel, int, int]:
    """Centre line of a box along its longer side, and the box's two sides.

    Parameters
    ----------
    rows, cols : slice
        The box.

    Returns
    -------
    tuple
        Ends of the line ``(row, col)``, the shorter side and the longer side, in
        pixels.
    """
    height, width = rows.stop - rows.start, cols.stop - cols.start
    if width >= height:
        mid = (rows.start + rows.stop - 1) // 2
        return (mid, cols.start), (mid, cols.stop - 1), height, width
    mid = (cols.start + cols.stop - 1) // 2
    return (rows.start, mid), (rows.stop - 1, mid), width, height


def _frames(green: np.ndarray, reach: int) -> list[tuple[slice, slice]]:
    """Bounding boxes of the window frames, horizontal and vertical apart.

    A frame is often drawn as two thin lines, one on each face of the wall: each line
    is joined to its parallel twin across the wall only, so that two windows meeting
    at a corner of the house stay two frames.

    Parameters
    ----------
    green : numpy.ndarray
        Green ink, door leaves removed.
    reach : int
        Odd distance in pixels across which two parallel lines are one frame.

    Returns
    -------
    list of tuple of slice
        (rows, columns) of each frame.
    """
    parts, _ = ndi.label(green)
    boxes = ndi.find_objects(parts)
    flat = np.zeros(len(boxes) + 1, bool)
    flat[1:] = [r.stop - r.start <= c.stop - c.start for r, c in boxes]
    out = []
    for mask, kernel in (
        (flat[parts] & green, np.ones((reach, 1), bool)),
        (~flat[parts] & green, np.ones((1, reach), bool)),
    ):
        grouped, _ = ndi.label(ndi.binary_dilation(mask, kernel))
        out += [box for box in ndi.find_objects(np.where(mask, grouped, 0)) if box is not None]
    return out


def _windows(
    green: np.ndarray, rooms_px: np.ndarray, interior: int, garages: set[int], scale: float
) -> list[DrawnOpening]:
    """Windows and garage doors: green frames in an exterior wall.

    Parameters
    ----------
    green : numpy.ndarray
        Green ink, door leaves removed.
    rooms_px : numpy.ndarray
        Room index per pixel, walls split between rooms.
    interior : int
        Highest interior room index.
    garages : set of int
        Indices of the garages: a long frame there is the garage door.
    scale : float
        Pixels per metre.

    Returns
    -------
    list of DrawnOpening
        One per frame with a room on one side and the outside on the other.
    """
    out = []
    for rows, cols in _frames(green, max(3, int(_FRAME_M * scale)) | 1):
        a, b, across, along = _centre_line(rows, cols)
        if along < _WINDOW_M[0] * scale or (
            across < _WINDOW_M[1] * scale and along < _GARAGE_DOOR_M * scale
        ):
            continue
        sides = _sides(rooms_px, a, b, interior, scale)
        room = max(sides)
        if min(sides) != 0 or room == 0:
            continue
        kind = "garage_door" if room in garages and along >= _GARAGE_DOOR_M * scale else "window"
        height = rooms_px.shape[0]
        out.append(
            DrawnOpening(kind, sides, (_metres(a, height, scale), _metres(b, height, scale)))
        )
    return out


def read_openings(
    swings: list[Swing],
    green: np.ndarray,
    leaves: np.ndarray,
    rooms_px: np.ndarray,
    interior: int,
    names: Sequence[str],
    scale: float,
) -> tuple[DrawnOpening, ...]:
    """Every door with a swing, every window and garage door of a read plan.

    Parameters
    ----------
    swings : list of Swing
        From :func:`~archlux.data.raster_marks.door_swings`.
    green : numpy.ndarray
        Green ink: a door's leaf is told from its opening by it.
    leaves : numpy.ndarray
        Door leaf pixels, not windows.
    rooms_px : numpy.ndarray
        Room index per pixel, walls split between rooms.
    interior : int
        Highest interior room index; above it are covered spaces, counted as outside.
    names : sequence of str
        Name of each room index, from 1: a long frame in a garage is its door.
    scale : float
        Pixels per metre.

    Returns
    -------
    tuple of DrawnOpening
        Doors first, then windows and garage doors.
    """
    garages = {
        i for i, name in enumerate(names, start=1) if room_type_of(name.split(" | ")[0]) == "garage"
    }
    doors = [_door(swing, green, rooms_px, interior, scale) for swing in swings]
    return tuple(d for d in doors if d is not None) + tuple(
        _windows(green & ~leaves, rooms_px, interior, garages, scale)
    )


def _wall_pieces(near: BaseGeometry, far: BaseGeometry, horizontal: bool) -> list[LineString]:
    """Straight pieces of ``near``'s boundary along ``far``, in one direction.

    Parameters
    ----------
    near, far : shapely geometry
        The room the opening belongs to, and what lies beyond the wall.
    horizontal : bool
        Keep the pieces along x (``True``) or along y.

    Returns
    -------
    list of LineString
        Two-point segments.
    """
    shared = near.boundary.intersection(far.buffer(_SLACK_M, join_style=2))
    pieces = []
    for line in getattr(shared, "geoms", [shared]):
        if line.geom_type != "LineString":
            continue
        coords = list(line.coords)
        for (x0, y0), (x1, y1) in pairwise(coords):
            if (abs(x1 - x0) > abs(y1 - y0)) == horizontal and max(
                abs(x1 - x0), abs(y1 - y0)
            ) > 0.05:
                pieces.append(LineString([(x0, y0), (x1, y1)]))
    return pieces


def place_opening(
    opening: DrawnOpening, near: BaseGeometry, far: BaseGeometry
) -> tuple[Coords, Coords] | None:
    """Ends of an opening on the corrected wall between ``near`` and ``far``.

    The wall is the piece of ``near``'s boundary along ``far``, in the opening's
    direction, nearest to where the opening was drawn. The opening keeps its width and
    its place along that wall, moved inside it if the wall got shorter.

    Parameters
    ----------
    opening : DrawnOpening
        As read on the drawing, in the source frame.
    near : shapely geometry
        Corrected room on one side, in the source frame.
    far : shapely geometry
        Corrected room on the other side, or the outside of the building.

    Returns
    -------
    tuple of (float, float) or None
        Ends of the opening, a door's hinge first; ``None`` if the rooms no longer
        share a wall in that direction.

    Examples
    --------
    >>> from shapely.geometry import box
    >>> door = DrawnOpening("door", (1, 2), ((1.0, 3.05), (1.8, 3.05)), 1)
    >>> place_opening(door, box(0, 0, 4, 3.2), box(0, 3.2, 4, 6))
    ((1.0, 3.2), (1.8, 3.2))
    """
    (x0, y0), (x1, y1) = opening.ends
    horizontal = abs(x1 - x0) >= abs(y1 - y0)
    centre = Point((x0 + x1) / 2, (y0 + y1) / 2)
    pieces = _wall_pieces(near, far, horizontal)
    if not pieces:
        return None
    wall = min(pieces, key=centre.distance)
    axis = 0 if horizontal else 1
    lo, hi = sorted(c[axis] for c in wall.coords)
    width = min(opening.width, hi - lo - 0.1)
    if width <= 0.3:
        return None
    middle = min(max(centre.coords[0][axis], lo + 0.05 + width / 2), hi - 0.05 - width / 2)
    level = wall.coords[0][1 - axis]
    first, last = (middle - width / 2, middle + width / 2)
    if opening.ends[0][axis] > opening.ends[1][axis]:
        first, last = last, first
    if horizontal:
        return (round(first, 3), round(level, 3)), (round(last, 3), round(level, 3))
    return (round(level, 3), round(first, 3)), (round(level, 3), round(last, 3))
