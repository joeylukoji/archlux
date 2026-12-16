"""Reading drawn plans: labels, SVG, raster images, and the fixes they exposed."""

from __future__ import annotations

import numpy as np
import pytest
from shapely.geometry import Polygon

import archlux as ax
from archlux.data.plan_labels import declared_area, french_house_regulation, room_type_of
from archlux.data.plan_polygons import RawRoom, assemble_drawn_plan
from archlux.data.raster_plans import read_boxes, read_raster
from archlux.data.svg_plans import read_svg_text
from archlux.errors import InvalidInput, InvariantViolation, UnsupportedInput
from archlux.geom.grid_repair import _merge_thin_strips
from archlux.geom.rectilinear import decompose, seam_floor
from archlux.geom.rectilinear_widest import widest_partition


def _legalize(drawn):
    out = ax.legalize(drawn.plan, drawn.ctx, tiling=True, merges=drawn.merges)
    assert out.certificate is not None
    return out.certificate


# --- labels -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Chambre 1", "bedroom"),
        ("Cuisine / Salon / Séjour", "living_kitchen"),
        ("SDB", "bathroom"),
        ("WC", "wc"),
        ("Dgt", "hallway"),
        ("Terrasse couverte", "terrace"),
        ("Garage", "garage"),
    ],
)
def test_french_labels_map_to_room_types(label: str, expected: str) -> None:
    assert room_type_of(label) == expected


def test_declared_area_reads_a_french_decimal_comma() -> None:
    assert declared_area("Chambre 1 S 12,16 m2") == pytest.approx(12.16)
    assert declared_area("Chambre 1") is None


def test_french_regulation_sets_the_requested_width() -> None:
    assert french_house_regulation(min_width=0.7).min_width == 0.7


# --- widest partition -------------------------------------------------------------

# A T-shaped hallway whose conventional cut leaves a 0.19 m sliver.
_T = Polygon(
    [(0, 0), (1.2, 0), (1.2, 2.0), (3.0, 2.0), (3.0, 3.2), (-1.81, 3.2), (-1.81, 2.0), (0, 2.0)]
)


def test_widest_partition_avoids_the_sliver_of_the_convention() -> None:
    parts = widest_partition(_T, max_rectangles=4)
    narrowest = min(min(p.bounds[2] - p.bounds[0], p.bounds[3] - p.bounds[1]) for p in parts)
    assert narrowest >= 1.0
    assert sum(p.area for p in parts) == pytest.approx(_T.area)


def test_decompose_rejects_an_unknown_strategy() -> None:
    with pytest.raises(InvariantViolation):
        decompose(_T, strategy="random")


def test_seam_floor_keeps_a_short_drawn_seam() -> None:
    l_room = Polygon([(0, 0), (3, 0), (3, 0.28), (4, 0.28), (4, 3), (0, 3)])
    room = decompose(l_room, strategy="widest")
    assert seam_floor(room, 0.6) <= 0.6


# --- thin strips ------------------------------------------------------------------


def test_a_five_centimetre_strip_no_room_owns_is_merged() -> None:
    lines = [0.0, 4.30, 4.35, 8.0]
    borders = [(0, 1), (2, 3)]
    merged, new_borders, _ = _merge_thin_strips(lines, borders, {0, 3}, 0.6)
    assert len(merged) == 3
    assert new_borders[0][1] == new_borders[1][0]


def test_a_thin_strip_owned_by_a_room_is_kept() -> None:
    lines = [0.0, 4.30, 4.35, 8.0]
    borders = [(0, 1), (1, 2), (2, 3)]
    merged, _, _ = _merge_thin_strips(lines, borders, {0, 3}, 0.6)
    assert merged == lines


# --- polygons and SVG -------------------------------------------------------------

_SVG = """<svg xmlns="http://www.w3.org/2000/svg" data-unit="cm">
  <g id="rooms">
    <polygon points="0,0 500,0 500,300 300,300 300,600 0,600" data-label="Séjour S 24,00 m2"/>
    <rect x="500" y="0" width="300" height="300" data-label="Chambre 1"/>
    <rect x="300" y="300" width="500" height="300" data-label="Cuisine"/>
  </g>
</svg>"""


def test_svg_l_room_is_fused_and_certified() -> None:
    drawn = read_svg_text(_SVG)
    assert len(drawn.merges) == 1
    assert drawn.room_area(drawn.merges[0].id) == pytest.approx(24.0)
    certificate = _legalize(drawn)
    assert certificate.geometry.valid
    assert certificate.geometry.max_displacement == pytest.approx(0.0, abs=1e-6)


def test_svg_without_rooms_is_refused() -> None:
    with pytest.raises(InvalidInput):
        read_svg_text('<svg xmlns="http://www.w3.org/2000/svg"><rect width="1" height="1"/></svg>')


def test_svg_curves_are_refused() -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg">'
        '<path d="M0 0 C 1 1 2 2 3 0 Z" data-label="WC"/></svg>'
    )
    with pytest.raises(UnsupportedInput):
        read_svg_text(svg)


def test_an_enclosed_patio_stays_in_the_tiling() -> None:
    ring = [(0, 0), (9, 0), (9, 9), (0, 9)]
    rooms = [
        RawRoom("south", "Séjour", ((0, 0), (9, 0), (9, 3), (0, 3))),
        RawRoom("west", "Chambre 1", ((0, 3), (3, 3), (3, 6), (0, 6))),
        RawRoom("patio", "Patio", ((3, 3), (6, 3), (6, 6), (3, 6))),
        RawRoom("east", "Chambre 2", ((6, 3), (9, 3), (9, 6), (6, 6))),
        RawRoom("north", "Garage", ((0, 6), (9, 6), (9, 9), (0, 9))),
    ]
    drawn = assemble_drawn_plan(rooms, outline=tuple(ring))
    assert "patio" in {r.id for r in drawn.plan.rooms}
    assert drawn.exterior == ()


def test_only_exterior_spaces_is_refused() -> None:
    with pytest.raises(InvalidInput):
        assemble_drawn_plan([RawRoom("t", "Terrasse", ((0, 0), (3, 0), (3, 3), (0, 3)))])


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
