"""Technical ducts drawn as a small box crossed by an X."""

from __future__ import annotations

import numpy as np

from archlux.data.raster_plans import read_raster
from archlux.data.raster_shafts import SHAFT_LABEL, crossed_boxes

WALL = (60, 60, 60)
SCALE = 50.0  # pixels per metre


def _line(rgb: np.ndarray, a: tuple[int, int], b: tuple[int, int]) -> None:
    for t in np.linspace(0, 1, 400):
        rgb[round(a[0] + t * (b[0] - a[0])), round(a[1] + t * (b[1] - a[1]))] = WALL


def _house(cross: bool, gap: bool = False) -> np.ndarray:
    """A 6 x 4 m room and, against its top right corner, a 0.6 x 1.4 m duct."""
    rgb = np.full((260, 380, 3), 255, np.uint8)
    rgb[20:28, 20:340] = WALL
    rgb[220:228, 20:340] = WALL
    rgb[20:228, 20:28] = WALL
    rgb[20:228, 332:340] = WALL
    rgb[28:100, 300:304] = WALL  # the duct's side
    rgb[96:100, 300:332] = WALL  # its bottom
    if cross:
        _line(rgb, (28, 304), (95, 331))
        _line(rgb, (95, 304), (28, 331))
    if gap:
        rgb[50:60, 305:331] = 255  # a label written over the cross breaks its strokes
    return rgb


def _ink(rgb: np.ndarray) -> np.ndarray:
    return np.all(rgb == WALL, axis=2)


def test_a_box_crossed_by_an_x_is_found() -> None:
    boxes = crossed_boxes(_ink(_house(cross=True)), SCALE)
    assert len(boxes) == 1
    rows, cols = boxes[0]
    assert (rows.start, rows.stop, cols.start, cols.stop) == (28, 96, 304, 332)


def test_an_empty_box_or_a_room_is_not_a_duct() -> None:
    assert crossed_boxes(_ink(_house(cross=False)), SCALE) == []


def test_a_cross_broken_by_text_is_still_found() -> None:
    assert len(crossed_boxes(_ink(_house(cross=True, gap=True)), SCALE)) == 1


def test_read_raster_keeps_the_duct_as_a_shaft() -> None:
    reading = read_raster(_house(cross=True), px_per_m=SCALE)
    assert SHAFT_LABEL in reading.names
    duct = reading.names.index(SHAFT_LABEL) + 1
    assert np.sum(reading.rooms_px == duct) / SCALE**2 < 1.5
    types = {room.id: room.type for room in reading.drawn.plan.rooms}
    assert "shaft" in types.values()
