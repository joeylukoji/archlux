"""``experiments/p63_baselines.py`` end to end on a synthetic Swiss Dwellings zip."""

from __future__ import annotations

import csv
import io
import json
import runpy
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import box

ROOT = Path(__file__).resolve().parents[1]
SUN = "sun_201803211200_mean"


def _tables(n_sites: int = 24, per_site: int = 3) -> tuple[str, str]:
    rng = np.random.default_rng(0)
    geometry, simulation = io.StringIO(), io.StringIO()
    g = csv.writer(geometry)
    s = csv.writer(simulation)
    g.writerow(["apartment_id", "site_id", "area_id", "entity_type", "entity_subtype", "geometry"])
    s.writerow(["apartment_id", "area_id", "layout_area", SUN])
    for k in range(n_sites * per_site):
        apartment, site = f"{k}", f"{k // per_site}"
        w1, w2 = rng.uniform(2.0, 6.0, size=2)
        for area_id, shape in (
            (f"{10 * k}", box(0, 0, w1, 4)),
            (f"{10 * k + 1}", box(w1, 0, w1 + w2, 3)),
        ):
            g.writerow([apartment, site, area_id, "area", "ROOM", shape.wkt])
            lit = area_id.endswith("0")
            value = (2.0 if lit else 0.5) + 0.1 * shape.area + rng.normal(0, 0.2)
            s.writerow([apartment, area_id, f"{shape.area:.3f}", f"{value:.4f}"])
        g.writerow([apartment, site, "", "opening", "WINDOW", box(0.5, -0.1, 1.5, 0.1).wkt])
    return geometry.getvalue(), simulation.getvalue()


@pytest.fixture
def sd_zip(tmp_path: Path) -> Path:
    path = tmp_path / "swiss-dwellings-v3.0.0.zip"
    geometry, simulation = _tables()
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("geometries.csv", geometry)
        archive.writestr("simulations.csv", simulation)
    return path


def test_the_p63_experiment_writes_its_three_files(
    sd_zip: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    monkeypatch.chdir(ROOT)
    argv = ["p63_baselines.py", str(sd_zip), str(out), "50", "3"]
    monkeypatch.setattr(sys, "argv", argv)
    runpy.run_path(str(ROOT / "experiments" / "p63_baselines.py"), run_name="__main__")
    with (out / "p63_baselines_raw.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert set(rows[0]) == {"model", "apartment", "site", "room", "area", "target", "prediction"}
    assert len({r["model"] for r in rows}) == 5
    # LF only, as git stores it: otherwise the manifest's SHA-256 never matches the commit.
    assert b"\r" not in (out / "p63_baselines_raw.csv").read_bytes()
    page = (out / "p63_baselines.md").read_text(encoding="utf-8")
    for needle in (
        "floor area alone",
        "perceptron with openings",
        "Nadeau",
        "Verdict",
        "Deviations from the preregistration",
        "shortfall",
    ):
        assert needle in page
    manifest = json.loads((out / "p63_baselines_manifest.json").read_text(encoding="utf-8"))
    assert manifest["seed"] == 17
    restricted = [f for f in manifest["files"] if not f["redistributable"]]
    assert [Path(f["path"]).name for f in restricted] == [sd_zip.name]
