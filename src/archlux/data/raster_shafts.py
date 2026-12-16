"""Technical ducts of a raster plan: a small box crossed by an X.

A builder's plan draws a duct (``Gaine technique``) as a small walled box with its two
diagonals and, usually, no label. The diagonals cut the box into triangles too small to
be rooms, so without this module the duct is shared out between its neighbours.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy import ndimage as ndi

__all__ = ["SHAFT_LABEL", "crossed_boxes", "erase_crosses", "shaft_regions"]

SHAFT_LABEL = "Gaine technique"
"""Name given to a duct found by its X."""

_RUN_M = 0.35  # a wall stroke runs straight this far; the crossing of an X does not
_SIDE_M = (0.35, 2.5)  # sides of the box an X may cross
_MAX_INK = 0.3  # an X is two thin strokes: most of its box is blank
_ON_LINE = 0.65  # share of each diagonal that must be inked
_MAX_AREA_M2 = 3.0  # a duct is never larger


def _straight(ink: np.ndarray, run: int) -> np.ndarray:
    """Ink on a horizontal or vertical run of at least ``run`` pixels.

    Parameters
    ----------
    ink : numpy.ndarray
        Ink mask.
    run : int
        Shortest run, in pixels.

    Returns
    -------
    numpy.ndarray
        The ink of the axis-aligned strokes.
    """
    across = ndi.binary_opening(ink, np.ones((1, run), bool))
    down = ndi.binary_opening(ink, np.ones((run, 1), bool))
    out: np.ndarray = across | down
    return out


def _along(near: np.ndarray, rising: bool) -> float:
    """Share of one diagonal of ``near`` that lies on ink.

    Parameters
    ----------
    near : numpy.ndarray
        Ink, slightly thickened, over the box.
    rising : bool
        The diagonal from bottom left to top right, else from top left to bottom right.

    Returns
    -------
    float
        Share of 24 points of the diagonal's middle 70 % that are inked.
    """
    h, w = near.shape
    t = np.linspace(0.15, 0.85, 24)
    rows = np.round(t * (h - 1)).astype(int)
    cols = np.round((1 - t if rising else t) * (w - 1)).astype(int)
    return float(near[rows, cols].mean())


def _inside(mask: np.ndarray, x: float, y: float) -> bool:
    """Whether the pixel ``(x, y)`` lies in the image of ``mask``.

    Parameters
    ----------
    mask : numpy.ndarray
        Any 2-D array.
    x, y : float
        Column and row.

    Returns
    -------
    bool
        True within the bounds.
    """
    height, width = mask.shape[:2]
    return bool(0 <= int(y) < height and 0 <= int(x) < width)


def crossed_boxes(ink: np.ndarray, scale: float) -> list[tuple[slice, slice]]:
    """Boxes crossed by an X: small enclosed spaces whose two diagonals are inked.

    The spaces are those the walls alone enclose, so a label written over the X, which
    breaks its strokes, does not hide the duct.

    Parameters
    ----------
    ink : numpy.ndarray
        Dark ink of the plan (walls and thin lines), door leaves removed.
    scale : float
        Pixels per metre.

    Returns
    -------
    list of tuple of slice
        (rows, columns) of the inside of each box.
    """
    straight = _straight(ink, max(5, int(_RUN_M * scale)))
    diagonal = ink & ~ndi.binary_dilation(straight)
    spaces, _ = ndi.label(~(ink & ~diagonal))
    low, high = (side * scale for side in _SIDE_M)
    out = []
    for rows, cols in ndi.find_objects(spaces):
        h, w = rows.stop - rows.start, cols.stop - cols.start
        if not (low <= h <= high and low <= w <= high):
            continue
        strokes = diagonal[rows, cols]
        if not 0 < strokes.mean() <= _MAX_INK:
            continue  # empty, or a post or a filled mark rather than two strokes
        near = ndi.binary_dilation(strokes, iterations=2)
        if min(_along(near, True), _along(near, False)) >= _ON_LINE:
            out.append((rows, cols))
    return out


def erase_crosses(ink: np.ndarray, boxes: list[tuple[slice, slice]], scale: float) -> np.ndarray:
    """The ink without the diagonal strokes of the X inside each box.

    Parameters
    ----------
    ink : numpy.ndarray
        Ink mask.
    boxes : list of tuple of slice
        Boxes from :func:`crossed_boxes`.
    scale : float
        Pixels per metre.

    Returns
    -------
    numpy.ndarray
        A copy of ``ink``; walls are kept.
    """
    out = ink.copy()
    for box in boxes:
        part = out[box]
        out[box] = part & ndi.binary_dilation(_straight(part, max(5, int(_RUN_M * scale))))
    return out


def shaft_regions(
    regions: np.ndarray,
    closed: np.ndarray,
    boxes: list[tuple[slice, slice]],
    scale: float,
    labels: Sequence[tuple[float, float, str]] = (),
) -> tuple[np.ndarray, list[tuple[float, float, str]]]:
    """Give each duct its own region, however narrow, and an anchor for its name.

    Parameters
    ----------
    regions : numpy.ndarray
        Region index per pixel (0 outside any region).
    closed : numpy.ndarray
        Barrier with the doors bridged and the X erased.
    boxes : list of tuple of slice
        Boxes from :func:`crossed_boxes`.
    scale : float
        Pixels per metre.
    labels : sequence of (float, float, str), optional
        Text anchors in pixels; a duct that holds one keeps its own name.

    Returns
    -------
    tuple
        The regions with one more index per duct, and a label ``(x, y, name)`` at the
        centre of each duct that had none.
    """
    free, _ = ndi.label(~closed)
    out, anchors = regions.copy(), []
    for rows, cols in boxes:
        y, x = (rows.start + rows.stop) // 2, (cols.start + cols.stop) // 2
        part = free == free[y, x]
        if not free[y, x] or part.sum() > _MAX_AREA_M2 * scale**2:
            continue  # the centre is ink, or the box is open on a room
        out[part] = out.max() + 1
        if not any(part[int(ly), int(lx)] for lx, ly, _ in labels if _inside(part, lx, ly)):
            anchors.append((float(x), float(y), SHAFT_LABEL))
    return out, anchors
