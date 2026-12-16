"""Reading raster plans: an image's rooms, and a generator's overlapping boxes."""

from __future__ import annotations

import numpy as np
import pytest

import archlux as ax
from archlux.data.generated_boxes import read_boxes
from archlux.data.plan_labels import french_house_regulation
from archlux.data.raster_plans import read_raster


def _legalize(drawn):
    out = ax.legalize(drawn.plan, drawn.ctx, tiling=True, merges=drawn.merges)
    assert out.certificate is not None
    return out.certificate


# --- raster -----------------------------------------------------------------------


def _two_room_image() -> np.ndarray:
    """Two rooms of 4 m x 3 m at 50 px/m, a 6 px wall between them, a door gap."""
    rgb = np.full((200, 460, 3), 255, np.uint8)
    rgb[20:26, 20:440] = 0
    rgb[174:180, 20:440] = 0
    rgb[20:180, 20:26] = 0
    rgb[20:180, 434:440] = 0
    rgb[20:180, 227:233] = 0
    rgb[90:130, 227:233] = 255  # door
    return rgb


def test_raster_reader_finds_both_rooms_and_their_labels() -> None:
    labels = [(120, 100, "Chambre 1"), (330, 100, "Bureau")]
    reading = read_raster(_two_room_image(), labels=labels, px_per_m=50, door_px=50, wall_px=8)
    types = sorted(r.type for r in reading.drawn.plan.rooms)
    assert types == ["bedroom", "office"]
    assert _legalize(reading.drawn).geometry.valid


def test_overlapping_generated_boxes_are_arbitrated_into_a_tiling() -> None:
    outline = [(0.0, 0.0), (8.0, 0.0), (8.0, 6.0), (0.0, 6.0)]
    rooms = [
        ("living_room", (0.0, 0.0, 5.5, 6.2)),  # overflows the outline
        ("bedroom", (4.5, 2.5, 8.0, 6.0)),  # overlaps the living room
        ("bathroom", (5.0, 0.0, 7.6, 2.4)),  # leaves a gap at the right
    ]
    drawn = read_boxes(rooms, outline, regulation=french_house_regulation(min_width=0.5))
    assert sorted({r.type for r in drawn.plan.rooms}) == ["bathroom", "bedroom", "living_room"]
    assert sum(r.area for r in drawn.plan.rooms) == pytest.approx(48.0, abs=0.5)
    assert _legalize(drawn).geometry.valid
