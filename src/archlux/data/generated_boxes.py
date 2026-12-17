"""Read a box generator's output (HouseDiffusion, DiffPlanner) as a tiling.

Split from :mod:`archlux.data.raster_plans`: the boxes are arbitrated on pixels, then
regularized on the same wall-axis grid as a raster image
(:mod:`archlux.data.raster_grid`), but no image is read.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
import shapely
from scipy import ndimage as ndi
from shapely.geometry import Polygon

from archlux.data.plan_polygons import DrawnPlan, RawRoom, assemble_drawn_plan
from archlux.data.raster_grid import cell_boxes, cell_labels, union_ring
from archlux.errors import InvalidInput
from archlux.types import Regulation

__all__ = ["read_boxes"]


def read_boxes(
    rooms: Sequence[tuple[str, tuple[float, float, float, float]]],
    outline: Sequence[tuple[float, float]],
    *,
    px_m: float = 0.05,
    cell_m: float = 0.15,
    regulation: Regulation | None = None,
    keep_outline: bool = False,
) -> DrawnPlan:
    """Read a generator's room boxes, which overlap and overflow, as a tiling of ``outline``.

    Box generators (HouseDiffusion, DiffPlanner) give one axis-aligned box per room,
    conditioned on an outline but not tiling it: on DiffPlanner's test outputs the boxes
    overlap by 4 to 38 % of the outline and overflow it by up to 21 %. No grid can be
    recovered from such boxes as they are. This reader arbitrates them on pixels first:

    1. every pixel inside ``outline`` goes to the **smallest** box covering it (a
       bathroom nested in a living room box keeps its place);
    2. pixels no box covers, and the stray fragments of a room cut in two, go to the
       nearest room;
    3. with a ``regulation``, every part of a room that no square of side
       ``min_width + cell_m`` inside the room covers (a notch, a thin arm) goes to the
       nearest other room, three times over; the extra ``cell_m`` absorbs the snap of
       the next step, which moves each wall by up to half a cell;
    4. the result is regularized on a shared grid of ``cell_m``, as for a raster image.

    A room whose box is entirely covered by smaller boxes disappears; the caller sees
    it in the room count.

    Parameters
    ----------
    rooms : sequence of (str, (float, float, float, float))
        Room type and box ``(x0, y0, x1, y1)`` in metres, y axis up.
    outline : sequence of (float, float)
        The outline the generator was conditioned on, in metres.
    px_m : float, optional
        Pixel size of the arbitration, in metres.
    cell_m : float, optional
        Two wall axes closer than this, in metres, are one.
    regulation : Regulation or None, optional
        Regulation of the context.
    keep_outline : bool, optional
        ``False`` (default): the outline of the plan is the union of the regularized
        rooms, that is ``outline`` snapped to the ``cell_m`` grid. Generated outlines
        carry jogs of a wall thickness (6 to 30 cm on RPLAN) that no room follows.
        ``True`` keeps ``outline`` exactly, and the correction must reach it.

    Returns
    -------
    DrawnPlan
        Plan, context and fused rooms, ready for :func:`archlux.legalize`.

    Raises
    ------
    InvalidInput
        If no box covers any pixel of the outline.
    """
    ring = Polygon(outline)
    x0, y0, x1, y1 = ring.bounds
    gx, gy = np.meshgrid(
        x0 + (np.arange(math.ceil((x1 - x0) / px_m)) + 0.5) * px_m,
        y0 + (np.arange(math.ceil((y1 - y0) / px_m)) + 0.5) * px_m,
    )
    inside = shapely.contains_xy(ring, gx, gy)
    labels = _paint(rooms, gx, gy, inside)
    if not labels.any():
        raise InvalidInput("rooms", "no box covers the outline")
    for _ in range(2):
        labels = _nearest_fill(_largest_parts(labels), inside)
    if regulation is not None and regulation.min_width > 0.0:
        side = math.ceil((regulation.min_width + cell_m) / px_m - 1e-9)
        for _ in range(3):  # a notch handed over can leave one in the neighbour
            labels = _nearest_fill(_largest_parts(_give_narrow_parts(labels, side)), inside)
    cells, xs, ys = cell_labels(labels, int(0.4 / px_m), max(3, int(cell_m / px_m)))
    raw = []
    for index, (room_type, _) in enumerate(rooms, start=1):
        boxes = cell_boxes(cells, index, xs, ys)
        if boxes:
            pts = tuple((x0 + x * px_m, y0 + y * px_m) for x, y in union_ring(boxes))
            raw.append(RawRoom(f"{room_type}_{index - 1}", room_type, pts, None, room_type))
    given = tuple(outline) if keep_outline else None
    return assemble_drawn_plan(raw, outline=given, regulation=regulation, snap=0.02)


def _paint(
    rooms: Sequence[tuple[str, tuple[float, float, float, float]]],
    gx: np.ndarray,
    gy: np.ndarray,
    inside: np.ndarray,
) -> np.ndarray:
    """Room index per pixel, the smallest covering box winning; 0 where none covers.

    Parameters
    ----------
    rooms : sequence of (str, (float, float, float, float))
        Room type and box in metres.
    gx, gy : numpy.ndarray
        Pixel centres, in metres.
    inside : numpy.ndarray
        Pixels inside the outline.

    Returns
    -------
    numpy.ndarray
        Room index (from 1) per pixel.
    """
    labels = np.zeros(gx.shape, int)
    areas = [(b[2] - b[0]) * (b[3] - b[1]) for _, b in rooms]
    for index in sorted(range(len(rooms)), key=lambda k: -areas[k]):
        bx0, by0, bx1, by1 = rooms[index][1]
        labels[inside & (gx >= bx0) & (gx < bx1) & (gy >= by0) & (gy < by1)] = index + 1
    return labels


def _largest_parts(labels: np.ndarray) -> np.ndarray:
    """Keep the largest connected part of every room; clear the others.

    Parameters
    ----------
    labels : numpy.ndarray
        Room index per pixel.

    Returns
    -------
    numpy.ndarray
        The labels, stray fragments set to 0.
    """
    out = labels.copy()
    for index in range(1, int(labels.max()) + 1):
        parts, count = ndi.label(labels == index)
        if count > 1:
            sizes = np.bincount(parts.ravel())[1:]
            out[(parts > 0) & (parts != int(np.argmax(sizes)) + 1)] = 0
    return out


def _give_narrow_parts(labels: np.ndarray, side: int) -> np.ndarray:
    """Hand every part of a room narrower than ``side`` pixels to the nearest other room.

    A pixel keeps its room when a ``side`` x ``side`` square inside the room contains it
    (morphological opening). The rest of the room, a notch or a thin arm, goes to the
    nearest pixel of another room. A room with no such square at all is left whole: it
    is narrow everywhere, and the legalization widens it or refuses the plan.

    Parameters
    ----------
    labels : numpy.ndarray
        Room index per pixel, every inside pixel assigned.
    side : int
        Minimum width, in pixels.

    Returns
    -------
    numpy.ndarray
        The labels, narrow parts reassigned.
    """
    out = labels.copy()
    square = np.ones((side, side), bool)
    for index in range(1, int(labels.max()) + 1):
        mask = out == index
        narrow = mask & ~ndi.binary_opening(mask, structure=square)
        if not narrow.any() or narrow.sum() == mask.sum():
            continue
        others = (out > 0) & ~mask
        if not others.any():
            continue
        _, (iy, ix) = ndi.distance_transform_edt(~others, return_indices=True)
        out[narrow] = out[iy[narrow], ix[narrow]]
    return out


def _nearest_fill(labels: np.ndarray, inside: np.ndarray) -> np.ndarray:
    """Give every unassigned pixel inside the outline to the nearest room.

    Parameters
    ----------
    labels : numpy.ndarray
        Room index per pixel, 0 unassigned.
    inside : numpy.ndarray
        Pixels inside the outline.

    Returns
    -------
    numpy.ndarray
        The labels, every inside pixel assigned, outside pixels 0.
    """
    if not labels.any():
        return labels
    _, (iy, ix) = ndi.distance_transform_edt(labels == 0, return_indices=True)
    filled: np.ndarray = np.where(inside, labels[iy, ix], 0)
    return filled
