"""Reading drawn plans: French labels, room polygons and SVG drawings."""

from __future__ import annotations

import pytest

import archlux as ax
from archlux.data.plan_labels import declared_area, french_house_regulation, room_type_of
from archlux.data.plan_polygons import RawRoom, assemble_drawn_plan
from archlux.data.svg_plans import read_svg_text
from archlux.errors import InvalidInput, UnsupportedInput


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
