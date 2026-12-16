"""Per-room descriptors **with openings**, computed from the decision vector (PLAN.md 6.3).

B7b measured that floor area alone ranks the Swiss Dwellings rooms better than the
analytic surrogate (Spearman 0.572 against -0.342 on disjoint sites): the surrogate saw
rectangles, never windows. These descriptors give a per-room model what a daylight rule
of thumb looks at: how much glazing a room has, which way it faces, and how deep the room
runs behind it.

Everything is derived from ``(x, orientation, glazing)``, the inputs of
:class:`~archlux.light.protocol.PerRoomSurrogate`, so a model trained on these features
can be called by the optimizer unchanged. Openings stay relative to their wall
(`ARCHITECTURE.md` §10): their absolute segment is derived here, never stored.

Each opening is assigned to the room whose boundary is closest to its midpoint, and faces
along the normal of its wall that points away from that room's centre. The assignment is
piecewise constant in ``x``: the features are continuous in the room fields except where
an opening changes room.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from archlux.errors import InvariantViolation
from archlux.light.protocol import Glazing
from archlux.types import Opening, Orientation, Wall

__all__ = ["FEATURE_NAMES", "AssignedOpening", "assign_openings", "room_features"]

_FIELDS = 4
_NO_SKY_FACTOR = 2.5
"""Rule-of-thumb limiting depth: a room is well lit up to about 2.5 times the window head
height (BRE / CIBSE LG10). Used only to scale ``depth_ratio``."""

FEATURE_NAMES = (
    "area",
    "log_area",
    "short_side",
    "long_side",
    "depth",
    "depth_ratio",
    "n_windows",
    "window_width",
    "glazing_ratio",
    "facing_cos",
    "facing_sin",
    "n_facades",
    "edge_distance",
    "n_rooms",
    "plan_area",
    "orientation_cos",
    "orientation_sin",
)
"""Column names of :func:`room_features`, in order."""


@dataclass(frozen=True, slots=True)
class AssignedOpening:
    """One opening, attached to a room.

    Attributes
    ----------
    room : int
        Index of the room, in the order of the decision vector.
    width : float
        Width of the opening, in metres.
    height : float
        Glazed height ``head_height - sill_height``, in metres.
    head : float
        Head height, in metres.
    facing : float
        Direction of the outward normal in the plan frame, radians in ``]-pi, pi]``.
    depth : float
        Extent of the room along that normal, in metres.
    """

    room: int
    width: float
    height: float
    head: float
    facing: float
    depth: float


def _rooms(x: np.ndarray) -> np.ndarray:
    """Reshape the decision vector into one ``(x, y, w, h)`` row per room.

    Parameters
    ----------
    x
        Decision vector.

    Returns
    -------
    numpy.ndarray
        Shape ``(n_rooms, 4)``.

    Raises
    ------
    InvariantViolation
        Empty vector, or a length that is not a multiple of four.
    """
    flat = np.asarray(x, dtype=float).ravel()
    if flat.size == 0 or flat.size % _FIELDS:
        raise InvariantViolation((f"decision vector of length {flat.size}: not 4 per room",))
    return flat.reshape(-1, _FIELDS)


def _boundary_distance(rooms: np.ndarray, point: tuple[float, float]) -> np.ndarray:
    """Distance from a point to the boundary of every room rectangle.

    Parameters
    ----------
    rooms
        ``(x, y, w, h)`` rows.
    point
        Point in the plan frame.

    Returns
    -------
    numpy.ndarray
        One distance per room, in metres.
    """
    px, py = point
    x0, y0 = rooms[:, 0], rooms[:, 1]
    x1, y1 = x0 + rooms[:, 2], y0 + rooms[:, 3]
    dx = np.maximum.reduce([x0 - px, np.zeros_like(x0), px - x1])
    dy = np.maximum.reduce([y0 - py, np.zeros_like(y0), py - y1])
    outside = np.hypot(dx, dy)
    inside = np.minimum.reduce([px - x0, x1 - px, py - y0, y1 - py])
    distance: np.ndarray = np.where((dx > 0) | (dy > 0), outside, np.abs(inside))
    return distance


def _assign_one(rooms: np.ndarray, opening: Opening, wall: Wall) -> AssignedOpening | None:
    """Attach one opening to its nearest room.

    Parameters
    ----------
    rooms
        ``(x, y, w, h)`` rows.
    opening
        The opening.
    wall
        Its wall.

    Returns
    -------
    AssignedOpening or None
        ``None`` for a degenerate (zero-length) opening.
    """
    a, b = opening.absolute_segment(wall)
    width = math.dist(a, b)
    if width <= 0.0:
        return None
    mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
    room = int(np.argmin(_boundary_distance(rooms, mid)))
    nx, ny = -(b[1] - a[1]) / width, (b[0] - a[0]) / width
    cx = rooms[room, 0] + rooms[room, 2] / 2.0
    cy = rooms[room, 1] + rooms[room, 3] / 2.0
    if nx * (mid[0] - cx) + ny * (mid[1] - cy) < 0.0:
        nx, ny = -nx, -ny
    depth = float(rooms[room, 2] if abs(nx) > abs(ny) else rooms[room, 3])
    return AssignedOpening(
        room=room,
        width=width,
        height=max(opening.head_height - opening.sill_height, 0.0),
        head=opening.head_height,
        facing=math.atan2(ny, nx),
        depth=depth,
    )


def assign_openings(x: np.ndarray, glazing: Glazing | None) -> list[AssignedOpening]:
    """Attach every opening to the room whose boundary is closest to its midpoint.

    Parameters
    ----------
    x : numpy.ndarray
        Decision vector, ``(x, y, w, h)`` per room.
    glazing : Glazing or None
        Openings and the walls that carry them. Openings on an unknown wall are skipped.

    Returns
    -------
    list of AssignedOpening
        In the order of ``glazing.openings``.

    Raises
    ------
    InvariantViolation
        If ``x`` is not four fields per room.
    """
    rooms = _rooms(x)
    if glazing is None or glazing.empty:
        return []
    walls = {wall.id: wall for wall in glazing.walls}
    assigned = (
        _assign_one(rooms, opening, walls[opening.wall_id])
        for opening in glazing.openings
        if opening.wall_id in walls
    )
    return [a for a in assigned if a is not None]


def _window_block(rooms: np.ndarray, assigned: list[AssignedOpening], theta: float) -> np.ndarray:
    """Window descriptors per room, zero where a room has no opening.

    Parameters
    ----------
    rooms
        ``(x, y, w, h)`` rows.
    assigned
        Openings attached to rooms.
    theta
        Plan azimuth, radians.

    Returns
    -------
    numpy.ndarray
        Columns ``depth`` to ``n_facades`` of :data:`FEATURE_NAMES`.
    """
    block = np.zeros((rooms.shape[0], 8), dtype=float)
    widest: dict[int, AssignedOpening] = {}
    facades: dict[int, set[int]] = {}
    for a in assigned:
        row = block[a.room]
        row[2] += 1.0
        row[3] += a.width
        row[4] += a.width * a.height
        row[5] += a.width * math.cos(a.facing + theta)
        row[6] += a.width * math.sin(a.facing + theta)
        facades.setdefault(a.room, set()).add(round(math.degrees(a.facing) / 90.0) % 4)
        if a.room not in widest or a.width > widest[a.room].width:
            widest[a.room] = a
    area = rooms[:, 2] * rooms[:, 3]
    block[:, 4] = np.divide(block[:, 4], area, out=np.zeros_like(area), where=area > 0)
    for room, a in widest.items():
        block[room, 0] = a.depth
        block[room, 1] = a.depth / (_NO_SKY_FACTOR * a.head) if a.head > 0 else 0.0
        block[room, 7] = float(len(facades[room]))
    return block


def room_features(
    x: np.ndarray, orientation: Orientation, glazing: Glazing | None = None
) -> np.ndarray:
    """Per-room descriptor matrix, columns :data:`FEATURE_NAMES`.

    Parameters
    ----------
    x : numpy.ndarray
        Decision vector, ``(x, y, w, h)`` per room.
    orientation : Orientation
        Azimuth of the plan, degrees. Facings are turned by it, so a window keeps its
        compass direction when the plan frame is straightened.
    glazing : Glazing or None, optional
        Openings. ``None`` and empty glazing give the same matrix, window columns zero.

    Returns
    -------
    numpy.ndarray
        Shape ``(n_rooms, len(FEATURE_NAMES))``, finite.

    Raises
    ------
    InvariantViolation
        If ``x`` is not four fields per room.

    Examples
    --------
    >>> import numpy as np
    >>> from archlux.types import Orientation
    >>> room_features(np.array([0.0, 0.0, 4.0, 5.0]), Orientation(deg=0.0))[0, 0]
    np.float64(20.0)
    """
    rooms = _rooms(x)
    theta = math.radians(orientation.deg)
    w, h = rooms[:, 2], rooms[:, 3]
    area = w * h
    lo = np.minimum(rooms[:, 0], rooms[:, 0] + w).min()
    hi = np.maximum(rooms[:, 0], rooms[:, 0] + w).max()
    bottom = np.minimum(rooms[:, 1], rooms[:, 1] + h).min()
    top = np.maximum(rooms[:, 1], rooms[:, 1] + h).max()
    cx, cy = rooms[:, 0] + w / 2.0, rooms[:, 1] + h / 2.0
    edge = np.minimum.reduce([cx - lo, hi - cx, cy - bottom, top - cy])
    n = rooms.shape[0]
    geometry = np.column_stack([area, np.log1p(np.abs(area)), np.minimum(w, h), np.maximum(w, h)])
    windows = _window_block(rooms, assign_openings(x, glazing), theta)
    plan = np.column_stack(
        [
            edge,
            np.full(n, float(n)),
            np.full(n, float(area.sum())),
            np.full(n, math.cos(theta)),
            np.full(n, math.sin(theta)),
        ]
    )
    return np.hstack([geometry, windows, plan])
