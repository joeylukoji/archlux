"""Reading drawn plans: French labels, room polygons and SVG drawings."""

from __future__ import annotations

import pytest

import archlux as ax
from archlux.data.plan_labels import declared_area, french_house_regulation, room_type_of
from archlux.data.plan_polygons import RawRoom, assemble_drawn_plan
from archlux.data.svg_plans import read_svg, read_svg_text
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


# --- SVG: transforms, paths, labels, refusals -------------------------------------

_NS = 'xmlns="http://www.w3.org/2000/svg"'


def _areas(drawn) -> list[float]:
    return sorted(round(r.area, 6) for r in drawn.plan.rooms)


def test_svg_group_transforms_scale_and_move_the_rooms() -> None:
    svg = (
        f'<svg {_NS} data-unit="cm"><g transform="translate(1000, 50) scale(2)">'
        '<rect x="0" y="0" width="150" height="150" data-label="Chambre 1"/>'
        '<rect x="150" y="0" width="150" height="150" data-label="Bureau"/>'
        "</g></svg>"
    )
    drawn = read_svg_text(svg)
    assert _areas(drawn) == [9.0, 9.0]  # 1.5 m x 2 = 3 m sides


def test_svg_axis_aligned_matrix_is_accepted() -> None:
    svg = (
        f'<svg {_NS}><g transform="matrix(2 0 0 2 10 10)">'
        '<rect width="2" height="1.5" data-label="Chambre 1"/></g></svg>'
    )
    assert _areas(read_svg_text(svg)) == [12.0]


@pytest.mark.parametrize("transform", ["rotate(30)", "skewX(10)", "matrix(0 1 -1 0 0 0)"])
def test_svg_rotations_and_skews_are_refused(transform: str) -> None:
    svg = f'<svg {_NS}><g transform="{transform}"><rect width="3" height="3"/></g></svg>'
    with pytest.raises(UnsupportedInput):
        read_svg_text(svg)


def test_svg_relative_path_commands_draw_the_room() -> None:
    svg = f'<svg {_NS}><path d="m 0 0 h 4 v 3 l -4 0 z" data-label="Chambre 1"/></svg>'
    assert _areas(read_svg_text(svg)) == [12.0]


def test_svg_label_is_read_from_a_text_inside_the_room() -> None:
    svg = (
        f'<svg {_NS}><g transform="translate(0, 0)">'
        '<rect width="4" height="3"/><rect x="4" width="3" height="3"/>'
        '<text x="2" y="1.5">Chambre 1</text><text x="5.5" y="1.5">WC</text>'
        "</g></svg>"
    )
    assert sorted(r.type for r in read_svg_text(svg).plan.rooms) == ["bedroom", "wc"]


@pytest.mark.parametrize(
    "svg",
    [
        "<svg",  # not well formed
        f'<html {_NS}><rect width="3" height="3"/></html>',  # not an svg root
        f'<svg {_NS} data-unit="ft"><rect width="3" height="3"/></svg>',  # unknown unit
    ],
)
def test_svg_malformed_documents_are_refused(svg: str) -> None:
    with pytest.raises(InvalidInput):
        read_svg_text(svg)


def test_read_svg_reads_a_file(tmp_path) -> None:
    path = tmp_path / "plan.svg"
    path.write_text(_SVG, encoding="utf-8")
    assert _areas(read_svg(path)) == _areas(read_svg_text(_SVG))


# --- polygons: fallbacks and notes -------------------------------------------------


def test_an_unknown_label_is_typed_room_with_a_note() -> None:
    drawn = assemble_drawn_plan([RawRoom("x", "Atelier vélo", ((0, 0), (4, 0), (4, 3), (0, 3)))])
    assert [r.type for r in drawn.plan.rooms] == ["room"]
    assert any("no known room name" in note for note in drawn.notes)


def test_a_slanted_room_falls_back_to_its_bounding_box() -> None:
    slanted = ((0, 0), (4, 0), (4, 3), (1, 3))  # one diagonal edge, far from an axis
    drawn = assemble_drawn_plan([RawRoom("s", "Chambre 1", slanted)])
    assert _areas(drawn) == [12.0]
    assert any("not rectilinear" in note for note in drawn.notes)


def test_a_room_with_too_many_rectangles_falls_back_to_its_bounding_box() -> None:
    stairs = ((0, 0), (4, 0), (4, 1), (3, 1), (3, 2), (2, 2), (2, 3), (0, 3))
    drawn = assemble_drawn_plan([RawRoom("z", "Chambre 1", stairs)], max_rectangles=2)
    assert _areas(drawn) == [12.0]
    assert any("bounding box used" in note for note in drawn.notes)
