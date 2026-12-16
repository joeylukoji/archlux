"""Marks of a builder's plan that are not walls: door leaves, dimension lines, covered spaces.

A builder's plan draws more than walls. Three marks mislead a reader that takes every
dark or green stroke for a wall:

* an open door leaf, a thin green stroke standing in the room, which the door bridging
  of :mod:`archlux.data.raster_plans` would extend across a corridor;
* a dimension line, a thin isolated stroke outside the building, which closes a strip
  between itself and the facade;
* a porch or a covered terrace, drawn as a dashed blue outline with black posts outside
  the walls: an exterior space, not a gap.

This module finds them on the image so that the reader can drop the first two from the
walls and read the third as an exterior space.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi

__all__ = [
    "Swing",
    "blue_ink",
    "covered_spaces",
    "dashes",
    "door_chords",
    "door_leaves",
    "door_swings",
    "green_ink",
    "on_leaf",
    "swing_chords",
    "thin_strays",
]

_CAP_PX = 6


def blue_ink(rgb: np.ndarray) -> np.ndarray:
    """Blue pixels: door swings, dashed outlines of covered spaces, kitchen counters.

    Parameters
    ----------
    rgb : numpy.ndarray
        Image, shape ``(h, w, 3)``, values 0-255.

    Returns
    -------
    numpy.ndarray
        Boolean mask.
    """
    img = rgb[..., :3].astype(float)
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    # loose: an antialiased or compressed thin stroke is a pale blue-grey
    mask: np.ndarray = (b - np.maximum(r, g) > 12) & (img.min(axis=-1) < 215)
    return mask


def green_ink(rgb: np.ndarray, pale: bool = False) -> np.ndarray:
    """Green pixels: windows, door leaves, garage doors; pale ones add drawn cars.

    Parameters
    ----------
    rgb : numpy.ndarray
        Image, shape ``(h, w, 3)``, values 0-255.
    pale : bool, optional
        Also keep pale green-grey pixels, such as the dashes of a car drawn in a
        garage, which would blur the frames of windows.

    Returns
    -------
    numpy.ndarray
        Boolean mask.
    """
    img = rgb[..., :3].astype(float)
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    if pale:
        loose: np.ndarray = (g - np.maximum(r, b) > 12) & (img.min(axis=-1) < 215)
        return loose
    mask: np.ndarray = (g - r > 40) & (g - b > 25)
    return mask


def _beyond(walls: np.ndarray, rows: slice, cols: slice, horizontal: bool, end: int) -> bool:
    """Whether a wall continues past one end of a stroke, along the stroke.

    Parameters
    ----------
    walls : numpy.ndarray
        Wall mask (barrier without green).
    rows, cols : slice
        Bounding box of the stroke.
    horizontal : bool
        Whether the stroke runs along the rows.
    end : int
        ``0`` for the start of the stroke, ``1`` for its end.

    Returns
    -------
    bool
        ``True`` if a wall pixel lies within :data:`_CAP_PX` past that end.
    """
    if horizontal:
        start = cols.stop if end else max(0, cols.start - _CAP_PX)
        return bool(walls[rows, start : start + _CAP_PX].any())
    start = rows.stop if end else max(0, rows.start - _CAP_PX)
    return bool(walls[start : start + _CAP_PX, cols].any())


def door_leaves(rgb: np.ndarray, barrier: np.ndarray, max_thick_px: int) -> np.ndarray:
    """Green strokes that are open door leaves, not windows nor garage doors.

    A leaf is a thin straight green stroke with a wall past one end at most (its
    hinge). A garage door spans a gap between two walls; a window frame is as thick
    as the wall.

    Parameters
    ----------
    rgb : numpy.ndarray
        Image, shape ``(h, w, 3)``, values 0-255.
    barrier : numpy.ndarray
        Barrier mask, green strokes included.
    max_thick_px : int
        Thickest leaf, in pixels.

    Returns
    -------
    numpy.ndarray
        Boolean mask of the leaf pixels.
    """
    green = barrier & green_ink(rgb)
    walls = barrier & ~green
    parts, _ = ndi.label(green, structure=np.ones((3, 3), bool))
    leaves = np.zeros_like(barrier)
    for index, (rows, cols) in enumerate(ndi.find_objects(parts), start=1):
        height, width = rows.stop - rows.start, cols.stop - cols.start
        short, long = min(height, width), max(height, width)
        if short > max_thick_px or long < 3 * short:
            continue
        horizontal = width > height
        ends = sum(_beyond(walls, rows, cols, horizontal, end) for end in (0, 1))
        if ends <= 1:
            leaves[rows, cols] |= parts[rows, cols] == index
    return leaves


def _hinge(part: np.ndarray) -> tuple[tuple[int, int], list[tuple[int, int]]] | None:
    """Hinge corner and the two other ends of a quarter-circle door swing.

    A swing of radius ``R`` fills a square box: its ink reaches the two corners next
    to the hinge, and neither the hinge nor the corner facing it. The hinge is the
    empty corner farther from the ink.

    Parameters
    ----------
    part : numpy.ndarray
        Boolean mask of one blue stroke, cropped to its box.

    Returns
    -------
    tuple or None
        ``(hinge, [end, end])`` as ``(row, col)`` in the box, or ``None`` if the stroke
        is not a swing.
    """
    h, w = part.shape
    k = max(2, max(h, w) // 8)
    corners = [(0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1)]
    inked = [
        bool(part[max(0, r - k + 1) : r + k, max(0, c - k + 1) : c + k].any()) for r, c in corners
    ]
    if inked[0] != inked[3] or inked[1] != inked[2] or inked[0] == inked[1]:
        return None  # a swing inks one diagonal pair of corners, the other pair stays empty
    rows, cols = np.nonzero(part)
    centre = (rows.mean(), cols.mean())
    empty = [c for c, ink in zip(corners, inked, strict=True) if not ink]
    hinge = max(empty, key=lambda c: (c[0] - centre[0]) ** 2 + (c[1] - centre[1]) ** 2)
    return hinge, [c for c, ink in zip(corners, inked, strict=True) if ink]


@dataclass(frozen=True, slots=True)
class Swing:
    """A door swing drawn on the plan, in pixels ``(row, col)``.

    Attributes
    ----------
    hinge : tuple of int
        Corner the leaf turns about.
    ends : tuple of (tuple of int)
        The two other ends of the quarter circle: the free end of the leaf and the far
        jamb, in either order.
    walls : tuple of bool
        Whether a wall lies at each end; the far jamb has one.
    arc : tuple of int
        Mean pixel of the ink, inside the room the door opens into.
    """

    hinge: tuple[int, int]
    ends: tuple[tuple[int, int], tuple[int, int]]
    walls: tuple[bool, bool]
    arc: tuple[int, int]

    @property
    def size(self) -> int:
        """Radius of the swing, in pixels: the width of the door.

        Returns
        -------
        int
            Largest distance from the hinge to an end, along a row or a column.
        """
        return max(abs(a - b) for end in self.ends for a, b in zip(end, self.hinge, strict=True))


def door_swings(blue: np.ndarray, barrier: np.ndarray, min_px: int, max_px: int) -> list[Swing]:
    """Door swings: quarter circles of blue ink with a hinge corner.

    Parameters
    ----------
    blue : numpy.ndarray
        Blue ink mask, from :func:`blue_ink`.
    barrier : numpy.ndarray
        Barrier mask, leaves removed.
    min_px, max_px : int
        Narrowest and widest door, in pixels.

    Returns
    -------
    list of Swing
        One per swing.
    """
    # a label written across a swing cuts it: strokes a few pixels apart are one
    grouped, _ = ndi.label(ndi.binary_dilation(blue, np.ones((5, 5), bool)))
    parts = np.where(blue, grouped, 0)
    swings = []
    for index, (rows, cols) in enumerate(ndi.find_objects(parts), start=1):
        h, w = rows.stop - rows.start, cols.stop - cols.start
        if not (min_px <= max(h, w) <= max_px and 0.75 * w <= h <= 1.33 * w):
            continue
        part = parts[rows, cols] == index
        swing = _hinge(part)
        if swing is None:
            continue
        (hr, hc), ends = swing
        k = max(2, max(h, w) // 8)
        corners = tuple((rows.start + r, cols.start + c) for r, c in ends)
        near = [barrier[max(0, r - k) : r + k + 1, max(0, c - k) : c + k + 1] for r, c in corners]
        ink_r, ink_c = np.nonzero(part)
        swings.append(
            Swing(
                hinge=(rows.start + hr, cols.start + hc),
                ends=(corners[0], corners[1]),
                walls=(bool(near[0].any()), bool(near[1].any())),
                arc=(rows.start + int(ink_r.mean()), cols.start + int(ink_c.mean())),
            )
        )
    return swings


def swing_chords(
    swings: list[Swing], barrier: np.ndarray, green: np.ndarray | None = None
) -> np.ndarray:
    """Close every door that has a swing: the chord from its hinge to the far jamb.

    Of the two box sides through the hinge, one is the leaf and one the opening; the
    opening ends on a wall (the far jamb). When both do (a leaf that stops just short of
    a wall), the side carrying the green leaf is left open; when that is still unclear,
    both are closed: a stroke along the leaf only trims the room it stands in.

    Parameters
    ----------
    swings : list of Swing
        From :func:`door_swings`.
    barrier : numpy.ndarray
        Barrier mask, leaves removed.
    green : numpy.ndarray or None, optional
        Green ink, leaves included, to tell the leaf from the opening.

    Returns
    -------
    numpy.ndarray
        Boolean mask of the chords, three pixels thick.
    """
    chords = np.zeros_like(barrier)
    for swing in swings:
        for end, close in zip(swing.ends, _closed_sides(swing, green), strict=True):
            if close:
                chords[_chord(barrier, swing.hinge, end, swing.size // 3)] = True
    return chords


def _closed_sides(swing: Swing, green: np.ndarray | None) -> list[bool]:
    """Which of the two box sides of a swing to close; see :func:`swing_chords`.

    Parameters
    ----------
    swing : Swing
        The swing.
    green : numpy.ndarray or None
        Green ink, leaves included, or ``None`` if not known.

    Returns
    -------
    list of bool
        For each end of the swing, whether its side is closed.
    """
    closed = [wall or swing.walls.count(wall) == 2 for wall in swing.walls]
    if all(swing.walls) and green is not None:
        leaf = [on_leaf(swing, k, green) for k in (0, 1)]
        if leaf.count(True) == 1:
            closed = [not on for on in leaf]
    return closed


def on_leaf(swing: Swing, k: int, green: np.ndarray) -> bool:
    """Whether the side of a swing's box from the hinge to end ``k`` carries the leaf.

    The leaf runs the whole side; a leaf of another door drawn close by only grazes it,
    so most points along the side must have green ink within a pixel or two.

    Parameters
    ----------
    swing : Swing
        The swing.
    k : int
        0 or 1: which end.
    green : numpy.ndarray
        Green ink, leaves included.

    Returns
    -------
    bool
        True if green ink lies along most of that side.
    """
    (r0, c0), (r1, c1) = swing.hinge, swing.ends[k]
    reach = max(2, swing.size // 20)
    hits = 0
    for t in np.linspace(0.2, 0.9, 12):
        r, c = round(r0 + t * (r1 - r0)), round(c0 + t * (c1 - c0))
        hits += bool(
            green[max(0, r - reach) : r + reach + 1, max(0, c - reach) : c + reach + 1].any()
        )
    return hits >= 8


def door_chords(blue: np.ndarray, barrier: np.ndarray, min_px: int, max_px: int) -> np.ndarray:
    """Chords of every door swing: :func:`door_swings` closed by :func:`swing_chords`.

    Parameters
    ----------
    blue : numpy.ndarray
        Blue ink mask, from :func:`blue_ink`.
    barrier : numpy.ndarray
        Barrier mask, leaves removed.
    min_px, max_px : int
        Narrowest and widest door, in pixels.

    Returns
    -------
    numpy.ndarray
        Boolean mask of the chords, three pixels thick.
    """
    return swing_chords(door_swings(blue, barrier, min_px, max_px), barrier)


def _reach(barrier: np.ndarray, band: tuple[slice, slice], axis: int, step: int, limit: int) -> int:
    """Pixels from the end of a stroke to the first wall along ``axis``, at most ``limit``.

    Parameters
    ----------
    barrier : numpy.ndarray
        Barrier mask.
    band : (slice, slice)
        Rows and columns of the stroke.
    axis : int
        0 for a vertical stroke, 1 for a horizontal one.
    step : int
        -1 to walk past the start of the stroke, 1 past its end.
    limit : int
        Longest walk, in pixels; returned when no wall is met.

    Returns
    -------
    int
        Length of the walk.
    """
    along = band[axis]
    edge = along.start - 1 if step < 0 else along.stop
    for gap in range(limit):
        at = edge + step * gap
        if not 0 <= at < barrier.shape[axis]:
            return gap
        probe = (slice(at, at + 1), band[1]) if axis == 0 else (band[0], slice(at, at + 1))
        if barrier[probe].any():
            return gap + 1
    return limit


def _chord(
    barrier: np.ndarray, hinge: tuple[int, int], end: tuple[int, int], limit: int
) -> tuple[slice, slice]:
    """Box of a three-pixel stroke from ``hinge`` to ``end``, carried to the jamb.

    The hinge of a drawn door stands off its jamb by the leaf's thickness: that end of
    the stroke is carried on to the first wall, ``limit`` pixels at most.

    Parameters
    ----------
    barrier : numpy.ndarray
        Barrier mask.
    hinge, end : (int, int)
        Ends of the stroke, ``(row, col)``, on one row or one column.
    limit : int
        Longest overshoot past the hinge, in pixels.

    Returns
    -------
    (slice, slice)
        Rows and columns of the stroke.
    """
    (r0, r1), (c0, c1) = sorted((hinge[0], end[0])), sorted((hinge[1], end[1]))
    axis = 0 if r1 - r0 >= c1 - c0 else 1
    band = (slice(max(0, r0 - 1), r1 + 2), slice(max(0, c0 - 1), c1 + 2))
    step = -1 if hinge[axis] < end[axis] else 1
    carry = _reach(barrier, band, axis, step, limit)
    along = band[axis]
    if step < 0:
        along = slice(max(0, along.start - carry), along.stop)
    else:
        along = slice(along.start, along.stop + carry)
    return (along, band[1]) if axis == 0 else (band[0], along)


def thin_strays(barrier: np.ndarray, min_half_px: float = 2.0) -> np.ndarray:
    """Barrier components thin everywhere: dimension lines, leader lines, hatching.

    Parameters
    ----------
    barrier : numpy.ndarray
        Barrier mask.
    min_half_px : float, optional
        A component whose deepest pixel lies closer than this to its edge is a stroke,
        not a wall.

    Returns
    -------
    numpy.ndarray
        Boolean mask of the stray components.
    """
    parts, count = ndi.label(barrier, structure=np.ones((3, 3), bool))
    if count == 0:
        return np.zeros_like(barrier)
    depth = ndi.distance_transform_edt(barrier)
    deepest = np.asarray(ndi.maximum(depth, parts, index=np.arange(1, count + 1)))
    stray = np.concatenate([[False], deepest < min_half_px])
    mask: np.ndarray = stray[parts]
    return mask


def dashes(rgb: np.ndarray, min_len_px: int, max_len_px: int) -> np.ndarray:
    """Short straight strokes, whatever their colour: the dashes of an outline.

    A covered space is outlined in dashes, blue on some plans, pale grey on others,
    too small to survive as walls.

    Parameters
    ----------
    rgb : numpy.ndarray
        Image, shape ``(h, w, 3)``, values 0-255.
    min_len_px, max_len_px : int
        Shortest and longest dash, in pixels; longer strokes are dimension or leader
        lines, shorter ones are dots and letters.

    Returns
    -------
    numpy.ndarray
        Boolean mask of the dashes.
    """
    ink = rgb[..., :3].min(axis=-1) < 200
    parts, _ = ndi.label(ink, structure=np.ones((3, 3), bool))
    short = np.zeros(ink.shape, bool)
    for index, (rows, cols) in enumerate(ndi.find_objects(parts), start=1):
        thin, long = sorted((rows.stop - rows.start, cols.stop - cols.start))
        if min_len_px <= long <= max_len_px and thin <= 4 and long >= 3 * thin:
            short[rows, cols] |= parts[rows, cols] == index
    return short


def covered_spaces(
    blue: np.ndarray, barrier: np.ndarray, footprint: np.ndarray, gap_px: int, min_side_px: int
) -> np.ndarray:
    """Exterior spaces outlined by dashes and posts against the building.

    The dashes are joined by a dilation as wide as their gaps; the space they enclose
    with the posts and the facade, outside the footprint, is a covered space.

    Parameters
    ----------
    blue : numpy.ndarray
        Outline ink: blue strokes, from :func:`blue_ink`, and dashes, from :func:`dashes`.
    barrier : numpy.ndarray
        Barrier mask, doors bridged (the posts are part of it).
    footprint : numpy.ndarray
        Pixels of the building, walls included.
    gap_px : int
        Widest gap between two dashes, in pixels.
    min_side_px : int
        Spaces that a square of this side cannot enter are dropped.

    Returns
    -------
    numpy.ndarray
        Space index per pixel, from 1; 0 elsewhere.
    """
    dashes = blue & ~footprint
    joined = ndi.maximum_filter(dashes.astype(np.uint8), size=2 * gap_px + 1) > 0
    free = ~(barrier | joined | footprint)
    parts, _ = ndi.label(free)
    border = np.unique(np.concatenate([parts[0], parts[-1], parts[:, 0], parts[:, -1]]))
    inside = free & ~np.isin(parts, border)
    square = np.ones((min_side_px, min_side_px), bool)
    wide = ndi.binary_propagation(ndi.binary_opening(inside, square), mask=inside)
    near = ndi.binary_dilation(footprint, np.ones((2 * gap_px + 1,) * 2, bool))
    spaces, count = ndi.label(wide)
    touching = np.unique(spaces[near & wide])
    keep = np.zeros(count + 1, int)
    kept = touching[touching > 0]
    keep[kept] = np.arange(1, kept.size + 1)
    out: np.ndarray = keep[spaces]
    # give back the band the dilation took, up to the dashes' own line
    distance, (iy, ix) = ndi.distance_transform_edt(out == 0, return_indices=True)
    band = joined & ~footprint & ~barrier & (distance <= gap_px)
    grown: np.ndarray = np.where(band & ~dashes, out[iy, ix], out)
    return grown
