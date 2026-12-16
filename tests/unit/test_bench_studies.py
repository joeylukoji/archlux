"""The experiment code moved into ``archlux.bench`` (tech-debt D3).

The scripts that call these functions are run in full by ``tests/test_experiments.py``
and fingerprinted by ``make check-results``; here each function is pinned on a small
input, including the branches a full run never takes.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import pytest

import archlux as ax
from archlux.bench.ablation_study import calibrated_ensemble, run_ablation_study
from archlux.bench.orientation import (
    QUAD_OUTLINE,
    SweepPoint,
    harmonic_summary,
    orientation_sweep,
    quad_plan,
)
from archlux.bench.rooms_study import run_rooms_study
from archlux.bench.validity import FIELDS, repair_check, validity_rows
from archlux.data.synthetic import b1_context, generate_corpus
from archlux.errors import Infeasible
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.split_flux import SplitFluxOracle

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def corpus() -> dict[str, ax.Plan]:
    return generate_corpus(2, seed=17)


def test_b1_context_takes_an_orientation_and_can_drop_the_minimum_areas(
    corpus: dict[str, ax.Plan],
) -> None:
    plan = next(iter(corpus.values()))
    ctx = b1_context(plan, orientation=ax.Orientation(90.0), min_areas=False)
    assert ctx.orientation == ax.Orientation(90.0)
    assert ctx.regulation.min_areas == ()
    assert ctx.structure.load_bearing_walls[0].load_bearing
    assert b1_context(plan).orientation == ax.Orientation(0.0)
    assert b1_context(plan).regulation.min_areas


def test_validity_rows_cover_every_amplitude_and_tiling_mode(
    corpus: dict[str, ax.Plan],
) -> None:
    rows = list(validity_rows(corpus, ax.legalize, seed=17, amplitudes=(0.1,)))
    assert len(rows) == 2 * 2
    assert [r["pavage"] for r in rows[:2]] == [False, True]
    assert all(set(r) <= set(FIELDS) for r in rows)
    repaired = [r for r in rows if r["outcome"] == "repaired"]
    assert repaired
    assert all(r["status"] == "ok" and "max_displacement_m" in r for r in repaired)


def test_a_failed_repair_has_no_displacement_and_names_its_error(
    corpus: dict[str, ax.Plan],
) -> None:
    plan = next(iter(corpus.values()))

    def refuse(*_args: object, **_kwargs: object) -> ax.Plan:
        raise Infeasible("no plan for this test")

    row = repair_check(plan, b1_context(plan), refuse, plan_id="p", tiling=False)
    assert row["valid_after"] is False
    assert "max_displacement_m" not in row
    assert row["status"] != "ok"
    assert row["validator_valid"] is False
    assert row["evidence"] == "-"


def test_the_quad_plan_tiles_its_outline() -> None:
    plan = quad_plan()
    assert plan.outline == QUAD_OUTLINE
    assert sorted(r.id for r in plan.rooms) == ["ne", "nw", "se", "sw"]
    assert sum(r.w * r.h for r in plan.rooms) == pytest.approx(12.0 * 9.0)


def test_the_orientation_sweep_measures_the_move_from_l1() -> None:
    reg = ax.Regulation((), 1.0)
    points = orientation_sweep(
        quad_plan(), reg, ax.legalize, AnalyticSurrogate(), azimuths=(0, 120, 240)
    )
    assert [p.deg for p in points] == [0, 120, 240]
    assert all(p.moved >= 0.0 for p in points)
    amplitude, peak, r2 = harmonic_summary(points)
    assert amplitude >= 0.0
    assert 0.0 <= peak < 360.0
    assert r2 <= 1.0


def test_the_harmonic_summary_finds_a_pure_cosine() -> None:
    plan = quad_plan()
    moves = {d: 2.0 + 3.0 * math.cos(math.radians(d - 90)) for d in range(0, 360, 45)}
    points = [SweepPoint(d, plan, m) for d, m in moves.items()]
    amplitude, peak, r2 = harmonic_summary(points)
    assert amplitude == pytest.approx(3.0)
    assert peak == pytest.approx(90.0)
    assert r2 == pytest.approx(1.0)


def test_the_ablation_study_writes_its_four_files(tmp_path: Path) -> None:
    run_ablation_study(
        tmp_path, ax.legalize_trace, n_plans=2, n_inits=1, command="test", k=2, pool=8, cal=20
    )
    for name in ("ablations_raw.csv", "ablations_ensemble_raw.csv", "ablations.md"):
        assert (tmp_path / name).stat().st_size > 0, name
    manifest = json.loads((tmp_path / "ablations_manifest.json").read_text(encoding="utf-8"))
    assert manifest["parameters"]["ensemble_k"] == 2
    assert "## Uncertainty penalty with a varying sigma_hat" in (
        tmp_path / "ablations.md"
    ).read_text(encoding="utf-8")


def test_the_rooms_study_writes_its_four_files(tmp_path: Path) -> None:
    run_rooms_study(
        tmp_path, ax.legalize, n_sources=100, repetitions=1, command="test", k=2, pool=8
    )
    with (tmp_path / "j5_rooms_raw.csv").open(encoding="utf-8") as handle:
        assert list(csv.DictReader(handle))
    assert (tmp_path / "j5_ensemble_raw.csv").stat().st_size > 0
    summary = (tmp_path / "j5_rooms.md").read_text(encoding="utf-8")
    assert "## 2. Per plan, bootstrap ensemble of 2 DenseSurrogate" in summary
    manifest = json.loads((tmp_path / "j5_rooms_manifest.json").read_text(encoding="utf-8"))
    assert set(manifest["runs"]) == {"rooms", "ensemble"}


def test_the_ablation_ensemble_is_the_same_on_every_run() -> None:
    first = calibrated_ensemble(SplitFluxOracle(), seed=17, k=2, pool=8, cal=20)
    second = calibrated_ensemble(SplitFluxOracle(), seed=17, k=2, pool=8, cal=20)
    assert first[1] == second[1]


def test_the_published_ablation_ensemble_matches_the_code() -> None:
    """``results/ablations.md`` was left stale once when ``DenseSurrogate.fit`` changed.

    Its ``q_ensemble`` is a fingerprint of the bootstrap ensemble: this test fails as soon
    as the surrogate's training moves without ``experiments/ablations.py`` being rerun.
    """
    manifest = json.loads((ROOT / "results" / "ablations_manifest.json").read_text("utf-8"))
    params = manifest["parameters"]
    _, q_ens = calibrated_ensemble(
        SplitFluxOracle(),
        seed=manifest["seed"],
        k=params["ensemble_k"],
        pool=params["ensemble_pool"],
        cal=params["ensemble_calibration"],
    )
    assert q_ens == pytest.approx(params["q_ensemble"], rel=1e-9)
