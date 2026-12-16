"""Read a plan from a raster image: walls from pixels, rooms from enclosed regions.

A plan sent as a picture (a scan, a JPEG from a builder's brochure) has no vector
structure. This reader recovers it in five steps, with ``numpy`` and ``scipy.ndimage``
only:

1. **Ink.** Grey and black pixels are walls; saturated green, blue and cyan pixels are
   windows, doors and fixtures, and are barriers too. Red is the colour of labels and
   annotations on most French builder plans, and is ignored.
2. **Doors.** A door is a gap in a wall. Wall runs are extracted per axis (a
   morphological opening along the axis keeps runs longer than a wall is thick) and
   closed along that axis over ``door_px`` pixels, which bridges every door without
   joining two parallel walls.
3. **Rooms.** The free regions not connected to the image border are rooms; the one
   that is, together with every region thinner than ``min_side_m``, is outside.
4. **Walls split between rooms.** Every pixel of the footprint goes to the nearest
   room, so a wall is shared along its axis, the convention of
   :class:`~archlux.types.Room`. The rooms then tile the footprint at pixel level.
5. **Rectilinear shapes.** Each room is resampled on a grid of ``cell_m``, its edges
   are snapped onto lines shared with its neighbours, and it is handed to
   :func:`archlux.data.plan_polygons.assemble_drawn_plan`.

Names come from ``labels``: text anchors in pixels, from OCR or from a reader that
can see the picture. A room without a label is named from its fixtures when it has
some (a toilet alone makes a WC, a bathtub a bathroom); otherwise it stays ``room``.

The scale is ``px_per_m`` if given. Otherwise it is estimated from the declared
areas of the labels (``S 12,16 m2``): the interior area of a room in pixels over its
declared area, median over the rooms.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi

from archlux.data.plan_labels import declared_area, room_type_of
from archlux.data.plan_polygons import DrawnPlan, RawRoom, assemble_drawn_plan
from archlux.data.raster_marks import (
    blue_ink,
    covered_spaces,
    dashes,
    door_leaves,
    door_swings,
    green_ink,
    swing_chords,
    thin_strays,
)
from archlux.data.raster_openings import DrawnOpening, read_openings
from archlux.data.raster_shafts import crossed_boxes, erase_crosses, shaft_regions
from archlux.data.raster_typing import covered_names, unlabelled_names
from archlux.errors import InvalidInput
from archlux.types import Regulation

__all__ = ["RasterReading", "read_boxes", "read_raster"]

_REACH_PX = 25
"""Largest move of a label anchor onto its room, in pixels."""

_SPECKLE_PX = 40
_MIN_COVERED_M2 = 1.5
"""Barrier components smaller than this, in pixels, are text or dots, not walls."""


@dataclass(frozen=True, slots=True)
class RasterReading:
    """A plan read from pixels, with the intermediate results worth looking at.

    Attributes
    ----------
    drawn : DrawnPlan
        The plan, ready for :func:`archlux.legalize`.
    px_per_m : float
        Scale used, in pixels per metre.
    rooms_px : numpy.ndarray
        Room index of every pixel after the walls are split (0 outside).
    names : tuple of str
        Name of each room index, from 1.
    openings : tuple of DrawnOpening
        Doors with a swing, windows and garage doors, between room indices.
    """

    drawn: DrawnPlan
    px_per_m: float
    rooms_px: np.ndarray
    names: tuple[str, ...]
    openings: tuple[DrawnOpening, ...] = ()


def _ink(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Barrier pixels (walls, windows), and the cyan fixture pixels used to name rooms.

    Grey and black are walls; green is windows and door leaves, drawn inside the wall.
    Blue (door swings, kitchen counters), cyan (fixtures) and red (labels, furniture
    outlines) are not barriers: a door swing would cut a room in two, a toilet would
    fill a WC.

    Parameters
    ----------
    rgb : numpy.ndarray
        Image, shape ``(h, w, 3)``, values 0-255.

    Returns
    -------
    tuple of numpy.ndarray
        Boolean masks ``(barrier, fixtures)``.
    """
    img = rgb.astype(float)
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    high, low = img.max(axis=-1), img.min(axis=-1)
    chroma = high - low
    # light pixels must be neutral: the anti-aliased rim of a blue swing is pale, not grey
    grey = (chroma < 25) & (high < 235) & ((chroma < 12) | (high < 170))
    green = (g - r > 40) & (g - b > 25)
    fixtures = (g - r > 25) & (b - r > 25) & (np.abs(g - b) < 25)  # pale cyan, not blue rims
    barrier = grey | green
    # Speckles (anti-aliased letters, dots) are not walls: drop tiny components.
    blobs, _ = ndi.label(barrier, structure=np.ones((3, 3), bool))
    sizes = np.bincount(blobs.ravel())
    small = sizes < _SPECKLE_PX
    small[0] = False
    return barrier & ~small[blobs], fixtures


def _erode(mask: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """Binary erosion by a rectangle, separable and fast.

    Parameters
    ----------
    mask : numpy.ndarray
        Boolean mask.
    size : tuple of int
        Rectangle ``(rows, cols)``.

    Returns
    -------
    numpy.ndarray
        The eroded mask.
    """
    eroded: np.ndarray = ndi.minimum_filter(
        mask.astype(np.uint8), size=size, mode="constant", cval=0
    )
    return eroded > 0


def _dilate(mask: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """Binary dilation by a rectangle, separable and fast.

    Parameters
    ----------
    mask : numpy.ndarray
        Boolean mask.
    size : tuple of int
        Rectangle ``(rows, cols)``.

    Returns
    -------
    numpy.ndarray
        The dilated mask.
    """
    dilated: np.ndarray = ndi.maximum_filter(
        mask.astype(np.uint8), size=size, mode="constant", cval=0
    )
    return dilated > 0


def _extend_runs(
    barrier: np.ndarray, runs: np.ndarray, cross: np.ndarray, door_px: int
) -> np.ndarray:
    """Extend every horizontal wall run towards the next barrier, if it is a door away.

    A door is a gap between the end of a wall and the next wall, which may run along
    the same axis or across it (a door in a corner). Both cases are bridged by
    extending the run until it meets a barrier, when that barrier is at most
    ``door_px`` pixels away.

    Parameters
    ----------
    barrier : numpy.ndarray
        Boolean barrier mask.
    runs : numpy.ndarray
        Horizontal wall runs, a subset of ``barrier``.
    cross : numpy.ndarray
        Vertical wall runs. A run that ends on one meets a wall there (a T or an L
        junction), not a door: it is not extended, or every partition meeting a
        corridor would be carried across it.
    door_px : int
        Widest gap bridged, in pixels.

    Returns
    -------
    numpy.ndarray
        The pixels added, as a boolean mask.
    """
    added = np.zeros_like(barrier)
    width = barrier.shape[1]
    for i in np.flatnonzero(runs.any(axis=1)):
        edges = np.diff(np.concatenate([[0], runs[i].astype(np.int8), [0]]))
        for end in np.flatnonzero(edges == -1):  # first pixel after a run
            ahead = barrier[i, end : min(width, end + door_px)]
            hit = np.flatnonzero(ahead)
            if hit.size and hit[0] > 0 and not cross[max(0, i - 3) : i + 4, end - 3 : end].any():
                added[i, end : end + hit[0]] = True
        for start in np.flatnonzero(edges == 1):  # first pixel of a run
            behind = barrier[i, max(0, start - door_px) : start][::-1]
            hit = np.flatnonzero(behind)
            if (
                hit.size
                and hit[0] > 0
                and not cross[max(0, i - 3) : i + 4, start : start + 3].any()
            ):
                added[i, start - hit[0] : start] = True
    return added


def _bridge_doors(barrier: np.ndarray, door_px: int, wall_run_px: int) -> np.ndarray:
    """Close the door gaps: extend every wall run to the next barrier a door away.

    Parameters
    ----------
    barrier : numpy.ndarray
        Boolean barrier mask.
    door_px : int
        Widest gap bridged, in pixels.
    wall_run_px : int
        Shortest run kept as a wall, in pixels: longer than a wall is thick, so that
        a wall is never extended across its own thickness.

    Returns
    -------
    numpy.ndarray
        The barrier with door gaps closed.
    """
    thick = _dilate(barrier, (3, 3))
    horizontal = _dilate(_erode(thick, (1, wall_run_px)), (1, wall_run_px)) & thick
    vertical = _dilate(_erode(thick, (wall_run_px, 1)), (wall_run_px, 1)) & thick
    out = thick | _extend_runs(thick, horizontal, vertical, door_px)
    bridged: np.ndarray = out | _extend_runs(thick.T, vertical.T, horizontal.T, door_px).T
    return bridged


def _regions(barrier: np.ndarray, min_side_px: int) -> tuple[np.ndarray, np.ndarray]:
    """Label the enclosed free regions wide enough to be rooms, and the footprint.

    Parameters
    ----------
    barrier : numpy.ndarray
        Barrier mask, doors bridged.
    min_side_px : int
        Regions that a square of this side cannot enter are dropped.

    Returns
    -------
    tuple of numpy.ndarray
        Region index per pixel (0 for barrier and outside), and the footprint: every
        pixel not reachable from the image border, thin protrusions removed.
    """
    free = ~barrier
    labels, _ = ndi.label(free)
    border = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    inside = free & ~np.isin(labels, border)
    square = (min_side_px, min_side_px)
    kept = ndi.binary_propagation(_dilate(_erode(inside, square), square), mask=inside)
    out, _ = ndi.label(kept)
    footprint = ~np.isin(labels, border)
    footprint = _dilate(_erode(footprint, square), square)
    return out, footprint


def _split_walls(regions: np.ndarray, footprint: np.ndarray) -> np.ndarray:
    """Give every footprint pixel to its nearest region.

    Parameters
    ----------
    regions : numpy.ndarray
        Room index per pixel, 0 elsewhere.
    footprint : numpy.ndarray
        Pixels of the building, walls included.

    Returns
    -------
    numpy.ndarray
        Room index per pixel, rooms grown over the walls between them.
    """
    _, (iy, ix) = ndi.distance_transform_edt(regions == 0, return_indices=True)
    return np.where(footprint, regions[iy, ix], 0)


def _on_axes(rooms_px: np.ndarray, interior: np.ndarray, footprint: np.ndarray) -> np.ndarray:
    """Stop the rooms at the axis of the exterior walls, as the partitions already are.

    The outer half of an exterior wall goes to the covered space drawn against it, if any,
    and to the outside otherwise: plans are measured on wall axes.

    Parameters
    ----------
    rooms_px : numpy.ndarray
        Room index per pixel, walls split, covered spaces after the interior rooms.
    interior : numpy.ndarray
        Interior room index per pixel, walls excluded.
    footprint : numpy.ndarray
        Pixels of the building, walls included.

    Returns
    -------
    numpy.ndarray
        ``rooms_px`` with the outer half of the exterior walls reassigned.
    """
    to_outside = ndi.distance_transform_edt(footprint)
    outer = footprint & (to_outside < ndi.distance_transform_edt(interior == 0))
    spaces = np.where(footprint, 0, rooms_px)
    to_space, (iy, ix) = ndi.distance_transform_edt(spaces == 0, return_indices=True)
    beyond = np.where(to_space <= to_outside + 1.5, spaces[iy, ix], 0)
    return np.where(outer, beyond, rooms_px)


def _flood(cost: np.ndarray, seeds: list[tuple[int, int, int]], inside: np.ndarray) -> np.ndarray:
    """Marker watershed: grow every seed in order of increasing ``cost``.

    Parameters
    ----------
    cost : numpy.ndarray
        Cost per pixel; floods meet on its ridges.
    seeds : list of (int, int, int)
        ``(label, row, col)`` of each seed.
    inside : numpy.ndarray
        Pixels that may be flooded.

    Returns
    -------
    numpy.ndarray
        Label per pixel, 0 where no flood reached.
    """
    out = np.zeros(cost.shape, np.int32)
    heap = [(float(cost[r, c]), k, r, c, lab) for k, (lab, r, c) in enumerate(seeds)]
    heapq.heapify(heap)
    order = len(heap)
    rows, cols = cost.shape
    while heap:
        _, _, r, c, lab = heapq.heappop(heap)
        if out[r, c]:
            continue
        out[r, c] = lab
        for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if 0 <= nr < rows and 0 <= nc < cols and inside[nr, nc] and not out[nr, nc]:
                order += 1
                heapq.heappush(heap, (float(cost[nr, nc]), order, nr, nc, lab))
    return out


def _split_by_anchors(
    regions: np.ndarray, labels: Sequence[tuple[float, float, str]]
) -> np.ndarray:
    """Split every region holding several labels at its narrowest necks.

    A door left open by :func:`_bridge_doors` joins two rooms through a neck about a
    door wide. Flooding the region from each label, lowest where the region is widest
    (a watershed on the distance to the walls), makes the floods meet at that neck.

    Parameters
    ----------
    regions : numpy.ndarray
        Region index per pixel.
    labels : sequence of (float, float, str)
        Text anchors ``(x, y, text)`` in pixels.

    Returns
    -------
    numpy.ndarray
        Region index per pixel, renumbered from 1.
    """
    seeds: dict[int, list[tuple[int, int]]] = {}
    for index, row, col, _ in _snapped(regions, labels, _REACH_PX):
        seeds.setdefault(index, []).append((row, col))
    out = regions.astype(np.int64) * 1000
    for index, points in seeds.items():
        if len(points) < 2:
            continue
        box = ndi.find_objects((regions == index).astype(int))[0]
        inside = regions[box] == index
        cost = -ndi.distance_transform_edt(ndi.binary_fill_holes(inside))
        local = [(k + 1, r - box[0].start, c - box[1].start) for k, (r, c) in enumerate(points)]
        flooded = _flood(cost, local, inside)
        out[box] = np.where(inside, index * 1000 + flooded, out[box])
    _, renumbered = np.unique(out, return_inverse=True)
    return renumbered.reshape(regions.shape)


def _scale(regions: np.ndarray, anchors: dict[int, list[str]], px_per_m: float | None) -> float:
    """Pixels per metre: given, or the median over rooms with a declared area.

    Parameters
    ----------
    regions : numpy.ndarray
        Interior room index per pixel, before the walls are split.
    anchors : dict of int to list of str
        Labels found in each region.
    px_per_m : float or None
        Scale given by the caller.

    Returns
    -------
    float
        The scale.

    Raises
    ------
    InvalidInput
        If no scale is given and no label declares an area.
    """
    if px_per_m is not None:
        return px_per_m
    ratios = []
    for index, texts in anchors.items():
        areas = [a for a in (declared_area(t) for t in texts) if a]
        if len(texts) == 1 and areas:
            ratios.append(float(np.sqrt(np.sum(regions == index) / areas[0])))
    if not ratios:
        raise InvalidInput("px_per_m", "no scale given and no label declares an area")
    return float(np.median(ratios))


def _snapped(
    regions: np.ndarray, labels: Sequence[tuple[float, float, str]], reach_px: int
) -> list[tuple[int, int, int, str]]:
    """Each label moved to the nearest room pixel, if one is within ``reach_px``.

    A label anchor may sit on a line (a door closed by :func:`_bridge_doors`) or just
    outside an exterior space. Labels farther than ``reach_px`` from every room are
    dropped: they name something outside the building.

    Parameters
    ----------
    regions : numpy.ndarray
        Room index per pixel.
    labels : sequence of (float, float, str)
        Text anchors ``(x, y, text)`` in pixels.
    reach_px : int
        Largest move, in pixels.

    Returns
    -------
    list of (int, int, int, str)
        ``(region, row, col, text)`` per kept label.
    """
    distance, (iy, ix) = ndi.distance_transform_edt(regions == 0, return_indices=True)
    out = []
    for x, y, text in labels:
        row = int(np.clip(round(y), 0, regions.shape[0] - 1))
        col = int(np.clip(round(x), 0, regions.shape[1] - 1))
        if distance[row, col] <= reach_px:
            r, c = int(iy[row, col]), int(ix[row, col])
            out.append((int(regions[r, c]), r, c, text))
    return out


def _anchor(
    regions: np.ndarray, labels: Sequence[tuple[float, float, str]]
) -> dict[int, list[str]]:
    """Labels of each region.

    Parameters
    ----------
    regions : numpy.ndarray
        Room index per pixel.
    labels : sequence of (float, float, str)
        Text anchors ``(x, y, text)`` in pixels.

    Returns
    -------
    dict of int to list of str
        Texts per region index.
    """
    out: dict[int, list[str]] = {}
    for index, _, _, text in _snapped(regions, labels, _REACH_PX):
        out.setdefault(index, []).append(text)
    return out


def _name(index: int, texts: list[str]) -> str:
    """Name of a room from its labels, the largest declared area first; empty if none.

    Parameters
    ----------
    index : int
        Room index.
    texts : list of str
        Labels anchored in the room.

    Returns
    -------
    str
        The labels joined by ``" | "``, or ``""``.
    """
    return " | ".join(sorted(texts, key=lambda t: -(declared_area(t) or 0.0)))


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


def _cell_labels(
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


def _boxes(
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


def _drop_small(regions: np.ndarray, anchors: dict[int, list[str]], min_px: float) -> np.ndarray:
    """Remove unlabelled regions smaller than ``min_px`` pixels and renumber.

    Door swings and the triangles of a crossed shaft enclose small regions that are
    not rooms; their pixels go to the neighbouring rooms when the walls are split.

    Parameters
    ----------
    regions : numpy.ndarray
        Region index per pixel.
    anchors : dict of int to list of str
        Labels per region; a labelled region is always kept.
    min_px : float
        Smallest unlabelled region kept, in pixels.

    Returns
    -------
    numpy.ndarray
        Region index per pixel, renumbered from 1.
    """
    sizes = np.bincount(regions.ravel())
    keep = [i for i in range(1, len(sizes)) if sizes[i] >= min_px or i in anchors]
    lookup = np.zeros(len(sizes), int)
    lookup[keep] = np.arange(1, len(keep) + 1)
    relabelled: np.ndarray = lookup[regions]
    return relabelled


def _merge_fragments(
    regions: np.ndarray, anchors: dict[int, list[str]], soft: np.ndarray, min_contact_px: int
) -> np.ndarray:
    """Give every unlabelled region cut off by a bridged gap to the labelled region beyond.

    :func:`_bridge_doors` closes door gaps by extending wall runs; when a corridor is no
    wider than a door, a run can be extended across it and cut it in two. Such a cut is
    made of bridged pixels only: the unlabelled piece joins the smallest labelled
    region it shares a long enough bridged boundary with, the corridor it was cut from.

    Parameters
    ----------
    regions : numpy.ndarray
        Region index per pixel.
    anchors : dict of int to list of str
        Labels per region.
    soft : numpy.ndarray
        Pixels added by the bridging, not drawn.
    min_contact_px : int
        Shortest bridged boundary that joins two regions, in pixels.

    Returns
    -------
    numpy.ndarray
        Region index per pixel, renumbered from 1.
    """
    out = regions.copy()
    sizes = np.bincount(regions.ravel())
    for index in sorted(set(range(1, len(sizes))) - set(anchors), key=lambda i: sizes[i]):
        mine = out == index
        reach = ndi.binary_dilation(mine, iterations=12, mask=mine | soft)  # across a wall run
        touched = out[_dilate(reach & soft, (3, 3)) & ~mine]
        counts = np.bincount(touched[np.isin(touched, list(anchors))], minlength=1)
        joined = np.flatnonzero(counts >= min_contact_px)
        if joined.size:  # the corridor that was cut, not the room it opens on
            out[mine] = int(joined[np.argmin(sizes[joined])])
    _, renumbered = np.unique(out, return_inverse=True)
    result: np.ndarray = renumbered.reshape(out.shape)
    return result


def read_raster(
    rgb: np.ndarray,
    *,
    labels: Sequence[tuple[float, float, str]] = (),
    px_per_m: float | None = None,
    door_px: int = 80,
    wall_px: int = 14,
    min_side_m: float = 0.6,
    cell_m: float = 0.15,
    min_room_m2: float = 1.2,
    regulation: Regulation | None = None,
) -> RasterReading:
    """Read a plan from an RGB image.

    Parameters
    ----------
    rgb : numpy.ndarray
        Image, shape ``(h, w, 3)``, values 0-255, north up.
    labels : sequence of (float, float, str), optional
        Text anchors ``(x, y, text)`` in pixels.
    px_per_m : float or None, optional
        Scale; ``None`` estimates it from the declared areas of ``labels``.
    door_px : int, optional
        Widest door gap bridged, in pixels.
    wall_px : int, optional
        Thickest wall, in pixels.
    min_side_m : float, optional
        Narrowest room side, in metres; thinner regions are dropped.
    cell_m : float, optional
        Two wall axes closer than this, in metres, are one.
    min_room_m2 : float, optional
        Smallest unlabelled region kept as a room, in square metres.
    regulation : Regulation or None, optional
        Regulation attached to the context.

    Returns
    -------
    RasterReading
        The plan and the intermediate rasters.

    Raises
    ------
    InvalidInput
        If the image is not ``(h, w, 3)``, or holds no enclosed room.
    """
    if rgb.ndim != 3 or rgb.shape[2] < 3:
        raise InvalidInput("rgb", f"expected an (h, w, 3) image, got shape {rgb.shape}")
    barrier, fixtures = _ink(rgb[..., :3])
    strays = thin_strays(barrier)
    leaves = door_leaves(rgb, barrier, max(4, wall_px // 2))
    barrier &= ~(leaves | strays)
    blue = blue_ink(rgb)
    swings = door_swings(blue, barrier, door_px // 3, int(door_px * 1.4))
    green = green_ink(rgb)
    chords = swing_chords(swings, barrier, green)
    barrier |= chords
    closed = _bridge_doors(barrier, door_px, wall_run_px=2 * wall_px)
    rough, _ = _regions(closed, min_side_px=max(3, wall_px))
    scale = _scale(rough, _anchor(rough, labels), px_per_m)
    shafts = crossed_boxes(barrier, scale)
    if shafts:  # a duct's X would cut it into triangles too small to keep
        barrier = erase_crosses(barrier, shafts, scale)
        closed = _bridge_doors(barrier, door_px, wall_run_px=2 * wall_px)
    min_side = max(3, int(min_side_m * scale)) | 1  # odd: an even square shifts the opening
    interior, footprint = _regions(closed, min_side_px=min_side)
    interior, ducts = shaft_regions(interior, closed, shafts, scale, labels)
    labels = [*labels, *ducts]
    interior = _split_by_anchors(interior, labels)
    interior = _drop_small(interior, _anchor(interior, labels), min_room_m2 * scale**2)
    soft = closed & ~_dilate(barrier, (3, 3))
    interior = _merge_fragments(interior, _anchor(interior, labels), soft, int(0.5 * scale))
    near = _dilate(footprint, (int(0.3 * scale) | 1,) * 2)
    outline_ink = blue | dashes(rgb, max(4, int(0.08 * scale)), int(0.6 * scale)) | (strays & near)
    covered = covered_spaces(outline_ink, closed, footprint, max(3, int(0.3 * scale)), min_side)
    covered = _drop_small(covered, {}, _MIN_COVERED_M2 * scale**2)
    rooms_px = _split_walls(interior, footprint)
    rooms_px = np.where(covered > 0, covered + interior.max(), rooms_px)
    rooms_px = _on_axes(rooms_px, interior, footprint)
    if int(rooms_px.max()) == 0:
        raise InvalidInput("rgb", "no enclosed room found")
    marks = {"fixtures": fixtures, "blue": blue, "green": green, "chords": chords}
    marks["pale_green"] = green_ink(rgb, pale=True)
    marks["outside"] = ~footprint  # covered spaces included: a porch is outdoors
    anchors = _anchor(np.where(covered > 0, rooms_px, interior), labels)
    names = _room_names(anchors, interior, covered, marks, scale)
    raw = _raw_rooms(rooms_px, names, scale, cell_m)
    drawn = assemble_drawn_plan(
        [r if room_type_of(r.label) else _untyped(r) for r in raw],
        regulation=regulation,
        snap=0.02,
    )
    openings = read_openings(
        swings, marks["green"], leaves, rooms_px, int(interior.max()), names, scale
    )
    return RasterReading(drawn, scale, rooms_px, tuple(names), openings)


def _room_names(
    anchors: dict[int, list[str]],
    interior: np.ndarray,
    covered: np.ndarray,
    marks: dict[str, np.ndarray],
    scale: float,
) -> list[str]:
    """Name of every room and covered space: its labels, else what its drawing shows.

    Parameters
    ----------
    anchors : dict of int to list of str
        Labels per room index; covered spaces follow the interior rooms.
    interior : numpy.ndarray
        Interior room index per pixel, walls excluded.
    covered : numpy.ndarray
        Covered space index per pixel, from 1.
    marks : dict of str to numpy.ndarray
        Masks for :func:`~archlux.data.raster_typing.unlabelled_names`.
    scale : float
        Pixels per metre.

    Returns
    -------
    list of str
        Names, room index 1 first.
    """
    rooms = int(interior.max())
    unnamed = [i for i in range(1, rooms + 1) if i not in anchors]
    guessed = unlabelled_names(interior, unnamed, marks, scale)
    porches = covered_names(covered, marks["chords"], marks["outside"], scale)
    return [
        _name(index, anchors.get(index, [])) or guessed.get(index) or porches.get(index - rooms, "")
        for index in range(1, rooms + int(covered.max()) + 1)
    ]


def _raw_rooms(
    rooms_px: np.ndarray, names: list[str], scale: float, cell_m: float
) -> list[RawRoom]:
    """Rectilinear outline of every room, on the wall axes, in metres (y up).

    Parameters
    ----------
    rooms_px : numpy.ndarray
        Room index per pixel, walls split.
    names : list of str
        Name of each room index, from 1.
    scale : float
        Pixels per metre.
    cell_m : float
        Two wall axes closer than this, in metres, are one.

    Returns
    -------
    list of RawRoom
        One per room with at least one cell.
    """
    cells, xs, ys = _cell_labels(rooms_px, int(0.4 * scale), max(3, int(cell_m * scale)))
    height = rooms_px.shape[0]
    raw = []
    for index, name in enumerate(names, start=1):
        boxes = _boxes(cells, index, xs, ys)
        if not boxes:
            continue
        pts = tuple((x / scale, (height - y) / scale) for x, y in _union_ring(boxes))
        first = name.split(" | ")[0]
        raw.append(RawRoom(f"r{index:02d}_{first}", name, pts, declared_area(first)))
    return raw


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
    3. the result is regularized on a shared grid of ``cell_m``, as for a raster image.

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
    import shapely
    from shapely.geometry import Polygon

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
    cells, xs, ys = _cell_labels(labels, int(0.4 / px_m), max(3, int(cell_m / px_m)))
    raw = []
    for index, (room_type, _) in enumerate(rooms, start=1):
        boxes = _boxes(cells, index, xs, ys)
        if boxes:
            pts = tuple((x0 + x * px_m, y0 + y * px_m) for x, y in _union_ring(boxes))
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


def _untyped(raw: RawRoom) -> RawRoom:
    """A raw room typed ``room`` explicitly, so that it is kept, not guessed.

    Parameters
    ----------
    raw : RawRoom
        A room whose label names nothing known.

    Returns
    -------
    RawRoom
        The same room with ``type="room"``.
    """
    return RawRoom(raw.id, raw.label, raw.points, raw.declared_area, "room")


def _union_ring(boxes: list[tuple[float, float, float, float]]) -> list[tuple[float, float]]:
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
    from shapely.geometry import MultiPolygon, box
    from shapely.ops import unary_union

    union = unary_union([box(*b) for b in boxes])
    if isinstance(union, MultiPolygon):
        union = max(union.geoms, key=lambda g: g.area)
    return [(float(x), float(y)) for x, y in union.exterior.coords[:-1]]
