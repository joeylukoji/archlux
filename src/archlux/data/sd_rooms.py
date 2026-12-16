"""Swiss Dwellings geometry **per room**, read without the MSD join (PLAN.md 6.3).

:func:`~archlux.data.loaders.load_msd` rebuilds legalizable plans and keeps about 22 % of
the apartments: right for the legalization benches, too lossy for the 6.3
preregistration, which needs at least 11,919 test rooms. This reader keeps every room
that has a polygon, at the price of an approximation the surrogate can live with:

- the apartment is straightened by the dominant direction of its room edges (period
  90 degrees), and that angle becomes its :class:`~archlux.types.Orientation`;
- each room becomes **one** rectangle: centred on its straightened bounding box, with the
  box's aspect ratio, scaled to the polygon's exact area. Floor area is therefore exact,
  the shape is not (an L-shaped room is a rectangle here);
- each window becomes a full-width :class:`~archlux.types.Opening` (``s = 0.5``,
  ``relative_width = 1``) on its own segment, the long axis of its straightened polygon.
  The openings stay relative to a wall (`ARCHITECTURE.md` §10); the walls of
  :attr:`SDApartment.walls` are those segments, not the partitions of the plan.

The result is an input of the per-room surrogate, **not** a ``Plan`` to legalize.
"""

from __future__ import annotations

import csv
import io
import math
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from shapely import affinity, wkt
from shapely.errors import ShapelyError
from shapely.geometry import Polygon

from archlux.data._msd_geometry import _angles_and_lengths, _identifier
from archlux.data._msd_model import EXCLUDED_TYPES
from archlux.errors import InvariantViolation
from archlux.orient.circular import dominant_direction
from archlux.types import Opening, Orientation, Room, Wall

if TYPE_CHECKING:
    from collections.abc import Iterator

__all__ = ["SDApartment", "load_sd_rooms"]

_GEOMETRY_COLUMNS = ("geometry", "geom")
_EPS = 1e-9


@dataclass(frozen=True, slots=True)
class SDApartment:
    """One Swiss Dwellings apartment, one rectangle per room.

    Attributes
    ----------
    id : str
        ``apartment_id``.
    site_id : str
        ``site_id``: the splitting unit.
    area_ids : tuple of str
        Normalised ``area_id`` of each room, the join key to ``simulations.csv``.
    rooms : tuple of Room
        Straightened, area-preserving rectangles, in the order of ``area_ids``.
    walls : tuple of Wall
        One segment per window (its long axis), carrying its opening.
    openings : tuple of Opening
        Windows as full-width openings on those segments; the bench wraps both into a
        ``light.protocol.Glazing`` (``data`` does not import ``light``).
    orientation : Orientation
        Straightening angle, degrees.
    """

    id: str
    site_id: str
    area_ids: tuple[str, ...]
    rooms: tuple[Room, ...]
    walls: tuple[Wall, ...]
    openings: tuple[Opening, ...]
    orientation: Orientation

    def vector(self) -> np.ndarray:
        """Decision vector ``(x, y, w, h)`` per room.

        Returns
        -------
        numpy.ndarray
            Shape ``(4 * len(rooms),)``.
        """
        return np.array([[r.x, r.y, r.w, r.h] for r in self.rooms], dtype=float).ravel()


def _rows(path: Path) -> Iterator[dict[str, str]]:
    """Read ``geometries.csv`` from the Zenodo zip or from the bare CSV.

    Parameters
    ----------
    path
        Zip or CSV.

    Yields
    ------
    dict of str to str
        One CSV row.

    Raises
    ------
    InvariantViolation
        Missing file, or an archive without ``geometries.csv``.
    """
    if not path.is_file():
        raise InvariantViolation((f"Swiss Dwellings geometry not found: {path}",))
    if path.suffix.lower() != ".zip":
        with path.open(encoding="utf-8", errors="replace", newline="") as file:
            yield from csv.DictReader(file)
        return
    with zipfile.ZipFile(path) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith("geometries.csv")]
        if not names:
            raise InvariantViolation((f"no geometries.csv in {path}",))
        with archive.open(names[0]) as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
            yield from csv.DictReader(text)


def _geometry(row: dict[str, str]) -> str:
    """WKT of a row, whichever geometry column the file uses.

    Parameters
    ----------
    row
        CSV row.

    Returns
    -------
    str
        The WKT text, empty when absent.
    """
    for column in _GEOMETRY_COLUMNS:
        if column in row:
            return row[column] or ""
    return ""


def _group(path: Path) -> dict[str, list[tuple[str, str, str, str]]]:
    """Rooms and windows grouped by apartment.

    Parameters
    ----------
    path
        Zip or CSV.

    Returns
    -------
    dict
        ``apartment_id -> [(kind, area_id, site_id, wkt)]`` with kind ``room`` or
        ``window``, in file order.
    """
    groups: dict[str, list[tuple[str, str, str, str]]] = defaultdict(list)
    for row in _rows(path):
        kind, subtype = row.get("entity_type", ""), row.get("entity_subtype", "")
        if kind == "area" and subtype not in EXCLUDED_TYPES:
            role = "room"
        elif kind == "opening" and subtype == "WINDOW":
            role = "window"
        else:
            continue
        groups[row["apartment_id"]].append(
            (role, _identifier(row.get("area_id", "")), row.get("site_id", ""), _geometry(row))
        )
    return groups


def _polygon(text: str) -> Polygon | None:
    """Parse a WKT polygon.

    Parameters
    ----------
    text
        WKT.

    Returns
    -------
    Polygon or None
        ``None`` when unreadable, empty, or not a polygon.
    """
    try:
        shape = wkt.loads(text)
    except (ShapelyError, TypeError, ValueError):
        return None
    return shape if isinstance(shape, Polygon) and not shape.is_empty else None


def _rectangle(index: int, shape: Polygon) -> Room | None:
    """Area-preserving rectangle of a straightened room polygon.

    Parameters
    ----------
    index
        Rank of the room, for its identifier.
    shape
        Straightened polygon.

    Returns
    -------
    Room or None
        ``None`` for a degenerate polygon.
    """
    minx, miny, maxx, maxy = shape.bounds
    bw, bh = maxx - minx, maxy - miny
    if bw <= _EPS or bh <= _EPS or shape.area <= _EPS:
        return None
    k = math.sqrt(shape.area / (bw * bh))
    w, h = bw * k, bh * k
    cx, cy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
    return Room(id=f"r{index:03d}", type="room", x=cx - w / 2.0, y=cy - h / 2.0, w=w, h=h)


def _window(index: int, shape: Polygon) -> tuple[Wall, Opening] | None:
    """Full-width opening on the long axis of a straightened window polygon.

    Parameters
    ----------
    index
        Rank of the window, for its identifiers.
    shape
        Straightened polygon.

    Returns
    -------
    tuple of (Wall, Opening) or None
        ``None`` for a degenerate polygon.
    """
    corners = list(shape.minimum_rotated_rectangle.exterior.coords)[:-1]
    if len(corners) != 4:
        return None
    sides = [(corners[i], corners[(i + 1) % 4]) for i in range(4)]
    a, b = max(sides, key=lambda s: math.dist(*s))
    length = math.dist(a, b)
    if length <= _EPS:
        return None
    c = shape.centroid
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    half = length / 2.0
    wall = Wall(
        id=f"window{index:03d}",
        a=(c.x - ux * half, c.y - uy * half),
        b=(c.x + ux * half, c.y + uy * half),
    )
    return wall, Opening(id=f"o{index:03d}", wall_id=wall.id, s=0.5, relative_width=1.0)


def _windows(entities: list[tuple[str, str, str, str]], theta: float) -> list[tuple[Wall, Opening]]:
    """Straightened windows of one apartment.

    Parameters
    ----------
    entities
        Output of :func:`_group` for this apartment.
    theta
        Straightening angle, degrees.

    Returns
    -------
    list of tuple of (Wall, Opening)
        One pair per readable, non-degenerate window.
    """
    pairs = []
    for k, (kind, _, _, text) in enumerate(entities):
        shape = _polygon(text) if kind == "window" else None
        pair = _window(k, affinity.rotate(shape, -theta, origin=(0.0, 0.0))) if shape else None
        if pair is not None:
            pairs.append(pair)
    return pairs


def _room_polygons(entities: list[tuple[str, str, str, str]]) -> list[tuple[str, str, Polygon]]:
    """Readable room polygons of one apartment.

    Parameters
    ----------
    entities
        Output of :func:`_group` for this apartment.

    Returns
    -------
    list of tuple of (str, str, Polygon)
        ``(area_id, site_id, polygon)``.
    """
    rooms = []
    for kind, area, site, text in entities:
        shape = _polygon(text) if kind == "room" else None
        if shape is not None:
            rooms.append((area, site, shape))
    return rooms


def _straightened_rooms(
    entities: list[tuple[str, str, str, str]],
) -> tuple[float, str, list[tuple[str, Room]]] | None:
    """Straightening angle, site and area-preserving rectangles of one apartment.

    Parameters
    ----------
    entities
        Output of :func:`_group` for this apartment.

    Returns
    -------
    tuple or None
        ``(theta, site_id, [(area_id, Room)])``; ``None`` without a usable room or
        direction.
    """
    rooms = _room_polygons(entities)
    if not rooms:
        return None
    angles, lengths = _angles_and_lengths([p for _, _, p in rooms])
    try:
        theta = dominant_direction(angles, lengths, period=90.0)
    except InvariantViolation:
        return None
    kept = []
    for k, (area, _, shape) in enumerate(rooms):
        room = _rectangle(k, affinity.rotate(shape, -theta, origin=(0.0, 0.0)))
        if room is not None:
            kept.append((area, room))
    return (theta, _identifier(rooms[0][1]), kept) if kept else None


def _convert(apartment_id: str, entities: list[tuple[str, str, str, str]]) -> SDApartment | None:
    """Straighten one apartment into rectangles and openings.

    Parameters
    ----------
    apartment_id
        Identifier.
    entities
        Output of :func:`_group` for this apartment.

    Returns
    -------
    SDApartment or None
        ``None`` when no room polygon is readable or no direction can be estimated.
    """
    straightened = _straightened_rooms(entities)
    if straightened is None:
        return None
    theta, site, kept = straightened
    windows = _windows(entities, theta)
    return SDApartment(
        id=apartment_id,
        site_id=site,
        area_ids=tuple(a for a, _ in kept),
        rooms=tuple(r for _, r in kept),
        walls=tuple(w for w, _ in windows),
        openings=tuple(o for _, o in windows),
        orientation=Orientation(deg=theta),
    )


def load_sd_rooms(path: Path | str, *, limit: int | None = None) -> Iterator[SDApartment]:
    """Read Swiss Dwellings ``geometries.csv`` into per-room apartments.

    Parameters
    ----------
    path : Path or str
        ``swiss-dwellings-v3.0.0.zip`` as downloaded from Zenodo, or the extracted
        ``geometries.csv``. Columns used: ``apartment_id``, ``site_id``, ``area_id``,
        ``entity_type``, ``entity_subtype`` and ``geometry`` (or ``geom``), WKT in metres.
    limit : int or None, optional
        Stop after this many apartments.

    Yields
    ------
    SDApartment
        Apartments with at least one readable room, in file order. Rooms of
        :data:`~archlux.data.loaders.EXCLUDED_TYPES` are left out.

    Raises
    ------
    InvariantViolation
        Missing file, or an archive without ``geometries.csv``.
    """
    count = 0
    for apartment_id, entities in _group(Path(path)).items():
        if limit is not None and count >= limit:
            return
        apartment = _convert(apartment_id, entities)
        if apartment is not None:
            count += 1
            yield apartment
