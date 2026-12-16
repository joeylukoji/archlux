"""Swiss Dwellings geometry read per room, without the MSD join (PLAN.md 6.3)."""

from __future__ import annotations

import csv
import io
import math
import zipfile
from pathlib import Path

import numpy as np
import pytest
from shapely import affinity
from shapely.geometry import Polygon, box

from archlux.data.loaders import split_by_site
from archlux.data.sd_rooms import SDApartment, load_sd_rooms
from archlux.errors import InvariantViolation

HEADER = [
    "apartment_id",
    "site_id",
    "building_id",
    "floor_id",
    "unit_id",
    "area_id",
    "entity_type",
    "entity_subtype",
    "geometry",
]
ANGLE = 30.0


def _turn(shape: Polygon) -> str:
    return str(affinity.rotate(shape, ANGLE, origin=(0.0, 0.0)).wkt)


def _rows() -> list[list[str]]:
    # An L-shaped living room (area 22) and a 3 x 3 bedroom, a shaft, a window on the
    # south facade of the bedroom, all turned by 30 degrees; a second apartment with
    # no room at all.
    living = Polygon([(0, 0), (4, 0), (4, 5), (2, 5), (2, 6), (0, 6)])
    bedroom = box(4.0, 0.0, 7.0, 3.0)
    window = box(5.0, -0.1, 6.5, 0.1)
    shaft = box(7.0, 0.0, 7.5, 0.5)
    base = ["a1", "s1", "b1", "f1", "u1"]
    return [
        [*base, "101.0", "area", "LIVING_ROOM", _turn(living)],
        [*base, "102", "area", "BEDROOM", _turn(bedroom)],
        [*base, "103", "area", "SHAFT", _turn(shaft)],
        [*base, "", "opening", "WINDOW", _turn(window)],
        [*base, "", "separator", "WALL", _turn(box(0.0, -0.2, 7.0, 0.0))],
        ["a2", "s2", "b2", "f2", "u2", "", "opening", "WINDOW", _turn(window)],
    ]


def _csv(header: list[str]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows(_rows())
    return buffer.getvalue()


@pytest.fixture
def sd_zip(tmp_path: Path) -> Path:
    path = tmp_path / "swiss-dwellings.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("swiss-dwellings-v3.0.0/geometries.csv", _csv(HEADER))
    return path


def test_reads_rooms_with_their_area_and_ids(sd_zip: Path) -> None:
    apartments = list(load_sd_rooms(sd_zip))
    assert [a.id for a in apartments] == ["a1"]
    flat = apartments[0]
    assert isinstance(flat, SDApartment)
    assert flat.site_id == "s1"
    assert flat.area_ids == ("101", "102")
    areas = [r.area for r in flat.rooms]
    assert areas == pytest.approx([22.0, 9.0])


def test_the_plan_is_straightened_and_the_angle_kept(sd_zip: Path) -> None:
    flat = next(iter(load_sd_rooms(sd_zip)))
    assert math.isclose(flat.orientation.deg % 90.0, ANGLE, abs_tol=1e-6)
    bedroom = flat.rooms[1]
    assert (bedroom.w, bedroom.h) == pytest.approx((3.0, 3.0))


def test_a_window_becomes_a_full_width_opening_on_its_own_segment(sd_zip: Path) -> None:
    flat = next(iter(load_sd_rooms(sd_zip)))
    assert len(flat.openings) == 1
    opening = flat.openings[0]
    wall = flat.walls[0]
    assert (opening.wall_id, opening.s, opening.relative_width) == (wall.id, 0.5, 1.0)
    assert wall.length == pytest.approx(1.5)


def test_the_vector_is_four_fields_per_room(sd_zip: Path) -> None:
    flat = next(iter(load_sd_rooms(sd_zip)))
    x = flat.vector()
    assert x.shape == (8,)
    np.testing.assert_allclose(x[6] * x[7], 9.0)


def test_a_bare_csv_with_a_geom_column_is_read(tmp_path: Path) -> None:
    path = tmp_path / "geometries.csv"
    path.write_text(_csv([*HEADER[:-1], "geom"]), encoding="utf-8")
    assert [a.id for a in load_sd_rooms(path)] == ["a1"]


def test_missing_file_or_archive_without_geometries_is_refused(tmp_path: Path) -> None:
    with pytest.raises(InvariantViolation):
        list(load_sd_rooms(tmp_path / "absent.zip"))
    empty = tmp_path / "empty.zip"
    with zipfile.ZipFile(empty, "w") as archive:
        archive.writestr("simulations.csv", "a,b\n")
    with pytest.raises(InvariantViolation):
        list(load_sd_rooms(empty))


def test_split_by_site_accepts_swiss_dwellings_apartments(sd_zip: Path) -> None:
    flat = next(iter(load_sd_rooms(sd_zip)))
    many = [
        SDApartment(
            id=f"a{k}",
            site_id=f"s{k}",
            area_ids=flat.area_ids,
            rooms=flat.rooms,
            walls=flat.walls,
            openings=flat.openings,
            orientation=flat.orientation,
        )
        for k in range(5)
    ]
    train, calib, test = split_by_site(many, seed=0)
    assert len(train) + len(calib) + len(test) == 5
