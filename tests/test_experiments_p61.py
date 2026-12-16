"""The 6.1 per-room experiment runs, writes the preregistered files, and tests honestly."""

from __future__ import annotations

import csv
import json
import runpy
import sys
from pathlib import Path

import pytest

from archlux.bench.per_room_study import (
    B9_PLANS,
    RAW_COLUMNS,
    draw_order,
    load_generated_plans,
    train_per_room,
)

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "results" / "p61_inputs.json"


def test_the_p61_experiment_runs_on_two_plans(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(ROOT)  # the inputs are read from results/p61_inputs.json
    monkeypatch.setattr(sys, "argv", ["p61_per_room.py", str(tmp_path), "2"])
    runpy.run_path(str(ROOT / "experiments" / "p61_per_room.py"), run_name="__main__")
    with (tmp_path / "p61_per_room_raw.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert tuple(rows[0]) == RAW_COLUMNS
    assert {row["arm"] for row in rows} == {"plan", "area_mean", "soft_min", "share_above"}
    assert len(rows) == 2 * 8 * 4
    page = (tmp_path / "p61_per_room.md").read_text(encoding="utf-8")
    assert "Deviations from the preregistration" in page
    assert "exact McNemar" in page
    manifest = json.loads((tmp_path / "p61_per_room_manifest.json").read_text(encoding="utf-8"))
    assert manifest["seed"] == 17
    assert manifest["parameters"]["min_width_m"] == 0.90


def test_the_draw_excludes_the_b9_plans_and_is_seeded() -> None:
    names = list(load_generated_plans(INPUTS))
    assert len(names) == 148
    order = draw_order(names)
    assert not set(order) & B9_PLANS
    assert len(order) == len(names) - len(B9_PLANS)
    assert order == draw_order(names)


def test_the_per_room_surrogate_is_trained_before_any_optimisation() -> None:
    model = train_per_room(n_sources=20)
    assert model.surrogate.scale > 0.0
    assert model.n_rooms == 20 * 4 * 4
    assert model.threshold > 0.0
