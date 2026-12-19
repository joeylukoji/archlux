"""Guillotine apartments with a load-bearing wall: inputs of the repair baselines (PLAN 6.5).

The 2 x 2 corpus of :mod:`archlux.data.synthetic` has four rooms and a single relative
order worth the name: no repair method can do much better or worse than another on it.
This generator, ported from ``benchmarks/guarantees/scenarios.py`` (``wall="full"``),
draws 4 to 8 rooms by recursive guillotine cuts on a 10 cm grid:

- the outline is a rectangle of 10-16 m by 7-12 m;
- each cut splits the largest splittable room across its longer side, leaving every
  side at least :data:`MIN_SIDE_M`;
- the first cut spans the building and is declared load-bearing (a *refend*);
- every room type gets a minimum area between 70 % and 100 % of its smallest room, so
  the clean plan is valid and the constraint is tight.

:func:`jitter` then moves every coordinate of every room, the way a generator misplaces
all its walls a little, rather than one room a lot as :mod:`archlux.data.corruption`
does. Seeds go through :func:`archlux.seeds.derive` (``data`` does not import ``bench``).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from archlux.seeds import derive
from archlux.types import Context, Orientation, Plan, Regulation, Room, Structure, Wall

__all__ = ["GRID_M", "MIN_SIDE_M", "GuillotineScenario", "guillotine_scenario", "jitter"]

GRID_M = 0.10
"""Grid of the cuts, in metres."""

MIN_SIDE_M = 2.0
"""Smallest side a cut may leave."""

_TYPES = ("bedroom", "kitchen", "bathroom", "toilet", "corridor")

_Rect = tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class GuillotineScenario:
    """A valid plan and the context it is valid under.

    Attributes
    ----------
    name : str
        ``g{seed}-{index:04d}``.
    plan : Plan
        The clean plan (an exact tiling of its outline).
    context : Context
        Load-bearing wall on the first cut, minimum areas, minimum width 1 m.
    """

    name: str
    plan: Plan
    context: Context


def _cut(rng: np.random.Generator, rect: _Rect) -> tuple[_Rect, _Rect, tuple[float, ...]]:
    """Split ``rect`` across its longer side at a random grid position.

    Parameters
    ----------
    rng : numpy.random.Generator
        Random stream.
    rect : tuple of float
        ``(x, y, w, h)`` of the room to split.

    Returns
    -------
    tuple
        The two halves and the cut segment ``(xa, ya, xb, yb)``.
    """
    x, y, w, h = rect
    span = max(w, h)
    steps = round((span - 2 * MIN_SIDE_M) / GRID_M)
    offset = MIN_SIDE_M + GRID_M * int(rng.integers(0, steps + 1))
    if w >= h:
        return (x, y, offset, h), (x + offset, y, w - offset, h), (x + offset, y, x + offset, y + h)
    return (x, y, w, offset), (x, y + offset, w, h - offset), (x, y + offset, x + w, y + offset)


def _rectangles(
    rng: np.random.Generator, width: float, height: float
) -> tuple[list[_Rect], tuple[float, ...]]:
    """Cut the outline into 4 to 8 rooms; return them and the first cut.

    Parameters
    ----------
    rng : numpy.random.Generator
        Random stream.
    width, height : float
        Outline size.

    Returns
    -------
    tuple
        The rooms ``(x, y, w, h)`` and the first cut, which spans the building.
    """
    target = int(rng.integers(4, 9))
    rects: list[_Rect] = [(0.0, 0.0, width, height)]
    first: tuple[float, ...] = ()
    while len(rects) < target:
        splittable = [r for r in rects if max(r[2], r[3]) >= 2 * MIN_SIDE_M]
        if not splittable:
            break
        largest = max(splittable, key=lambda r: r[2] * r[3])
        rects.remove(largest)
        a, b, segment = _cut(rng, largest)
        rects += [a, b]
        first = first or segment
    return rects, first


def guillotine_scenario(*, seed: int, index: int) -> GuillotineScenario:
    """Scenario number ``index`` of the series defined by ``seed``.

    Parameters
    ----------
    seed : int
        Root seed. Mandatory.
    index : int
        Rank of the scenario in the series.

    Returns
    -------
    GuillotineScenario
        A valid plan of 4 to 8 rooms and its context.
    """
    rng = np.random.default_rng(derive(seed, f"guillotine:{index}"))
    width = GRID_M * int(rng.integers(100, 161))
    height = GRID_M * int(rng.integers(70, 121))
    rects, (xa, ya, xb, yb) = _rectangles(rng, width, height)
    kinds = ["living_room", *(str(rng.choice(_TYPES)) for _ in rects[1:])]
    rooms = tuple(
        Room(id=f"r{i}", type=kind, x=round(x, 2), y=round(y, 2), w=round(w, 2), h=round(h, 2))
        for i, (kind, (x, y, w, h)) in enumerate(zip(kinds, rects, strict=True))
    )
    ends = ((round(xa, 2), round(ya, 2)), (round(xb, 2), round(yb, 2)))
    wall = Wall(id="refend", a=ends[0], b=ends[1], load_bearing=True)
    smallest: dict[str, float] = {}
    for room in rooms:
        smallest[room.type] = min(smallest.get(room.type, float("inf")), room.w * room.h)
    ratio = float(rng.uniform(0.7, 1.0))
    outline = ((0.0, 0.0), (width, 0.0), (width, height), (0.0, height))
    minima = tuple(sorted((k, round(ratio * a, 4)) for k, a in smallest.items()))
    context = Context(
        structure=Structure(load_bearing_walls=(wall,)),
        orientation=Orientation(deg=float(rng.uniform(0.0, 360.0))),
        outline=outline,
        regulation=Regulation(min_areas=minima, min_width=1.0),
    )
    plan = Plan(rooms=rooms, walls=(wall,), openings=(), outline=outline)
    return GuillotineScenario(name=f"g{seed}-{index:04d}", plan=plan, context=context)


def jitter(plan: Plan, *, seed: int, amplitude_m: float) -> Plan:
    """Move every ``x``, ``y``, ``w``, ``h`` of every room by up to ``amplitude_m``.

    Parameters
    ----------
    plan : Plan
        Clean plan.
    seed : int
        Seed of the noise. Mandatory.
    amplitude_m : float
        Largest move of one coordinate, in metres (uniform in ``[-a, a]``).

    Returns
    -------
    Plan
        The noisy plan: overlaps and gaps everywhere, rooms in the same order.
    """
    rng = np.random.default_rng(derive(seed, "jitter"))
    noise = rng.uniform(-amplitude_m, amplitude_m, size=(len(plan.rooms), 4))
    rooms = tuple(
        replace(r, x=r.x + dx, y=r.y + dy, w=r.w + dw, h=r.h + dh)
        for r, (dx, dy, dw, dh) in zip(plan.rooms, noise.tolist(), strict=True)
    )
    return replace(plan, rooms=rooms)
