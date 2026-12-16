"""Doors and windows read on builder plans, and set again on corrected walls."""

from __future__ import annotations

import numpy as np
import pytest
from shapely.geometry import box

from archlux.data.raster_marks import Swing, green_ink, on_leaf, swing_chords
from archlux.data.raster_openings import DrawnOpening, place_opening
from archlux.data.raster_plans import read_raster

GREEN = (31, 154, 60)
SWING = (27, 42, 128)
WALL = (60, 60, 60)


def _arc(rgb: np.ndarray, hinge: tuple[int, int], radius: int, quadrant: tuple[int, int]) -> None:
    for t in np.linspace(0, np.pi / 2, 4 * radius):
        r = hinge[0] + quadrant[0] * round(radius * np.sin(t))
        c = hinge[1] + quadrant[1] * round(radius * np.cos(t))
        rgb[r, c] = SWING


def _swing() -> Swing:
    # hinge at (60, 50): one side runs down the column, the other along the row
    return Swing(hinge=(60, 50), ends=((100, 50), (60, 90)), walls=(True, True), arc=(85, 75))


def test_on_leaf_needs_the_whole_side_inked() -> None:
    green = np.zeros((140, 140), bool)
    green[60:100, 49:52] = True  # the leaf, down the column
    green[66:70, 84:96] = True  # another door's leaf, grazing the far end of the row side
    assert on_leaf(_swing(), 0, green)
    assert not on_leaf(_swing(), 1, green)


def test_swing_chords_leaves_the_leaf_side_open_when_both_sides_touch_walls() -> None:
    green = np.zeros((140, 140), bool)
    green[60:100, 49:52] = True
    chords = swing_chords([_swing()], np.zeros((140, 140), bool), green)
    assert chords[58:63, 55:85].any()  # the opening, along the row, is closed
    assert not chords[65:95, 47:54].any()  # the leaf side stays open


def test_place_opening_keeps_the_hinge_and_fits_the_shared_wall() -> None:
    door = DrawnOpening("door", (1, 2), ((3.6, 3.05), (2.8, 3.05)), 1)
    ends = place_opening(door, box(0, 0, 4, 3.2), box(2, 3.2, 6, 6))
    assert ends is not None
    assert np.ravel(ends) == pytest.approx([3.6, 3.2, 2.8, 3.2])
    narrow = place_opening(door, box(0, 0, 4, 3.2), box(3.85, 3.2, 6, 6))
    assert narrow is None  # 0.15 m of shared wall: no door fits


def _two_rooms() -> np.ndarray:
    """Two rooms, 50 px/m: a door with its leaf and swing between them, a window on top."""
    rgb = np.full((240, 420, 3), 255, np.uint8)
    rgb[20:28, 20:400] = WALL
    rgb[212:220, 20:400] = WALL
    rgb[20:220, 20:28] = WALL
    rgb[20:220, 392:400] = WALL
    rgb[28:110, 207:212] = WALL  # partition, above the door
    rgb[150:212, 207:212] = WALL  # and below it
    rgb[109:112, 212:252] = GREEN  # leaf, hinged at the top jamb, opening to the right
    _arc(rgb, (110, 212), 40, (1, 1))
    rgb[20:28, 80:150] = GREEN  # window frame in the top wall
    return rgb


def test_read_raster_finds_the_door_and_the_window() -> None:
    labels = [(110, 120, "Chambre 1"), (300, 120, "Bureau")]
    reading = read_raster(_two_rooms(), labels=labels, px_per_m=50, door_px=50, wall_px=10)
    kinds = sorted(o.kind for o in reading.openings)
    assert kinds == ["door", "window"]
    door = next(o for o in reading.openings if o.kind == "door")
    window = next(o for o in reading.openings if o.kind == "window")
    assert sorted(door.rooms) == [1, 2]
    assert door.width == pytest.approx(0.8, abs=0.15)
    assert 0 in window.rooms
    assert window.width == pytest.approx(1.4, abs=0.15)


def test_green_ink_is_what_tells_leaves_apart() -> None:
    assert green_ink(_two_rooms())[110, 230]
