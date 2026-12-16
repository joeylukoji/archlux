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

from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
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
    "office": (
        [3.4, 1.0, 1.2, 1.9, 2.8, 5.0],
        [3.3, 1.2, 3.0, 3.2, 1.6],
        [
            "UUDQOL",
            "RRDWLL",
            "AADSLL",
            "BBDNNL",
            "...PPT",
        ],
    ),
    "compact": (
        [3.1, 1.0, 2.0, 6.0],
        [3.0, 1.6, 3.2, 1.8],
        [
            "ADSL",
            "DDWL",
            "BDNL",
            "..PT",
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
    wall: LineString | None = None  # the whole wall the door is set in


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


def generate(template: str, seed: int, edit=None) -> House:
    """House ``seed`` of a template; ``edit(house, rng)``, if given, reshapes its rooms
    (a drafting defect) before walls, doors and windows are set."""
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
    if edit is not None:
        edit(house, rng)
    return furnish(house, rng)


def furnish(house: House, rng) -> House:
    """Walls, net areas, doors and windows of a house whose rooms are set."""
    house.walls = _walls(house)
    for room in house.rooms:
        room.net_area = net_area(room.poly, house.walls)
    doors = _untangle(_doors(house, rng), house)
    house.openings = doors + _windows(house, rng, doors)
    return house


OUTLINE = 0.025  # half the dark outline stroke of a wall, and its anti-aliased rim


def net_area(poly: Polygon, walls) -> float:
    """Floor area of a room as a builder declares it: up to the drawn face of each wall."""
    return round(poly.difference(walls.buffer(OUTLINE, join_style=2)).area, 2)


def shared(a: Polygon, b: Polygon):
    """Shared boundary of two rooms, as one line or None."""
    inter = a.boundary.intersection(b.boundary)
    lines = [
        g for g in getattr(inter, "geoms", [inter]) if g.geom_type == "LineString" and g.length > 0
    ]
    if not lines:
        return None
    merged = linemerge(MultiLineString(lines)) if len(lines) > 1 else lines[0]
    parts = getattr(merged, "geoms", [merged])
    return max((s for g in parts if not g.is_empty for s in _straight(g)), key=lambda g: g.length)


def _straight(line: LineString) -> list[LineString]:
    """The straight runs of a polyline: a door is never set across a wall corner."""
    runs, run = [], [line.coords[0]]
    for a, b in zip(line.coords[1:], line.coords[2:], strict=False):
        run.append(a)
        if not _collinear(run[0], a, b):
            runs.append(LineString(run))
            run = [a]
    run.append(line.coords[-1])
    return [*runs, LineString(run)]


def _collinear(a, b, c) -> bool:
    return abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) < 1e-6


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
SWING_GAP = 0.06  # two door swings never touch on a builder's plan


def _door_on(edge: LineString, width: float, rng, *, kind="door", into=""):
    if edge.length < width + 0.3:
        width = max(0.6, edge.length - 0.3)
    start = min(0.15 + rng.uniform(0, 0.2), edge.length - width - 0.1)
    start = max(start, 0.05)
    return Opening(kind, _piece(edge, start, width), into, rng.random() < 0.5, edge)


def _piece(edge: LineString, start: float, width: float) -> LineString:
    return LineString(
        [edge.interpolate(start).coords[0], edge.interpolate(start + width).coords[0]]
    )


def swing(op: Opening, rooms: dict) -> tuple:
    """(hinge, leaf end, far jamb) of a door, the leaf open into ``op.into``."""
    (x0, y0), (x1, y1) = op.edge.coords[0], op.edge.coords[-1]
    width = op.edge.length
    nx, ny = -(y1 - y0) / width, (x1 - x0) / width
    into = rooms.get(op.into)
    mid = op.edge.interpolate(0.5, normalized=True)
    if into is not None and not into.poly.contains(Point(mid.x + nx * 0.3, mid.y + ny * 0.3)):
        nx, ny = -nx, -ny
    hinge, far = ((x0, y0), (x1, y1)) if op.hinge_at_start else ((x1, y1), (x0, y0))
    return hinge, (hinge[0] + nx * width, hinge[1] + ny * width), far


def swing_area(op: Opening, rooms: dict) -> Polygon:
    """Floor swept by a door leaf: a quarter disc about the hinge."""
    hinge, leaf, far = swing(op, rooms)
    corner = (leaf[0] + far[0] - hinge[0], leaf[1] + far[1] - hinge[1])
    square = Polygon([hinge, far, corner, leaf])
    return Point(hinge).buffer(op.edge.length, 32).intersection(square)


def _untangle(doors: list, house: House) -> list:
    """Move or turn a door whose leaf would hit another one: a builder never draws that."""
    rooms = {r.id: r for r in house.rooms}

    def clear(op, others):
        area = swing_area(op, rooms).buffer(SWING_GAP)
        return not any(area.intersects(swing_area(o, rooms)) for o in others)

    placed = []
    for op in doors:
        if op.kind not in ("door", "entry"):
            placed.append(op)
            continue
        swung = [o for o in placed if o.kind in ("door", "entry")]
        choice = next((c for c in _variants(op) if clear(c, swung)), None)
        if choice is None:  # move the door it hits as well
            for k, old in enumerate(placed):
                if old.kind not in ("door", "entry") or clear(op, [old]):
                    continue
                rest = [o for o in swung if o is not old]
                pair = next(
                    (
                        (a, b)
                        for a in _variants(old)
                        if clear(a, rest)
                        for b in _variants(op)
                        if clear(b, [*rest, a])
                    ),
                    None,
                )
                if pair:
                    placed[k], choice = pair
                    break
        placed.append(choice or op)
    return placed


def _variants(op: Opening):
    """The door as drawn, then slid to the other end or the middle of its wall; each way
    with the hinge on either side."""
    edges = [op.edge]
    if op.wall is not None:
        start = op.wall.project(Point(op.edge.coords[0]))
        end = op.wall.project(Point(op.edge.coords[-1]))
        width = abs(end - start)
        free = op.wall.length - width
        edges += [_piece(op.wall, free - min(start, end), width), _piece(op.wall, free / 2, width)]
    for edge in edges:
        yield Opening(op.kind, edge, op.into, op.hinge_at_start, op.wall)
        yield Opening(op.kind, edge, op.into, not op.hinge_at_start, op.wall)


def _doors(house: House, rng):
    out = []
    rooms = {r.id: r for r in house.interior}
    for room in house.interior:
        if room.type in CIRCULATION or room.label == "Gaine technique":  # a duct is closed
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


def _windows(house: House, rng, doors):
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
            window = _window_on(e, width, doors, rng)
            if window is not None:
                out.append(window)
    return out


def _window_on(edge: LineString, width: float, doors, rng):
    """A window on ``edge``, clear of the doors set in the same wall, or None."""
    taken = [
        (edge.project(Point(d.edge.coords[0])), edge.project(Point(d.edge.coords[-1])))
        for d in doors
        if d.edge.distance(edge) < 0.01 and d.edge.length > 0
    ]
    taken = [(min(a, b) - 0.3, max(a, b) + 0.3) for a, b in taken]
    for w in (width, 1.2, 0.6):
        if w > edge.length - 0.4:
            continue
        mid = edge.length / 2 + rng.uniform(-0.2, 0.2) * (edge.length - w) / 2
        for centre in (mid, 0.2 + w / 2, edge.length - 0.2 - w / 2):
            lo, hi = centre - w / 2, centre + w / 2
            if all(hi <= a or lo >= b for a, b in taken):
                a, b = edge.interpolate(lo), edge.interpolate(hi)
                return Opening("window", LineString([a.coords[0], b.coords[0]]))
    return None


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
