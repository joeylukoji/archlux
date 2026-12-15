"""Swiss Dwellings labels and the split by site (`docs/data/msd.md`, milestone 7).

The real simulations are not redistributed: each test writes the few rows it needs.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

import archlux as ax
from archlux.data.loaders import (
    DEFAULT_SUN_COLUMN,
    MSDApartment,
    label,
    load_sd_labels,
    split_by_site,
)
from archlux.errors import InvariantViolation

_HEADER = f"apartment_id,area_id,layout_area,{DEFAULT_SUN_COLUMN}\n"


def _csv(path: Path, body: str, header: str = _HEADER) -> Path:
    path.write_text(header + body, encoding="utf-8")
    return path


def _apartment(id: str, *, site: str = "s", areas: tuple[str, ...] = ()) -> MSDApartment:
    room = ax.Room(id="r", type="living_room", x=0.0, y=0.0, w=3.0, h=3.0)
    plan = ax.Plan(rooms=(room,), walls=(), openings=(), outline=())
    context = ax.Context(
        structure=ax.Structure(load_bearing_walls=()),
        regulation=ax.Regulation(min_areas={}, min_width=0.0),
        orientation=0.0,
    )
    return MSDApartment(
        id=id,
        plan=plan,
        context=context,
        merges=(),
        straightening_angle=0.0,
        site_id=site,
        source_areas=areas,
    )


# --- load_sd_labels -----------------------------------------------------------------


def test_reads_a_bare_csv_and_normalizes_float_area_ids(tmp_path: Path) -> None:
    path = _csv(tmp_path / "simulations.csv", "a1,3.0,12.5,0.8\na1,4,0,0.2\n")
    table = load_sd_labels(path)
    assert table == {("a1", "3"): (0.8, 12.5), ("a1", "4"): (0.2, 0.0)}


def test_skips_rows_whose_value_is_not_a_number(tmp_path: Path) -> None:
    path = _csv(tmp_path / "simulations.csv", "a1,1,10,nope\na1,2,10,0.5\n")
    assert list(load_sd_labels(path)) == [("a1", "2")]


def test_reads_the_csv_inside_the_zenodo_zip(tmp_path: Path) -> None:
    archive = tmp_path / "swiss-dwellings.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("data/simulations.csv", _HEADER + "a1,1,10,0.5\n")
    assert load_sd_labels(archive) == {("a1", "1"): (0.5, 10.0)}


def test_refuses_a_zip_without_simulations(tmp_path: Path) -> None:
    archive = tmp_path / "other.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("readme.txt", "nothing")
    with pytest.raises(InvariantViolation, match=r"no simulations\.csv"):
        load_sd_labels(archive)


def test_refuses_a_missing_file(tmp_path: Path) -> None:
    with pytest.raises(InvariantViolation, match="simulations not found"):
        load_sd_labels(tmp_path / "absent.csv")


def test_refuses_an_unknown_column(tmp_path: Path) -> None:
    path = _csv(tmp_path / "simulations.csv", "a1,1,10,0.5\n")
    with pytest.raises(InvariantViolation, match="column 'other' missing"):
        load_sd_labels(path, column="other")


def test_refuses_a_file_with_no_usable_row(tmp_path: Path) -> None:
    path = _csv(tmp_path / "simulations.csv", "a1,1,10,x\n")
    with pytest.raises(InvariantViolation, match="no simulation read"):
        load_sd_labels(path)


# --- label --------------------------------------------------------------------------


def test_label_is_the_area_weighted_mean() -> None:
    labels = {("a", "1"): (1.0, 10.0), ("a", "2"): (0.0, 30.0)}
    assert label(_apartment("a", areas=("1", "2")), labels) == pytest.approx(0.25)


def test_label_is_none_without_source_areas() -> None:
    assert label(_apartment("a"), {("a", "1"): (1.0, 1.0)}) is None


def test_label_is_none_below_the_coverage_threshold() -> None:
    labels = {("a", "1"): (1.0, 10.0)}
    apartment = _apartment("a", areas=("1", "2"))
    assert label(apartment, labels) is None
    assert label(apartment, labels, min_coverage=0.5) == pytest.approx(1.0)


def test_label_is_none_when_nothing_matches_or_weights_are_zero() -> None:
    apartment = _apartment("a", areas=("1",))
    assert label(apartment, {}, min_coverage=0.0) is None
    assert label(apartment, {("a", "1"): (1.0, 0.0)}) is None


# --- split_by_site ------------------------------------------------------------------


def _corpus(n_sites: int, per_site: int = 2) -> list[MSDApartment]:
    return [
        _apartment(f"{s}-{k}", site=f"site{s}") for s in range(n_sites) for k in range(per_site)
    ]


def test_split_never_puts_one_site_in_two_parts() -> None:
    train, calibration, test = split_by_site(_corpus(10), seed=17)
    sites = [{a.site_id for a in part} for part in (train, calibration, test)]
    assert all(sites) and not (sites[0] & sites[1] or sites[0] & sites[2] or sites[1] & sites[2])
    assert len(train) + len(calibration) + len(test) == 20


def test_split_is_reproducible_and_seed_dependent() -> None:
    corpus = _corpus(12)
    first = split_by_site(corpus, seed=3)
    assert split_by_site(corpus, seed=3) == first
    assert any(split_by_site(corpus, seed=s) != first for s in range(4, 10))


def test_split_keeps_one_test_site_when_parts_round_up() -> None:
    _, _, test = split_by_site(_corpus(3), seed=0, parts=(0.5, 0.45, 0.05))
    assert test


@pytest.mark.parametrize(
    ("corpus", "parts", "message"),
    [
        ([], (0.6, 0.2, 0.2), "empty corpus"),
        ([_apartment("a", site="")], (0.6, 0.2, 0.2), "missing site_id"),
        ([_apartment("a")], (0.0, 0.5, 0.5), "invalid parts"),
        ([_apartment("a")], (0.5, 0.2, 0.2), "invalid parts"),
        ([_apartment("a"), _apartment("b", site="t")], (0.6, 0.2, 0.2), "2 site"),
    ],
)
def test_split_refuses_what_it_cannot_split(
    corpus: list[MSDApartment], parts: tuple[float, float, float], message: str
) -> None:
    with pytest.raises(InvariantViolation, match=message):
        split_by_site(corpus, seed=0, parts=parts)
