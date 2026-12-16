"""Realistic drafting defects, injected in generated houses for archlux to correct.

A defect moves one wall of a rectangular room into it, the neighbour beyond taking the
strip, until the room falls under the minimum area of
:func:`archlux.data.plan_labels.french_house_regulation`: an 8.4 m² bedroom, a 2.6 m²
bathroom, a 5.3 m² office, a 0.94 m² WC: the slip a draughtsman makes when a partition is
shifted to enlarge the room next door. The drawn plan (labels included) shows the
defect; archlux must find it and move the wall back.
"""

from __future__ import annotations

from dataclasses import dataclass

import housegen
from shapely.geometry import LineString, box

from archlux.data.plan_labels import french_house_regulation

MIN_AREA = dict(french_house_regulation().min_areas)
MAX_SHIFT_M = 2.5  # the widest strip moved from the room to its neighbour
UNDER = 0.95  # the defect leaves the room at most this fraction of its minimum
WET = ("wc", "bathroom")


@dataclass(frozen=True)
class Defect:
    kind: str  # room type made too small
    ratio: float  # the axis area aimed at, as a fraction of the minimum
    keep: float  # the narrowest the room may be left, in metres: it must still look real

    @property
    def name(self) -> str:
        return f"small_{self.kind}"


DEFECTS = {
    d.name: d
    for d in (
        Defect("bedroom", 0.92, 2.4),
        Defect("bathroom", 0.86, 1.2),
        Defect("office", 0.88, 1.8),
        Defect("wc", 0.85, 0.8),
        Defect("garage", 0.9, 2.3),
    )
}


def _sides(poly):
    x0, y0, x1, y1 = poly.bounds
    yield "x0", LineString([(x0, y0), (x0, y1)]), x1 - x0
    yield "x1", LineString([(x1, y0), (x1, y1)]), x1 - x0
    yield "y0", LineString([(x0, y0), (x1, y0)]), y1 - y0
    yield "y1", LineString([(x0, y1), (x1, y1)]), y1 - y0


def _strip(poly, side: str, depth: float):
    x0, y0, x1, y1 = poly.bounds
    return {
        "x0": box(x0, y0, x0 + depth, y1),
        "x1": box(x1 - depth, y0, x1, y1),
        "y0": box(x0, y0, x1, y0 + depth),
        "y1": box(x0, y1 - depth, x1, y1),
    }[side]


def _moves(house, defect: Defect):
    """Every (room, shares) that makes the defect and leaves a believable room."""
    floor = MIN_AREA[defect.kind]
    for room in house.interior:
        poly = room.poly
        if room.type != defect.kind or abs(poly.area - poly.envelope.area) > 1e-6:
            continue
        for side, line, across in _sides(poly):
            left = max(defect.keep, defect.ratio * floor / line.length)
            depth = across - left
            if left * line.length > UNDER * floor or not 0.15 <= depth <= MAX_SHIFT_M:
                continue
            shares = _shares(house, room, line, _strip(poly, side, depth))
            if shares:
                yield room, shares


def _shares(house, room, line, strip):
    """(neighbour, piece of the strip) for the rooms along ``line``; None unless they
    cover it whole (an exterior wall cannot move)."""
    x0, y0, x1, y1 = strip.bounds
    along_x = line.coords[0][1] == line.coords[-1][1]
    out, covered = [], 0.0
    for other in house.interior:
        common = other.poly.boundary.intersection(line)
        if other is room or common.length < 1e-6:
            continue
        if other.type in WET:
            return None  # a WC or bathroom is never the room a partition is moved for
        a, b, c, d = common.bounds
        out.append((other, strip.intersection(box(a, y0, c, y1) if along_x else box(x0, b, x1, d))))
        covered += common.length
    return out if abs(covered - line.length) < 1e-6 else None


def inject(names: tuple[str, ...]):
    """An ``edit`` for :func:`housegen.generate` making each named defect once.

    The house records what was done in ``house.defects`` as ``(defect, room id)``; a
    defect that has no plausible wall to move in this house is skipped.
    """

    def edit(house, rng):
        house.defects = []
        for name in names:
            moves = list(_moves(house, DEFECTS[name]))
            if not moves:
                continue
            room, shares = moves[rng.randrange(len(moves))]
            for other, piece in shares:
                room.poly = room.poly.difference(piece)
                other.poly = other.poly.union(piece)
            house.defects.append((name, room.id))

    return edit


def generate(template: str, seed: int, names: tuple[str, ...] = ()) -> housegen.House:
    """A house of ``housegen`` with the named defects; its name tells them."""
    house = housegen.generate(template, seed, inject(names) if names else None)
    if not names:
        house.defects = []
    tag = "+".join(n.removeprefix("small_") for n, _ in house.defects) or "clean"
    house.name = f"{house.name}_{tag}"
    return house
