"""Local width of a union of axis-aligned rectangles, in exact arithmetic.

Why a whole-room width
----------------------
A fused room is a union of rectangles glued by seams. Checking each rectangle
against ``Regulation.min_width`` is too strict (a 0.35 m strip glued along its length
to a 0.40 m strip makes a 0.75 m room) and checking only the seams is too lax: a piece
that runs past the end of its neighbour leaves a notch as thin as the piece. Measured on
DiffPlanner's outputs: an L-shaped living room certified with a 0.35 m jog.

The width used here is the morphological one: a point of the room is as wide as the
largest axis-aligned square inside the room that contains it, and the room is as wide
as its narrowest point. A room is at least ``w`` wide exactly when its opening by a
``w`` square is the room itself.

Exact computation
-----------------
Every square inside a rectilinear polygon lies in a maximal inner rectangle, and the
edges of a maximal inner rectangle lie on the coordinates of the polygon's edges. On
the grid of those coordinates, the width of a cell is therefore the largest short side
among the grid-aligned inner rectangles that contain it. The search enumerates column
ranges, keeps the runs of rows inside the union over the whole range, and is exact
over :class:`fractions.Fraction`.
"""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction
from typing import TypeVar

__all__ = ["local_width"]

Box = tuple[Fraction, Fraction, Fraction, Fraction]
_T = TypeVar("_T")


def local_width(rects: Sequence[Box], tolerance: Fraction = Fraction(0)) -> Fraction:
    """Width of the narrowest point of a union of rectangles.

    Parameters
    ----------
    rects : sequence of (Fraction, Fraction, Fraction, Fraction)
        Rectangles ``(x0, y0, x1, y1)`` with ``x0 < x1`` and ``y0 < y1``. They may touch
        or overlap.
    tolerance : Fraction, optional
        Coordinates of one axis closer than this are identified first, so that two
        pieces meeting up to a float rounding leave no sliver between them.

    Returns
    -------
    Fraction
        The largest ``w`` such that every point of the union lies in a ``w`` square
        inside the union; 0 for an empty union.

    Examples
    --------
    >>> from fractions import Fraction as F
    >>> local_width([(F(0), F(0), F(3), F(2))])
    Fraction(2, 1)
    """
    if not rects:
        return Fraction(0)
    rects = _identified(rects, tolerance)
    xs, ys, inside = _grid(rects)
    best = [[Fraction(0)] * (len(ys) - 1) for _ in range(len(xs) - 1)]
    for i in range(len(xs) - 1):
        rows = list(inside[i])
        for j in range(i, len(xs) - 1):
            rows = [a and b for a, b in zip(rows, inside[j], strict=True)]
            _mark_runs(rows, xs[j + 1] - xs[i], ys, best, range(i, j + 1))
    cells = zip(_flat(best), _flat(inside), strict=True)
    return min(value for value, kept in cells if kept)


def _flat(table: list[list[_T]]) -> list[_T]:
    """Concatenate the columns of a grid table.

    Parameters
    ----------
    table : list of list
        Values per column, then per row.

    Returns
    -------
    list
        The values, column after column.
    """
    return [value for column in table for value in column]


def _grid(rects: Sequence[Box]) -> tuple[list[Fraction], list[Fraction], list[list[bool]]]:
    """Grid of the rectangles' coordinates and which of its cells lie in the union.

    Parameters
    ----------
    rects : sequence of (Fraction, Fraction, Fraction, Fraction)
        The rectangles.

    Returns
    -------
    tuple
        ``(xs, ys, inside)``, ``inside[i][j]`` for the cell of column ``i`` and row ``j``.
    """
    xs = sorted({v for r in rects for v in (r[0], r[2])})
    ys = sorted({v for r in rects for v in (r[1], r[3])})
    inside = [
        [_covered(rects, xs, ys, i, j) for j in range(len(ys) - 1)] for i in range(len(xs) - 1)
    ]
    return xs, ys, inside


def _identified(rects: Sequence[Box], tolerance: Fraction) -> list[Box]:
    """Rectangles with each axis's coordinates closer than ``tolerance`` made equal.

    Parameters
    ----------
    rects : sequence of (Fraction, Fraction, Fraction, Fraction)
        The rectangles.
    tolerance : Fraction
        Identification distance; consecutive coordinates chain.

    Returns
    -------
    list of (Fraction, Fraction, Fraction, Fraction)
        The rectangles, every coordinate replaced by the smallest of its cluster.
    """
    maps = []
    for axis in (0, 1):
        values = sorted({v for r in rects for v in (r[axis], r[axis + 2])})
        mapping, anchor, last = {}, values[0], values[0]
        for v in values:
            if v - last > tolerance:
                anchor = v
            mapping[v], last = anchor, v
        maps.append(mapping)
    mx, my = maps
    return [(mx[r[0]], my[r[1]], mx[r[2]], my[r[3]]) for r in rects]


def _covered(rects: Sequence[Box], xs: list[Fraction], ys: list[Fraction], i: int, j: int) -> bool:
    """Whether grid cell ``(i, j)`` lies in the union (tested at its centre).

    Parameters
    ----------
    rects : sequence of (Fraction, Fraction, Fraction, Fraction)
        The rectangles.
    xs, ys : list of Fraction
        Grid coordinates.
    i, j : int
        Column and row of the cell.

    Returns
    -------
    bool
        True if a rectangle contains the cell.
    """
    cx, cy = (xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2
    return any(r[0] <= cx <= r[2] and r[1] <= cy <= r[3] for r in rects)


def _mark_runs(
    rows: list[bool], span: Fraction, ys: list[Fraction], best: list[list[Fraction]], cols: range
) -> None:
    """Credit every cell of each maximal run of inner rows with the run's short side.

    Parameters
    ----------
    rows : list of bool
        Rows inside the union over every column of ``cols``.
    span : Fraction
        Width of the column range.
    ys : list of Fraction
        Row coordinates.
    best : list of list of Fraction
        Width found so far per cell, updated in place.
    cols : range
        The column range.
    """
    start = None
    for k, ok in enumerate([*rows, False]):
        if ok and start is None:
            start = k
        elif not ok and start is not None:
            side = min(span, ys[k] - ys[start])
            for i in cols:
                for j in range(start, k):
                    if side > best[i][j]:
                        best[i][j] = side
            start = None
