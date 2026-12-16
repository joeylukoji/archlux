"""Realistic French single-storey houses ("plain-pied" builder plans), with exact ground truth.

Each template is a grid: column widths and row heights in metres (top to bottom, y axis
down as on paper) and one letter per cell naming the room that owns it. A variant
jitters every width and height by up to 8 % and may mirror the plan; rooms, doors,
windows and fixtures follow from the grid by fixed rules, so the ground truth is exact.

Template ``user`` is the user's house (``plans/user_house.webp``) transcribed on wall
axes; the five others are typical catalogue houses written for this lab.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from shapely.geometry import LineString, MultiLineString, Polygon, box
from shapely.ops import linemerge, polylabel, unary_union

# letter -> (label, archlux type, exterior)
LEGEND = {
    "A": ("Chambre", "bedroom", False),
    "B": ("Chambre", "bedroom", False),
    "C": ("Chambre", "bedroom", False),
    "E": ("Chambre", "bedroom", False),
    "U": ("Suite parentale", "bedroom", False),
    "S": ("SDB", "bathroom", False),
    "Q": ("SDE", "bathroom", False),
    "W": ("WC", "wc", False),
    "D": ("Dgt", "hallway", False),
    "N": ("Entrée", "hallway", False),
    "L": ("Cuisine / Salon / Séjour", "living_kitchen", False),
    "G": ("Garage", "garage", False),
    "K": ("Cellier", "storage", False),
    "Y": ("Buanderie", "storage", False),
    "R": ("Dressing", "storage", False),
    "H": ("Gaine technique", "storage", False),
    "O": ("Bureau", "office", False),
    "P": ("Porche", "porch", True),
    "T": ("Terrasse couverte", "terrace", True),
}

TEMPLATES = {
    "user": (
        [3.32, 0.92, 0.19, 0.8, 0.19, 2.56, 0.14, 2.95, 0.7, 0.91, 0.37, 2.75],
        [3.4, 0.42, 1.28, 2.22, 0.94, 0.43, 0.18, 0.94, 0.5, 2.15, 1.28],
        [
            "....GGGGGGG.",
            "....GGGGGGGP",
            "....GGGKHNNP",
            "AAAWWLLLLLLL",
            "AAADDLLLLLLL",
            "SAADDLLLLLLL",
            "SAADDLLLLLTT",
            "SDDDDLLLLLTT",
            "SDCCCCLLLLTT",
            "BBCCCCLLLLTT",
            "BBCCCC......",
        ],
    ),
    "rectangle": (
        [3.5, 1.1, 1.1, 1.8, 2.4, 3.6, 3.0],
        [3.0, 2.0, 3.2, 2.8],
        [
            "ADSSLLG",
            "ADWRLLG",
            "BDCCLLY",
            ".....TT",
        ],
    ),
    "l_shape": (
        [3.4, 1.1, 3.3, 4.6, 3.6],
        [3.5, 2.4, 1.3, 4.2],
        [
            "ADBTT",
            "SDWTT",
            "NDDLL",
            "LLLLL",
        ],
    ),
    "suite": (
        [3.8, 2.2, 1.1, 3.2, 4.6, 5.8],
        [3.4, 1.4, 1.2, 3.4],
        [
            "UUDALG",
            "QRDWLG",
            "DDDDLG",
            "BSCCLT",
        ],
    ),
    "small": (
        [1.6, 3.3, 1.0, 1.4, 1.4, 5.6],
        [2.8, 1.9, 3.3, 1.8],
        [
            ".ADSSL",
            "PNDWKL",
            ".BDCCL",
            "....TT",
        ],
    ),
    "garage_front": (
        [3.4, 1.1, 2.9, 3.0, 4.8, 3.2],
        [5.6, 1.4, 3.2, 3.4],
        [
            "..GGP.",
            "ADKLNL",
            "ADDLLL",
            "BDSCLT",
        ],
    ),
}

INTERIOR_WALL = 0.07
GARAGE_WALL = 0.20
EXTERIOR_WALL = 0.24


@dataclass
class Room:
    id: str
    label: str
    type: str
    exterior: bool
    poly: Polygon
    net_area: float = 0.0


@dataclass
class Opening:
    kind: str  # "door", "window", "garage_door", "entry"
    edge: LineString  # the opening, on the wall axis
    into: str = ""  # room a door swings into
    hinge_at_start: bool = True


@dataclass
class House:
    name: str
    rooms: list[Room]
    openings: list[Opening] = field(default_factory=list)
    walls: object = None  # shapely geometry of all walls

    @property
    def interior(self):
        return [r for r in self.rooms if not r.exterior]

    def outline(self):
        return unary_union([r.poly for r in self.interior])


def _cells(cols, rows, grid):
    xs = [0.0]
    for w in cols:
        xs.append(round(xs[-1] + w, 3))
    ys = [0.0]
    for h in rows:
        ys.append(round(ys[-1] + h, 3))
    by_letter = {}
    for i, row in enumerate(grid):
        for j, ch in enumerate(row):
            if ch != ".":
                by_letter.setdefault(ch, []).append(box(xs[j], ys[i], xs[j + 1], ys[i + 1]))
    return {ch: unary_union(cells).buffer(0) for ch, cells in by_letter.items()}


def _jitter(values, rng):
    return [round(v * rng.uniform(0.92, 1.08), 2) if v >= 0.6 else v for v in values]


def _number_bedrooms(polys):
    """Chambre 1..n in reading order: top to bottom, then left to right."""
    order = sorted(
        (ch for ch in polys if LEGEND[ch][0] == "Chambre"),
        key=lambda ch: (round(polys[ch].centroid.y, 0), polys[ch].centroid.x),
    )
    return {ch: f"Chambre {k}" for k, ch in enumerate(order, 1)}


def generate(template: str, seed: int) -> House:
    rng = random.Random(f"{template}-{seed}")
    cols, rows, grid = TEMPLATES[template]
    if seed:
        cols, rows = _jitter(cols, rng), _jitter(rows, rng)
        if rng.random() < 0.5:
            cols, grid = cols[::-1], [r[::-1] for r in grid]
        if rng.random() < 0.5:
            rows, grid = rows[::-1], grid[::-1]
    polys = _cells(cols, rows, grid)
    names = _number_bedrooms(polys)
    rooms = []
    for ch, poly in polys.items():
        label, kind, exterior = LEGEND[ch]
        label = names.get(ch, label)
        rid = label.lower().replace(" / ", "_").replace(" ", "_").replace("é", "e")
        rooms.append(Room(rid, label, kind, exterior, poly))
    house = House(f"{template}_{seed:02d}", rooms)
    house.walls = _walls(house)
    for room in house.rooms:
        room.net_area = round(room.poly.difference(house.walls).area, 2)
    house.openings = _doors(house, rng) + _windows(house, rng)
    return house


def shared(a: Polygon, b: Polygon):
    """Shared boundary of two rooms, as one line or None."""
    inter = a.boundary.intersection(b.boundary)
    lines = [g for g in getattr(inter, "geoms", [inter]) if g.geom_type == "LineString"]
    if not lines:
        return None
    merged = linemerge(MultiLineString(lines)) if len(lines) > 1 else lines[0]
    parts = getattr(merged, "geoms", [merged])
    return max(parts, key=lambda g: g.length)


def _walls(house: House):
    outline = house.outline()
    strips = [outline.boundary.buffer(EXTERIOR_WALL / 2, cap_style=2, join_style=2)]
    rooms = house.interior
    for i, a in enumerate(rooms):
        for b in rooms[i + 1 :]:
            inter = a.poly.boundary.intersection(b.poly.boundary)
            if inter.length > 0:
                width = GARAGE_WALL if "garage" in (a.type, b.type) else INTERIOR_WALL
                strips.append(inter.buffer(width / 2, cap_style=2, join_style=2))
    return unary_union(strips)


CIRCULATION = ("hallway", "living_kitchen")


def _door_on(edge: LineString, width: float, rng, *, kind="door", into=""):
    if edge.length < width + 0.3:
        width = max(0.6, edge.length - 0.3)
    start = min(0.15 + rng.uniform(0, 0.2), edge.length - width - 0.1)
    start = max(start, 0.05)
    piece = LineString(
        [edge.interpolate(start).coords[0], edge.interpolate(start + width).coords[0]]
    )
    return Opening(kind, piece, into, rng.random() < 0.5)


def _doors(house: House, rng):
    out = []
    rooms = {r.id: r for r in house.interior}
    for room in house.interior:
        if room.type in CIRCULATION:
            continue
        best = None
        for other in house.interior:
            if other is room:
                continue
            line = shared(room.poly, other.poly)
            if line is None or line.length < 0.75:
                continue
            rank = (
                other.type == "hallway",
                other.type == "living_kitchen",
                room.type == "storage" and other.type == "garage",
                line.length,
            )
            if best is None or rank > best[0]:
                best = (rank, line, other)
        if best:
            width = 0.73 if room.type in ("wc", "storage") else 0.83
            out.append(_door_on(best[1], width, rng, into=room.id))
    # living <-> hallway / entry, if they touch
    for room in house.interior:
        if room.type == "hallway":
            line = next(
                (shared(room.poly, o.poly) for o in house.interior if o.type == "living_kitchen"),
                None,
            )
            if line is not None and line.length > 1.0 and room.poly.area > 2:
                out.append(_door_on(line, 0.83, rng, into=room.id))
    out += _exterior_openings(house, rng, rooms)
    return out


def _exterior_edges(house: House, room: Room):
    """Segments of a room's boundary on the outline, longest first."""
    edge = room.poly.boundary.intersection(house.outline().boundary)
    lines = [g for g in getattr(edge, "geoms", [edge]) if g.geom_type == "LineString"]
    if not lines:
        return []
    merged = linemerge(MultiLineString(lines)) if len(lines) > 1 else lines[0]
    segs = []
    for line in getattr(merged, "geoms", [merged]):
        coords = list(line.coords)
        segs += [LineString(coords[k : k + 2]) for k in range(len(coords) - 1)]
    return sorted(segs, key=lambda s: -s.length)


def _exterior_openings(house: House, rng, rooms):
    out = []
    for room in house.interior:
        edges = _exterior_edges(house, room)
        if room.type == "garage" and edges:
            e = edges[0]
            mid = e.length / 2
            out.append(
                Opening(
                    "garage_door",
                    LineString(
                        [e.interpolate(mid - 1.2).coords[0], e.interpolate(mid + 1.2).coords[0]]
                    ),
                )
            )
    entry = next((r for r in house.interior if r.label == "Entrée"), None)
    entry = entry or next(r for r in house.interior if r.type == "living_kitchen")
    porch = next((r for r in house.rooms if r.type == "porch"), None)
    line = shared(entry.poly, porch.poly) if porch else None
    if line is None:
        line = next(iter(_exterior_edges(house, entry)), None)
    if line is not None:
        out.append(_door_on(line, 0.95, rng, kind="entry", into=entry.id))
    return out


def _windows(house: House, rng):
    out = []
    for room in house.interior:
        edges = [e for e in _exterior_edges(house, room) if e.length > 1.4]
        if room.type in ("wc", "storage", "hallway") or not edges:
            continue
        if room.type == "living_kitchen":
            picks = [(e, min(2.4, e.length - 0.8)) for e in edges[:3]]
        elif room.type == "bathroom":
            picks = [(edges[0], 0.6)]
        elif room.type == "garage":
            picks = [(edges[-1], 0.6)] if len(edges) > 1 else []
        else:
            picks = [(edges[0], 1.2)]
        for e, width in picks:
            mid = e.length / 2 + rng.uniform(-0.2, 0.2) * (e.length - width) / 2
            a, b = e.interpolate(mid - width / 2), e.interpolate(mid + width / 2)
            out.append(Opening("window", LineString([a.coords[0], b.coords[0]])))
    return out


def label_point(poly: Polygon):
    """Point where a builder writes the label: the pole of inaccessibility."""
    return polylabel(poly, tolerance=0.05)


def ground_truth(house: House) -> dict:
    return {
        "name": house.name,
        "rooms": [
            {
                "id": r.id,
                "label": r.label,
                "type": r.type,
                "exterior": r.exterior,
                "net_area": r.net_area,
                "axis_area": round(r.poly.area, 2),
                "polygon": [
                    list(map(lambda v: round(v, 3), c)) for c in r.poly.exterior.coords[:-1]
                ],
            }
            for r in house.rooms
        ],
    }
