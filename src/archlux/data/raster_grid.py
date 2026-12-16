"""Regularization of a room map on the grid of its wall axes.

Shared by the two pixel readers: :func:`archlux.data.raster_plans.read_raster` (rooms
read from an image) and :func:`archlux.data.generated_boxes.read_boxes` (a generator's
boxes arbitrated on pixels). Both end with a room index per pixel; this module snaps it
onto one grid of wall axes, so that the rooms tile it exactly.
"""

from __future__ import annotations

import numpy as np
from scipy import ndimage as ndi
from shapely.geometry import MultiPolygon, box
from shapely.ops import unary_union

__all__ = ["cell_boxes", "cell_labels", "union_ring"]


def _wall_lines(rooms_px: np.ndarray, axis: int, min_run: int, window: int) -> np.ndarray:
    """Pixel positions of the wall axes along one axis, from the room boundaries.

    A wall axis is where many pixels change room between one column (or row) and the
    next. The boundary pixels are counted per column; the columns carrying at least
    ``min_run`` of them are kept, and within ``window`` pixels only the strongest.

    Parameters
    ----------
    rooms_px : numpy.ndarray
        Room index per pixel, walls split.
    axis : int
        ``1`` for vertical walls (positions on x), ``0`` for horizontal ones.
    min_run : int
        Fewest boundary pixels on a wall axis.
    window : int
        Two axes closer than this, in pixels, are one.

    Returns
    -------
    numpy.ndarray
        Increasing positions, the image edges included.
    """
    change = np.diff(rooms_px, axis=axis) != 0
    counts = change.sum(axis=1 - axis).astype(float)
    peaks = (counts >= min_run) & (counts == ndi.maximum_filter1d(counts, size=window))
    positions = np.flatnonzero(peaks) + 1
    kept: list[int] = []
    for pos in positions:
        if kept and pos - kept[-1] < window:
            if counts[pos - 1] > counts[kept[-1] - 1]:
                kept[-1] = int(pos)
            continue
        kept.append(int(pos))
    return np.array(sorted({0, rooms_px.shape[axis], *kept}))


def cell_labels(
    rooms_px: np.ndarray, min_run: int, window: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Most frequent room of every cell of the wall-axis grid.

    Every room is then a union of cells of one grid shared by all rooms: they tile it
    exactly and their edges lie on the detected wall axes.

    Parameters
    ----------
    rooms_px : numpy.ndarray
        Room index per pixel, 0 outside.
    min_run : int
        Fewest boundary pixels on a wall axis.
    window : int
        Two axes closer than this, in pixels, are one.

    Returns
    -------
    tuple of numpy.ndarray
        Room index per cell, and the pixel edges of the cells on x and y.
    """
    xs = _wall_lines(rooms_px, 1, min_run, window)
    ys = _wall_lines(rooms_px, 0, min_run, window)
    count = int(rooms_px.max()) + 1
    votes = np.zeros((len(ys) - 1, len(xs) - 1, count))
    for index in range(count):
        mask = (rooms_px == index).astype(float)
        votes[..., index] = np.add.reduceat(np.add.reduceat(mask, ys[:-1], 0), xs[:-1], 1)
    return votes.argmax(axis=-1), xs, ys


def cell_boxes(
    cells: np.ndarray, index: int, xs: np.ndarray, ys: np.ndarray
) -> list[tuple[float, float, float, float]]:
    """Horizontal runs of the cells of one room, as pixel boxes.

    Parameters
    ----------
    cells : numpy.ndarray
        Room index per cell.
    index : int
        The room.
    xs, ys : numpy.ndarray
        Pixel edges of the cells.

    Returns
    -------
    list of (float, float, float, float)
        Boxes ``(x0, y0, x1, y1)`` in pixels.
    """
    boxes = []
    for i, row in enumerate(cells == index):
        padded = np.concatenate([[False], row, [False]]).astype(int)
        starts = np.flatnonzero(np.diff(padded) == 1)
        stops = np.flatnonzero(np.diff(padded) == -1)
        boxes += [
            (float(xs[a]), float(ys[i]), float(xs[b]), float(ys[i + 1]))
            for a, b in zip(starts, stops, strict=True)
        ]
    return boxes


def union_ring(boxes: list[tuple[float, float, float, float]]) -> list[tuple[float, float]]:
    """Exterior ring of the largest piece of a union of boxes.

    Parameters
    ----------
    boxes : list of (float, float, float, float)
        Boxes ``(x0, y0, x1, y1)``.

    Returns
    -------
    list of (float, float)
        Vertices of the exterior ring, not repeating the first.
    """
    union = unary_union([box(*b) for b in boxes])
    if isinstance(union, MultiPolygon):
        union = max(union.geoms, key=lambda g: g.area)
    return [(float(x), float(y)) for x, y in union.exterior.coords[:-1]]
