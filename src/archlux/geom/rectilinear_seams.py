"""Width and contact floors of the rectangles of a fused rectilinear room.

A decomposition cuts an L- or T-shaped room into rectangles joined by seams. The
regulatory minimum width is a property of the room, not of those rectangles: a drawn
wall jog may leave an arm narrower than the floor, and a seam may be shorter than it.
This module relaxes both floors to what the room as drawn already has, so that a
sound drawn room never becomes infeasible.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from archlux.geom.polytope import Polytope
    from archlux.geom.rectilinear import RectilinearRoom

__all__ = ["MERGE_RIGHT", "MERGE_TOP", "member_bounds", "seam_floor"]

MERGE_RIGHT = "partage_bord_droit"
"""The right edge of rectangle ``i`` coincides with the left edge of ``j``."""

MERGE_TOP = "partage_bord_haut"
"""The top edge of rectangle ``i`` coincides with the bottom edge of ``j``."""


def seam_floor(room: RectilinearRoom, min_width: float) -> float:
    """Minimum contact required on the seams of a fused room.

    ``min_width``, unless the room as drawn already has a shorter seam (an L whose arm
    meets the body along 0.28 m): then that drawn length. Requiring more would make a
    sound drawn room infeasible.

    Parameters
    ----------
    room : RectilinearRoom
        The fused room, its rectangles as drawn.
    min_width : float
        Regulatory minimum width, in metres.

    Returns
    -------
    float
        The contact floor, in metres.
    """
    rects = room.rectangles
    spans = []
    for i, j, kind in room.merges:
        a, b = rects[i], rects[j]
        if kind == MERGE_RIGHT:
            spans.append(min(a.y + a.h, b.y + b.h) - max(a.y, b.y))
        else:
            spans.append(min(a.x + a.w, b.x + b.w) - max(a.x, b.x))
    return min([min_width, *spans]) if spans else min_width


def member_bounds(poly: Polytope, room: RectilinearRoom) -> tuple[tuple[float, float], ...]:
    """Box bounds with the width floor of the room's rectangles relaxed to their own size.

    ``Regulation.min_width`` is a property of a room, not of the rectangles a
    decomposition cuts it into. An L whose arm is 0.55 m deep (a wall jog of the
    outline) is a sound room, but bounding that arm by a 0.60 m floor makes the plan
    infeasible. Each rectangle of a fused room keeps as floor the smaller of the
    regulatory width and its own drawn side; the seams keep the minimum contact.

    Parameters
    ----------
    poly : Polytope
        System assembled for the sub-rectangles.
    room : RectilinearRoom
        The fused room.

    Returns
    -------
    tuple of (float, float)
        The bounds, one pair per variable.
    """
    bounds = list(poly.bounds)
    for rect in room.rectangles:
        for name, side in (("w", rect.w), ("h", rect.h)):
            column = poly.index.get(f"{rect.id}.{name}")
            if column is not None:
                low, high = bounds[column]
                bounds[column] = (min(low, max(side, 0.0)), high)
    return tuple(bounds)
