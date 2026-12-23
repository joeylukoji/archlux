r"""Exact decomposition of a rectilinear outline into disjoint boxes.

The exact checks of :mod:`archlux.certify.proof` need two things from the outline
:math:`C`: its area, and the area of a rectangle inside it. Both are sums over boxes once
:math:`C` is cut at the abscissa of every vertex: in each vertical strip, the horizontal
edges that span it bound, two by two from the bottom up, the parts of the strip inside
:math:`C` (even-odd rule). No rounding is involved, since a binary float is an exact
rational. A rectangle gives one box; an L, T or U shape gives a few.
"""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction
from itertools import pairwise

__all__ = ["OutlineBox", "exact_vertices", "is_rectilinear", "outline_boxes"]

OutlineBox = tuple[Fraction, Fraction, Fraction, Fraction]
"""One box of the decomposition, ``(x0, x1, y0, y1)``."""


def is_rectilinear(outline: Sequence[tuple[float, float]]) -> bool:
    """Whether every edge is exactly horizontal or vertical.

    Parameters
    ----------
    outline
        Vertices of the outline, in order; the last edge closes it.

    Returns
    -------
    bool
        ``True`` when consecutive vertices share an abscissa or an ordinate.
    """
    closed = [*outline, *outline[:1]]
    return all(a[0] == b[0] or a[1] == b[1] for a, b in pairwise(closed))


def exact_vertices(outline: Sequence[tuple[float, float]]) -> list[tuple[Fraction, Fraction]]:
    """Vertices of the outline as exact fractions.

    Parameters
    ----------
    outline
        Vertices of the outline, in order.

    Returns
    -------
    list of tuple of Fraction
        The same vertices, without rounding.
    """
    return [(Fraction(x), Fraction(y)) for x, y in outline]


def outline_boxes(vertices: Sequence[tuple[Fraction, Fraction]]) -> list[OutlineBox]:
    """Disjoint boxes whose union is the rectilinear polygon ``vertices``.

    Parameters
    ----------
    vertices
        Vertices of a simple rectilinear polygon, in order.

    Returns
    -------
    list of OutlineBox
        Boxes ``(x0, x1, y0, y1)`` of positive area, from left to right, bottom up.
    """
    closed = [*vertices, *vertices[:1]]
    edges = [(min(a[0], b[0]), max(a[0], b[0]), a[1]) for a, b in pairwise(closed) if a[1] == b[1]]
    boxes: list[OutlineBox] = []
    for left, right in pairwise(sorted({x for x, _ in vertices})):
        levels = sorted(y for x0, x1, y in edges if x0 <= left and right <= x1)
        for low, high in zip(levels[::2], levels[1::2], strict=True):
            if low < high:
                boxes.append((left, right, low, high))
    return boxes
