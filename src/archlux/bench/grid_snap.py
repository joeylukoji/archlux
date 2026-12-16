"""Grid-snapping repair: the simplest baseline of PLAN.md 6.5.

What a CAD user does by hand, made deterministic:

1. **snap** every room edge to a grid of ``step`` metres anchored on the outline's
   bottom-left corner (a load-bearing wall line within half a step wins over the grid),
   clipped to the outline's bounding box;
2. **cut along the load-bearing walls**: a room crossed by one keeps its larger side;
3. **resolve overlaps greedily**: rooms by decreasing area, each overlap is removed by
   moving one edge of the *smaller* room onto the larger one, the edge that loses the
   least area; shrinking never creates an overlap, so one pass over the pairs suffices;
4. with ``tiling=True``, **grow rooms into the gaps**: each edge moves outwards until it
   meets another room, a load-bearing wall or the outline, until nothing moves.

Nothing enforces minimum areas or widths and no step looks ahead, which is the point: it
measures what a solver buys over a greedy rule. Same signature as the injected
``legalize`` of :class:`archlux.bench.generation.Legalize`; ``repair_budget`` is
accepted and ignored.
"""

from __future__ import annotations

from dataclasses import replace

from archlux.types import Context, Plan, Wall

__all__ = ["DEFAULT_STEP_M", "grid_snap_repair"]

DEFAULT_STEP_M = 0.10
"""Grid step, in metres: the precision of a drawn plan."""

_EPS = 1e-9
_Box = list[float]  # [x0, y0, x1, y1], mutated in place while repairing
_Bounds = tuple[float, float, float, float]


def _snap(value: float, low: float, high: float, step: float, attractors: list[float]) -> float:
    """Nearest grid line (or attractor within half a step), clipped to ``[low, high]``.

    Parameters
    ----------
    value : float
        Coordinate to snap.
    low, high : float
        Outline bounds on that axis; ``low`` anchors the grid.
    step : float
        Grid step.
    attractors : list of float
        Load-bearing wall lines on that axis.

    Returns
    -------
    float
        The snapped coordinate.
    """
    for line in attractors:
        if abs(value - line) < step / 2:
            return line
    snapped = low + round((value - low) / step) * step
    return min(max(snapped, low), high)


def _wall_lines(walls: tuple[Wall, ...]) -> tuple[list[float], list[float]]:
    """Coordinates of the vertical and horizontal load-bearing walls.

    Parameters
    ----------
    walls : tuple of Wall
        Load-bearing walls (axis-aligned).

    Returns
    -------
    tuple of list of float
        ``x`` of the vertical walls, ``y`` of the horizontal ones.
    """
    xs = [w.a[0] for w in walls if w.a[0] == w.b[0]]
    ys = [w.a[1] for w in walls if w.a[1] == w.b[1]]
    return xs, ys


def _snapped_boxes(plan: Plan, bounds: _Bounds, step: float, walls: tuple[Wall, ...]) -> list[_Box]:
    """Every room snapped to the grid, at least one step wide and high.

    Parameters
    ----------
    plan : Plan
        Proposed plan.
    bounds : tuple of float
        Outline bounding box ``(x0, y0, x1, y1)``.
    step : float
        Grid step.
    walls : tuple of Wall
        Load-bearing walls.

    Returns
    -------
    list of list of float
        ``[x0, y0, x1, y1]`` per room, in plan order.
    """
    lx, ly, hx, hy = bounds
    xs, ys = _wall_lines(walls)
    boxes = []
    for r in plan.rooms:
        x0, x1 = (_snap(v, lx, hx, step, xs) for v in (r.x, r.x + r.w))
        y0, y1 = (_snap(v, ly, hy, step, ys) for v in (r.y, r.y + r.h))
        x1 = x1 if x1 > x0 + _EPS else min(x0 + step, hx)
        y1 = y1 if y1 > y0 + _EPS else min(y0 + step, hy)
        boxes.append([min(x0, x1 - step), min(y0, y1 - step), x1, y1])
    return boxes


def _overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    """Length of the overlap of two intervals (negative when apart).

    Parameters
    ----------
    a0, a1, b0, b1 : float
        Interval ends.

    Returns
    -------
    float
        ``min(a1, b1) - max(a0, b0)``.
    """
    return min(a1, b1) - max(a0, b0)


def _cut_along_walls(box: _Box, walls: tuple[Wall, ...]) -> None:
    """Keep the larger side of every load-bearing wall that crosses ``box``.

    Parameters
    ----------
    box : list of float
        Room box, shrunk in place.
    walls : tuple of Wall
        Axis-aligned load-bearing walls.
    """
    for wall in walls:
        vertical = wall.a[0] == wall.b[0]
        axis, other = (0, 1) if vertical else (1, 0)
        line = wall.a[axis]
        ends = sorted((wall.a[other], wall.b[other]))
        crossing = box[axis] + _EPS < line < box[axis + 2] - _EPS
        if crossing and _overlap(box[other], box[other + 2], *ends) > _EPS:
            if line - box[axis] >= box[axis + 2] - line:
                box[axis + 2] = line
            else:
                box[axis] = line


def _cut_overlap(keep: _Box, cut: _Box) -> None:
    """Move the edge of ``cut`` that removes its overlap with ``keep`` at least area loss.

    Parameters
    ----------
    keep : list of float
        The larger room, unchanged.
    cut : list of float
        The smaller room, shrunk in place (left alone when no edge move keeps it whole).
    """
    width, height = cut[2] - cut[0], cut[3] - cut[1]
    options = [  # (area lost, coordinate index, new value)
        ((keep[2] - cut[0]) * height, 0, keep[2]),
        ((cut[2] - keep[0]) * height, 2, keep[0]),
        ((keep[3] - cut[1]) * width, 1, keep[3]),
        ((cut[3] - keep[1]) * width, 3, keep[1]),
    ]
    whole = [o for o in options if o[0] < width * height - _EPS]
    if whole:
        _, index, value = min(whole)
        cut[index] = value


def _resolve_overlaps(boxes: list[_Box]) -> None:
    """Remove the overlaps greedily, larger rooms first.

    Parameters
    ----------
    boxes : list of list of float
        Room boxes, shrunk in place.
    """
    order = sorted(
        range(len(boxes)), key=lambda i: -(boxes[i][2] - boxes[i][0]) * (boxes[i][3] - boxes[i][1])
    )
    for rank, i in enumerate(order):
        for j in order[rank + 1 :]:
            a, b = boxes[i], boxes[j]
            if _overlap(a[0], a[2], b[0], b[2]) > _EPS and _overlap(a[1], a[3], b[1], b[3]) > _EPS:
                _cut_overlap(a, b)


def _limit(box: _Box, side: int, obstacles: list[_Box], bound: float) -> float:
    """How far edge ``side`` of ``box`` can move outwards before hitting an obstacle.

    Parameters
    ----------
    box : list of float
        Room box.
    side : int
        Coordinate index of the edge: 0 left, 1 bottom, 2 right, 3 top.
    obstacles : list of list of float
        Other rooms and the load-bearing walls (as zero-thickness boxes).
    bound : float
        The outline on that side.

    Returns
    -------
    float
        The new coordinate of the edge.
    """
    axis, other = side % 2, 1 - side % 2
    outwards = side >= 2
    limit = bound
    for ob in obstacles:
        if ob is box or _overlap(box[other], box[other + 2], ob[other], ob[other + 2]) <= _EPS:
            continue
        if outwards and ob[axis] >= box[side] - _EPS:
            limit = min(limit, ob[axis])
        elif not outwards and ob[axis + 2] <= box[side] + _EPS:
            limit = max(limit, ob[axis + 2])
    return limit


def _grow(boxes: list[_Box], walls: tuple[Wall, ...], bounds: _Bounds) -> None:
    """Push every edge outwards until it meets something, until nothing moves.

    Parameters
    ----------
    boxes : list of list of float
        Room boxes, grown in place.
    walls : tuple of Wall
        Load-bearing walls, obstacles of zero thickness.
    bounds : tuple of float
        Outline bounding box.
    """
    obstacles = boxes + [[*w.a, *w.b] if w.a <= w.b else [*w.b, *w.a] for w in walls]
    for _ in range(4 * len(boxes) + 1):
        moved = False
        for box in boxes:
            for side in range(4):
                target = _limit(box, side, obstacles, bounds[side])
                moved |= target != box[side]
                box[side] = target
        if not moved:
            return


def grid_snap_repair(
    plan: Plan,
    context: Context,
    /,
    *,
    tiling: bool = True,
    repair_budget: int = 0,
    step: float = DEFAULT_STEP_M,
) -> Plan:
    """Snap to a grid, cut along walls, resolve overlaps greedily, grow into the gaps.

    Parameters
    ----------
    plan : Plan
        Proposed plan, possibly invalid.
    context : Context
        Outline (its bounding box is used) and load-bearing walls.
    tiling : bool, optional
        Grow rooms into the gaps (default ``True``). ``False`` stops after the overlaps.
    repair_budget : int, optional
        Ignored: kept for the signature of :class:`archlux.bench.generation.Legalize`.
    step : float, optional
        Grid step in metres (default :data:`DEFAULT_STEP_M`).

    Returns
    -------
    Plan
        The repaired plan, **not certified**: check it with
        :func:`archlux.certify.verify_exactly`. Minimum areas and widths are not enforced.
    """
    del repair_budget
    points = context.outline or plan.outline
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    bounds = (min(xs), min(ys), max(xs), max(ys))
    walls = context.structure.load_bearing_walls
    boxes = _snapped_boxes(plan, bounds, step, walls)
    for box in boxes:
        _cut_along_walls(box, walls)
    _resolve_overlaps(boxes)
    if tiling:
        _grow(boxes, walls, bounds)
    rooms = tuple(
        replace(r, x=b[0], y=b[1], w=b[2] - b[0], h=b[3] - b[1])
        for r, b in zip(plan.rooms, boxes, strict=True)
    )
    return replace(plan, rooms=rooms, certificate=None)
