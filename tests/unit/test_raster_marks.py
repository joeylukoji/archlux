"""Marks drawn on builder plans: door leaves and swings, dashes, covered spaces, naming."""

from __future__ import annotations

import numpy as np
import pytest

from archlux.data.raster_marks import (
    blue_ink,
    covered_spaces,
    dashes,
    door_chords,
    door_leaves,
    thin_strays,
)
from archlux.data.raster_plans import read_raster
from archlux.data.raster_typing import RoomClues, covered_names, guess_name

GREEN = (31, 154, 60)
SWING = (27, 42, 128)


def _canvas(height: int = 120, width: int = 160) -> np.ndarray:
    return np.full((height, width, 3), 255, np.uint8)


def _arc(rgb: np.ndarray, hinge: tuple[int, int], radius: int, quadrant: tuple[int, int]) -> None:
    """Quarter circle centred on ``hinge``, in the quadrant of signs ``(dr, dc)``."""
    for t in np.linspace(0, np.pi / 2, 4 * radius):
        r = hinge[0] + quadrant[0] * round(radius * np.sin(t))
        c = hinge[1] + quadrant[1] * round(radius * np.cos(t))
        rgb[r, c] = SWING


def test_thin_strays_keeps_walls_and_returns_dimension_lines() -> None:
    barrier = np.zeros((60, 100), bool)
    barrier[10:16, 5:95] = True  # wall, 6 px
    barrier[40, 5:95] = True  # dimension line, 1 px
    strays = thin_strays(barrier)
    assert strays[40, 5:95].all()
    assert not strays[10:16].any()


def test_dashes_keeps_short_strokes_only() -> None:
    rgb = _canvas()
    for c in range(10, 100, 20):
        rgb[20:22, c : c + 12] = 120  # dashes, pale enough to pass for grey
    rgb[60:62, 10:150] = 0  # a long line
    rgb[90:92, 30:32] = 0  # a dot
    found = dashes(rgb, min_len_px=6, max_len_px=30)
    assert found[20:22, 10:22].all()
    assert not found[60].any()
    assert not found[90].any()


def test_door_leaves_tells_a_leaf_from_a_garage_door() -> None:
    rgb = _canvas()
    rgb[20:26, 0:40] = 0
    rgb[20:26, 100:160] = 0
    rgb[21:25, 40:100] = GREEN  # spans the gap: a garage door
    rgb[26:66, 60:63] = GREEN  # hangs from the garage door, free end: a leaf
    barrier = rgb.min(axis=-1) < 200
    leaves = door_leaves(rgb, barrier, max_thick_px=4)
    assert leaves[30:60, 60:63].all()
    assert not leaves[21:25, 45:55].any()


def test_door_chords_closes_the_opening_a_swing_sweeps() -> None:
    rgb = _canvas()
    rgb[60:66, 0:50] = 0  # wall, hinge side
    rgb[60:66, 90:160] = 0  # wall, far jamb
    _arc(rgb, (63, 50), 40, (1, 1))  # hinge at the wall end, swings into the room below
    barrier = rgb.min(axis=-1) < 100
    blue = blue_ink(rgb)
    chords = door_chords(blue, barrier & ~blue, min_px=10, max_px=60)
    assert chords[61:66, 55:85].any(axis=0).all()


def test_covered_spaces_finds_the_porch_outlined_by_dashes() -> None:
    footprint = np.zeros((120, 160), bool)
    footprint[10:70, 10:150] = True
    barrier = np.zeros_like(footprint)
    barrier[10:70, 10:150] = True
    barrier[16:64, 16:144] = False
    outline = np.zeros_like(footprint)
    for c in range(30, 110, 10):
        outline[100:102, c : c + 6] = True  # front dashes
    for r in range(70, 100, 10):
        outline[r : r + 6, 30:32] = True
        outline[r : r + 6, 110:112] = True
    spaces = covered_spaces(outline, barrier, footprint, gap_px=5, min_side_px=9)
    assert spaces.max() == 1
    assert spaces[85, 70] == 1
    assert spaces[85, 130] == 0


@pytest.mark.parametrize(
    ("clues", "name"),
    [
        (RoomClues(25.0, 4.0, 0.0, True, False, 2, 1, False), "Cuisine / Salon / Séjour"),
        (RoomClues(6.0, 2.2, 0.9, False, False, 1, 1, False), "SdB"),
        (RoomClues(1.6, 0.9, 0.2, False, False, 0, 1, False), "WC"),
        (RoomClues(30.0, 5.0, 0.0, False, True, 0, 1, False), "Garage"),
        (RoomClues(5.0, 1.8, 0.0, False, False, 0, 2, True), "Entrée"),
        (RoomClues(6.0, 1.1, 0.0, False, False, 0, 4, False), "Dgt"),
        (RoomClues(4.5, 2.0, 0.0, False, False, 0, 1, False), "Cellier"),
        (RoomClues(12.0, 3.0, 0.0, False, False, 1, 1, False), "Chambre"),
        (RoomClues(30.0, 5.0, 0.0, False, False, 2, 2, False), "Séjour"),
    ],
)
def test_guess_name_reads_what_the_room_holds(clues: RoomClues, name: str) -> None:
    assert guess_name(clues) == name


def test_covered_names_calls_a_space_with_a_door_a_porch() -> None:
    covered = np.zeros((50, 100), int)
    covered[10:40, 5:45] = 1
    covered[10:40, 55:95] = 2
    exterior = np.zeros((50, 100), bool)
    exterior[6:, :50] = True  # facade at row 6 on the left, at row 9 on the right
    exterior[9:, 50:] = True
    chords = np.zeros((50, 100), bool)
    chords[3:5, 15:30] = True  # the entrance, in the facade, 0.6 m from the first space
    chords[3:5, 60:75] = True  # an inner door, as near the second space but deep inside
    assert covered_names(covered, chords, exterior, scale=10.0) == {1: "Porche", 2: "Terrasse"}


def _house_with_porch() -> np.ndarray:
    """Two 4 m x 3 m rooms at 50 px/m, the front door under a dashed porch."""
    rgb = np.full((330, 460, 3), 255, np.uint8)
    rgb[20:26, 20:440] = 0
    rgb[174:180, 20:440] = 0
    rgb[20:180, 20:26] = 0
    rgb[20:180, 434:440] = 0
    rgb[20:180, 227:233] = 0
    rgb[90:130, 227:233] = 255  # inner door
    rgb[174:180, 80:125] = 255  # front door, 0.9 m
    _arc(rgb, (177, 80), 44, (-1, 1))  # swings into the room
    for c in range(40, 200, 18):
        rgb[278:281, c : c + 10] = SWING  # porch front, dashed
    for r in range(180, 278, 18):
        rgb[r : r + 10, 40:43] = SWING
        rgb[r : r + 10, 198:201] = SWING
    return rgb


def test_raster_reader_sets_a_porch_beside_the_rooms() -> None:
    labels = [(120, 60, "Chambre 1"), (330, 100, "Bureau")]
    reading = read_raster(_house_with_porch(), labels=labels, px_per_m=50, door_px=50, wall_px=8)
    assert sorted(r.type for r in reading.drawn.plan.rooms) == ["bedroom", "office"]
    assert [kind for _, kind, _ in reading.drawn.exterior] == ["porch"]
    assert reading.drawn.exterior[0][2] == pytest.approx(3.2 * 2.0, rel=0.25)
