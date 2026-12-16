"""Name the rooms of a plan image that carry no label, from what is drawn in them.

A builder's plan says what a room is even without its label: a toilet makes a WC, a
bathtub a bathroom, a kitchen counter the living room, a garage door a garage. Where
nothing is drawn, the shape decides: a long narrow room is a corridor, a small room
without window a storage room, a room with a window a bedroom.

The names returned are French, as on the plans read, so that
:func:`archlux.data.plan_labels.room_type_of` types them like written labels.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi

__all__ = ["RoomClues", "covered_names", "guess_name", "unlabelled_names"]

_COUNTER_M = 1.4  # a kitchen counter is longer than any door swing
_GARAGE_DOOR_M = 1.8  # a garage door is wider than any room door
_BATHTUB_M2 = 0.5  # box of the largest fixture: a bathtub or a shower tray
_CAR_M = (1.0, 1.5)  # smallest box of the dashes drawing a car: a garage
_EXTERIOR_WALL_M = 0.45  # an outside door's chord lies within this of the outside
_PORCH_DOOR_M = 0.6  # an outside door that close to a covered space opens on a porch
_DASH_M = 0.35  # longest dash of a car drawn in a garage


@dataclass(frozen=True)
class RoomClues:
    """What the drawing shows of one room.

    Attributes
    ----------
    area_m2 : float
        Net floor area, walls excluded.
    width_m : float
        Width of the widest square that fits in the room.
    fixture_m2 : float
        Box area of the largest sanitary fixture, 0 if none.
    counter : bool
        Whether a kitchen counter is drawn in the room.
    garage_door : bool
        Whether a garage door closes one of its walls.
    windows : int
        Number of windows in its walls.
    doors : int
        Number of doors drawn with a swing in its walls.
    outside_door : bool
        Whether a door leads from it to the outside.
    """

    area_m2: float
    width_m: float
    fixture_m2: float
    counter: bool
    garage_door: bool
    windows: int
    doors: int
    outside_door: bool


def guess_name(clues: RoomClues) -> str:
    """French name of a room, from its clues.

    Parameters
    ----------
    clues : RoomClues
        What the drawing shows of the room.

    Returns
    -------
    str
        A name that :func:`archlux.data.plan_labels.room_type_of` types.

    Examples
    --------
    >>> guess_name(RoomClues(1.9, 0.9, 0.3, False, False, 0, 1, False))
    'WC'
    >>> guess_name(RoomClues(12.5, 3.2, 0.0, False, False, 1, 1, False))
    'Chambre'
    """
    return _equipped_name(clues) or _shaped_name(clues)


def _equipped_name(clues: RoomClues) -> str:
    """Name told by what is built in the room (counter, fixtures, garage door), or ``""``.

    Parameters
    ----------
    clues : RoomClues
        What the drawing shows of the room.

    Returns
    -------
    str
        The name, or ``""`` if nothing is built in.
    """
    if clues.fixture_m2 >= _BATHTUB_M2:  # before the counter: a blurred tub looks blue
        return "SdB"
    if clues.counter:
        return "Cuisine / Salon / Séjour"
    if clues.fixture_m2 > 0:
        return "WC"
    return "Garage" if clues.garage_door else ""


def _shaped_name(clues: RoomClues) -> str:
    """Name told by the doors, windows and shape of an empty room.

    Parameters
    ----------
    clues : RoomClues
        What the drawing shows of the room.

    Returns
    -------
    str
        The name.
    """
    if clues.outside_door and clues.area_m2 < 12.0:
        return "Entrée"
    if clues.doors >= 3 and (clues.width_m < 2.0 or clues.windows == 0):
        return "Dgt"
    if clues.windows == 0 and clues.area_m2 < 7.0:
        return "Cellier"
    return "Chambre" if clues.area_m2 < 25.0 else "Séjour"


def covered_names(
    covered: np.ndarray, chords: np.ndarray, exterior: np.ndarray, scale: float
) -> dict[int, str]:
    """Name of each covered space: a porch if an outside door opens on it, else a terrace.

    Parameters
    ----------
    covered : numpy.ndarray
        Covered space index per pixel, from 1.
    chords : numpy.ndarray
        Door chords, from :func:`archlux.data.raster_marks.door_chords`.
    exterior : numpy.ndarray
        Pixels outside the building, covered spaces included.
    scale : float
        Pixels per metre.

    Returns
    -------
    dict of int to str
        Name per covered space index.
    """
    to_outside = ndi.distance_transform_edt(~exterior)
    outer = np.zeros_like(chords)
    for part, box in _components(chords, 1):
        if to_outside[_middle(box)] <= _EXTERIOR_WALL_M * scale:
            outer[box] |= part
    near = ndi.binary_dilation(outer, iterations=max(1, int(_PORCH_DOOR_M * scale)))
    served = set(np.unique(covered[near]).tolist())
    return {int(i): "Porche" if i in served else "Terrasse" for i in np.unique(covered) if i}


def _middle(box: tuple[slice, slice]) -> tuple[int, int]:
    """Middle pixel of a box.

    Parameters
    ----------
    box : (slice, slice)
        Rows and columns.

    Returns
    -------
    (int, int)
        Row and column.
    """
    return (box[0].start + box[0].stop) // 2, (box[1].start + box[1].stop) // 2


def _components(mask: np.ndarray, join: int) -> list[tuple[np.ndarray, tuple[slice, slice]]]:
    """Connected strokes of ``mask``, strokes closer than ``join`` pixels being one.

    Parameters
    ----------
    mask : numpy.ndarray
        Boolean ink mask.
    join : int
        Largest gap closed, in pixels.

    Returns
    -------
    list of (numpy.ndarray, (slice, slice))
        Each stroke's mask, cropped to its box, and the box.
    """
    grouped, _ = ndi.label(ndi.binary_dilation(mask, np.ones((join, join), bool)))
    parts = np.where(mask, grouped, 0)
    return [
        (parts[box] == index, box)
        for index, box in enumerate(ndi.find_objects(parts), start=1)
        if box is not None
    ]


def _owner(regions: np.ndarray, box: tuple[slice, slice], part: np.ndarray) -> int:
    """Region holding most of the pixels around a stroke's centre.

    Parameters
    ----------
    regions : numpy.ndarray
        Region index per pixel.
    box : (slice, slice)
        Box of the stroke.
    part : numpy.ndarray
        Stroke mask in its box.

    Returns
    -------
    int
        The region index, 0 if the stroke lies outside every region.
    """
    rows, cols = np.nonzero(part)
    row, col = box[0].start + int(rows.mean()), box[1].start + int(cols.mean())
    window = regions[max(0, row - 2) : row + 3, max(0, col - 2) : col + 3]
    counts = np.bincount(window.ravel())
    counts[0] = 0
    return int(np.argmax(counts)) if counts.max() else 0


def _touching(
    regions: np.ndarray, part: np.ndarray, box: tuple[slice, slice], reach: int
) -> set[int]:
    """Regions within ``reach`` pixels of a stroke.

    Parameters
    ----------
    regions : numpy.ndarray
        Region index per pixel.
    part : numpy.ndarray
        Stroke mask in its box.
    box : (slice, slice)
        Box of the stroke.
    reach : int
        Distance, in pixels.

    Returns
    -------
    set of int
        Indices of the regions reached.
    """
    height, width = regions.shape
    r0, c0 = max(0, box[0].start - reach), max(0, box[1].start - reach)
    r1, c1 = min(height, box[0].stop + reach), min(width, box[1].stop + reach)
    canvas = np.zeros((r1 - r0, c1 - c0), bool)
    canvas[box[0].start - r0 : box[0].stop - r0, box[1].start - c0 : box[1].stop - c0] = part
    grown = ndi.binary_dilation(canvas, np.ones((2 * reach + 1,) * 2, bool))
    return {int(i) for i in np.unique(regions[r0:r1, c0:c1][grown]) if i}


def _middle_third(
    part: np.ndarray, box: tuple[slice, slice]
) -> tuple[np.ndarray, tuple[slice, slice]]:
    """Middle third of a stroke along its longer side.

    Parameters
    ----------
    part : numpy.ndarray
        Stroke mask in its box.
    box : (slice, slice)
        Box of the stroke.

    Returns
    -------
    tuple of (numpy.ndarray, (slice, slice))
        The trimmed mask and its box.
    """
    axis = 0 if part.shape[0] >= part.shape[1] else 1
    length = part.shape[axis]
    lo, hi = length // 3, max(length // 3 + 1, 2 * length // 3)
    trimmed = part[lo:hi] if axis == 0 else part[:, lo:hi]
    span = slice(box[axis].start + lo, box[axis].start + hi)
    return trimmed, ((span, box[1]) if axis == 0 else (box[0], span))


def _side_m(box: tuple[slice, slice], scale: float) -> tuple[float, float]:
    """Short and long side of a box, in metres.

    Parameters
    ----------
    box : (slice, slice)
        The box.
    scale : float
        Pixels per metre.

    Returns
    -------
    tuple of float
        ``(short, long)``.
    """
    short, long = sorted((box[0].stop - box[0].start, box[1].stop - box[1].start))
    return short / scale, long / scale


def _short_strokes(mask: np.ndarray, max_px: float) -> np.ndarray:
    """Strokes of ``mask`` shorter than ``max_px``: the dashes.

    Parameters
    ----------
    mask : numpy.ndarray
        Ink mask.
    max_px : float
        Longest dash, in pixels.

    Returns
    -------
    numpy.ndarray
        Boolean mask of the dashes.
    """
    short = np.zeros_like(mask)
    for part, box in _components(mask, 1):
        if max(box[0].stop - box[0].start, box[1].stop - box[1].start) < max_px:
            short[box] |= part
    return short


def _car_rooms(dashes: np.ndarray, regions: np.ndarray, scale: float) -> set[int]:
    """Rooms with a car drawn in them: green dashes spread over a car's footprint.

    Parameters
    ----------
    dashes : numpy.ndarray
        Short green strokes.
    regions : numpy.ndarray
        Room index per pixel.
    scale : float
        Pixels per metre.

    Returns
    -------
    set of int
        Indices of the rooms.
    """
    rooms = set()
    for index in np.unique(regions[dashes]):
        rows, cols = np.nonzero(dashes & (regions == index))
        if index and rows.size:
            short, long = sorted((np.ptp(rows) / scale, np.ptp(cols) / scale))
            if short >= _CAR_M[0] and long >= _CAR_M[1]:
                rooms.add(int(index))
    return rooms


def _green_clues(
    green: np.ndarray, pale: np.ndarray, regions: np.ndarray, scale: float
) -> tuple[set[int], dict[int, int]]:
    """Rooms closed by a garage door, and windows per room.

    Parameters
    ----------
    green : numpy.ndarray
        Green ink mask (windows, door leaves, garage doors).
    pale : numpy.ndarray
        Pale green ink mask, which holds the dashes of drawn cars.
    regions : numpy.ndarray
        Room index per pixel.
    scale : float
        Pixels per metre.

    Returns
    -------
    tuple
        Indices of the rooms with a garage door, and window count per room index.
    """
    garages: set[int] = set()
    windows: dict[int, int] = {}
    reach = max(2, int(0.25 * scale))
    # dashes (a car drawn in the garage) would join the garage door into a frame
    garages |= _car_rooms(_short_strokes(pale, _DASH_M * scale), regions, scale)
    for part, box in _components(green, 3):
        short, long = _side_m(box, scale)
        rooms = _touching(regions, part, box, reach)
        if long >= _GARAGE_DOOR_M and short < 0.1:
            garages |= rooms
        elif short >= 0.12 and long >= 0.4:
            for index in rooms:
                windows[index] = windows.get(index, 0) + 1
    return garages, windows


def _ink_clues(
    fixtures: np.ndarray, blue: np.ndarray, regions: np.ndarray, scale: float
) -> tuple[dict[int, float], set[int]]:
    """Largest fixture per room, and the rooms with a kitchen counter.

    Parameters
    ----------
    fixtures : numpy.ndarray
        Sanitary fixture ink.
    blue : numpy.ndarray
        Blue ink (door swings, counters).
    regions : numpy.ndarray
        Room index per pixel.
    scale : float
        Pixels per metre.

    Returns
    -------
    tuple
        Fixture box area per room index, and the indices of rooms with a counter.
    """
    largest: dict[int, float] = {}
    for part, box in _components(fixtures, 5):
        short, long = _side_m(box, scale)
        index = _owner(regions, box, part)
        if index and long >= 0.25:
            largest[index] = max(largest.get(index, 0.0), short * long)
    counters = {
        _owner(regions, box, part)
        for part, box in _components(blue, 3)
        if _side_m(box, scale)[1] >= _COUNTER_M
    }
    return largest, counters - {0}


def _door_clues(
    chords: np.ndarray, exterior: np.ndarray, regions: np.ndarray, scale: float
) -> tuple[dict[int, int], set[int]]:
    """Doors per room, and the rooms with a door to the outside.

    A door is to the outside when it stands in an exterior wall: its middle is no
    farther from the outside than an exterior wall is thick. Its chord may lie on the
    outer face of that wall, so the room it opens is looked for across the wall.

    Parameters
    ----------
    chords : numpy.ndarray
        Door chords, from :func:`~archlux.data.raster_marks.door_chords`.
    exterior : numpy.ndarray
        Pixels outside the building, covered spaces included.
    regions : numpy.ndarray
        Interior room index per pixel, walls excluded.
    scale : float
        Pixels per metre.

    Returns
    -------
    tuple of (dict of int to int, set of int)
        Door count per room index, and the indices of rooms with an outside door.
    """
    exterior_wall = _EXTERIOR_WALL_M * scale
    to_outside = ndi.distance_transform_edt(~exterior)
    doors: dict[int, int] = {}
    outside: set[int] = set()
    for part, box in _components(chords, 1):
        is_outer = bool(to_outside[_middle(box)] <= exterior_wall)
        if is_outer:  # across the wall from its middle only, not past its jambs
            rooms = _touching(regions, *_middle_third(part, box), int(exterior_wall))
        else:
            rooms = _touching(regions, part, box, max(4, int(0.12 * scale)))
        for index in rooms:
            doors[index] = doors.get(index, 0) + 1
        if is_outer:
            outside |= rooms
    return doors, outside


def unlabelled_names(
    regions: np.ndarray,
    unnamed: list[int],
    marks: dict[str, np.ndarray],
    scale: float,
) -> dict[int, str]:
    """Names of the unlabelled rooms, guessed from the drawing.

    Parameters
    ----------
    regions : numpy.ndarray
        Interior room index per pixel, walls excluded.
    unnamed : list of int
        Indices of the rooms to name.
    marks : dict of str to numpy.ndarray
        Masks ``fixtures``, ``blue``, ``green``, ``pale_green``, ``chords`` and
        ``outside``.
    scale : float
        Pixels per metre.

    Returns
    -------
    dict of int to str
        Name per room index. With no counter drawn, the largest room that is not a
        garage is the living room.
    """
    fixtures, counters = _ink_clues(marks["fixtures"], marks["blue"], regions, scale)
    garages, windows = _green_clues(marks["green"], marks["pale_green"], regions, scale)
    doors, outside = _door_clues(marks["chords"], marks["outside"], regions, scale)
    sizes = np.bincount(regions.ravel(), minlength=max(unnamed, default=0) + 1)
    depth = ndi.distance_transform_edt(regions > 0)
    widths = ndi.maximum(depth, regions, index=np.arange(len(sizes)))
    names = {}
    for index in unnamed:
        clues = RoomClues(
            area_m2=float(sizes[index]) / scale**2,
            width_m=2.0 * float(widths[index]) / scale,
            fixture_m2=fixtures.get(index, 0.0),
            counter=index in counters,
            garage_door=index in garages,
            windows=windows.get(index, 0),
            doors=doors.get(index, 0),
            outside_door=index in outside,
        )
        names[index] = guess_name(clues)
    if not counters:
        rest = [i for i in unnamed if names[i] not in ("Garage", "WC", "SdB")]
        if rest:
            names[max(rest, key=lambda i: sizes[i])] = "Cuisine / Salon / Séjour"
    return names
