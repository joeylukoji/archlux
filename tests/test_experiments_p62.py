"""6.2 Radiance validation: the committed tables follow from the committed raw files.

No Radiance here: ``analyze`` and ``summary.py`` only read ``plans.json`` and ``runs.jsonl``.
"""

from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "experiments" / "p62_radiance"
RESULTS = ROOT / "results" / "p62_radiance"

pytest.importorskip("pandas")
pytest.importorskip("scipy")


@pytest.fixture(scope="module")
def scripts():
    sys.path.insert(0, str(SCRIPTS))
    try:
        import ranking_optimisation
        import skies_reliability
        import summary

        yield ranking_optimisation, skies_reliability, summary
    finally:
        sys.path.remove(str(SCRIPTS))


def test_the_committed_files_match_their_checksums() -> None:
    for line in (RESULTS / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = line.split(maxsplit=1)
        data = (RESULTS / name.lstrip("*")).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest, name


def test_the_tables_are_rebuilt_from_the_raw_runs(tmp_path: Path, scripts) -> None:
    v3, v4, summary = scripts
    for run in ("v3", "v4"):
        (tmp_path / run).mkdir()
        for name in ("plans.json", "runs.jsonl"):
            shutil.copy(RESULTS / run / name, tmp_path / run / name)
    v3.analyze(tmp_path / "v3")
    v4.analyze(tmp_path / "v4")
    summary.main(tmp_path)
    for name in (
        "v3/report.md",
        "v3/optimisation.csv",
        "v4/report.md",
        "v4/readings.csv",
        "summary.md",
    ):
        assert (tmp_path / name).read_bytes() == (RESULTS / name).read_bytes(), name


def test_readings_weight_each_sensor_by_the_floor_area_it_stands_for(scripts) -> None:
    _, v4, _ = scripts
    run = {"x": [0.0, 0.0, 2.0, 2.0, 2.0, 0.0, 4.0, 2.0]}  # rooms of 4 and 8 m2
    result = {"mean": 250.0, "sensors": [400.0, 100.0, 500.0, 500.0], "owner": [0, 0, 1, 1]}
    r = v4.readings(run, result)
    assert r["total"] == pytest.approx(250.0 * 12.0)
    assert r["lit_area"] == pytest.approx(2.0 + 8.0)  # half of room 0, all of room 1
    assert r["lit_fraction"] == pytest.approx(10.0 / 12.0)


def test_harmonic_peak_finds_the_azimuth_of_a_cosine(scripts) -> None:
    *_, summary = scripts
    deg = np.linspace(0.0, 350.0, 36)
    values = 1.0 + 0.4 * np.cos(np.radians(deg - 120.0))
    peak, amplitude = summary.harmonic_peak(values, deg)
    assert peak == pytest.approx(120.0, abs=1e-6)
    assert amplitude == pytest.approx(0.4, abs=1e-9)


def test_relative_gap_floors_the_denominator(scripts) -> None:
    *_, summary = scripts
    assert summary.relative_gap([1.0, 3.0], [2.0, 0.0]).tolist() == [0.5, 3.0e9]
