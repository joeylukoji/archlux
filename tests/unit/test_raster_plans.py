"""Reading raster plans: an image's rooms, and a generator's overlapping boxes."""

from __future__ import annotations

import numpy as np
import pytest

import archlux as ax
from archlux.data.generated_boxes import read_boxes
from archlux.data.plan_labels import french_house_regulation
from archlux.data.raster_plans import read_raster
from archlux.errors import InvalidInput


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


def _walled_image() -> np.ndarray:
    """The two rooms of ``_two_room_image`` with the door walled up."""
    rgb = _two_room_image()
    rgb[90:130, 227:233] = 0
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


def test_scale_is_estimated_from_the_declared_areas() -> None:
    labels = [(120, 100, "Chambre 1 S 12,00 m2"), (330, 100, "Bureau S 12,00 m2")]
    reading = read_raster(_two_room_image(), labels=labels, door_px=50, wall_px=8)
    assert reading.px_per_m == pytest.approx(50, rel=0.05)


@pytest.mark.parametrize(
    ("rgb", "kwargs", "argument"),
    [
        (np.zeros((10, 10)), {}, "rgb"),  # not an RGB image
        (np.full((50, 50, 3), 255, np.uint8), {"px_per_m": 50}, "rgb"),  # nothing drawn
        (_two_room_image(), {"labels": [(120, 100, "Chambre 1")]}, "px_per_m"),  # no scale
    ],
)
def test_raster_reader_refuses_what_it_cannot_read(rgb, kwargs, argument: str) -> None:
    with pytest.raises(InvalidInput) as refused:
        read_raster(rgb, **kwargs)
    assert refused.value.field == argument


def test_an_unlabelled_room_without_a_door_is_kept_and_typed() -> None:
    reading = read_raster(_walled_image(), labels=[(120, 100, "Chambre 1")], px_per_m=50, wall_px=8)
    rooms = sorted(reading.drawn.plan.rooms, key=lambda r: r.x)
    assert rooms[0].type == "bedroom"
    assert [r.area for r in rooms] == pytest.approx([12.75, 12.75], abs=0.01)


@pytest.mark.xfail(
    strict=True,
    reason="known bug: _merge_fragments takes an unlabelled room behind a door for a "
    "corridor fragment and merges it into its labelled neighbour",
)
def test_an_unlabelled_room_behind_a_door_is_kept() -> None:
    reading = read_raster(
        _two_room_image(), labels=[(120, 100, "Chambre 1")], px_per_m=50, door_px=50, wall_px=8
    )
    assert len(reading.drawn.plan.rooms) == 2


def test_a_notch_narrower_than_the_rule_goes_to_the_neighbour() -> None:
    # The bedroom box stops 0.3 m short of the left wall: the living room keeps a
    # 0.3 m x 0.6 m notch that no fused-room seam can see.
    outline = [(0.0, 0.0), (6.0, 0.0), (6.0, 4.0), (0.0, 4.0)]
    rooms = [("living_room", (0.0, 0.0, 6.0, 4.0)), ("bedroom", (0.3, 0.0, 6.0, 1.6))]
    drawn = read_boxes(rooms, outline, regulation=french_house_regulation(min_width=0.5))
    bedroom = [r for r in drawn.plan.rooms if r.type == "bedroom"]
    assert min(r.x for r in bedroom) == pytest.approx(0.0, abs=1e-6)
    certificate = _legalize(drawn)
    assert certificate.geometry.valid, certificate.geometry.violations


def test_boxes_that_miss_the_outline_are_refused() -> None:
    outline = [(0.0, 0.0), (8.0, 0.0), (8.0, 6.0), (0.0, 6.0)]
    with pytest.raises(InvalidInput):
        read_boxes([("bedroom", (20.0, 20.0, 30.0, 30.0))], outline)


def test_keep_outline_keeps_the_generated_outline_exactly() -> None:
    outline = [(0.0, 0.0), (8.0, 0.0), (8.0, 6.03), (0.0, 6.03)]
    rooms = [("bedroom", (0.0, 0.0, 4.0, 6.0)), ("bathroom", (4.0, 0.0, 8.3, 6.0))]
    drawn = read_boxes(rooms, outline, keep_outline=True)
    assert drawn.ctx.outline == tuple(outline)


def test_two_labels_in_one_region_are_split_at_the_neck() -> None:
    rgb = _two_room_image()
    rgb[60:140, 227:233] = 255  # an opening wider than door_px: not bridged
    labels = [(120, 100, "Chambre 1"), (330, 100, "Bureau")]
    reading = read_raster(rgb, labels=labels, px_per_m=50, door_px=50, wall_px=8)
    rooms = sorted(reading.drawn.plan.rooms, key=lambda r: r.x)
    assert [r.type for r in rooms] == ["bedroom", "office"]
    assert [r.area for r in rooms] == pytest.approx([12.75, 12.75], abs=0.01)


def test_an_unlabelled_room_with_a_fixture_is_named_from_it() -> None:
    rgb = _walled_image()
    cyan = (120, 210, 210)  # a toilet bowl's outline, 0.4 m x 0.6 m
    rgb[80:110, 320:322] = rgb[80:110, 340:342] = cyan
    rgb[80:82, 320:342] = rgb[108:110, 320:342] = cyan
    reading = read_raster(rgb, labels=[(120, 100, "Chambre 1")], px_per_m=50, wall_px=8)
    assert reading.names == ("Chambre 1", "WC")


def test_an_unlabelled_room_with_a_car_drawn_in_dashes_is_a_garage() -> None:
    rgb = _walled_image()
    for y in range(50, 150, 12):
        for x in range(260, 410, 14):
            rgb[y : y + 2, x : x + 6] = (40, 170, 60)
    reading = read_raster(rgb, labels=[(120, 100, "Chambre 1")], px_per_m=50, wall_px=8)
    assert reading.names == ("Chambre 1", "Garage")


def test_a_box_covered_by_smaller_boxes_disappears() -> None:
    outline = [(0.0, 0.0), (8.0, 0.0), (8.0, 6.0), (0.0, 6.0)]
    rooms = [
        ("living_room", (0.0, 0.0, 8.0, 6.0)),
        ("bedroom", (0.0, 0.0, 4.0, 6.0)),
        ("bathroom", (4.0, 0.0, 8.0, 6.0)),
    ]
    drawn = read_boxes(rooms, outline, regulation=french_house_regulation(min_width=0.5))
    assert sorted(r.type for r in drawn.plan.rooms) == ["bathroom", "bedroom"]
