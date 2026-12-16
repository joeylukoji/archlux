"""Repair baselines and ablations study (``archlux.bench.repair_study``, PLAN.md 6.5)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import archlux as ax
from archlux.bench.repair_report import summarize_repair
from archlux.bench.repair_study import FIELDS, make_cases, run_case, run_repair_study


def test_cases_cover_both_sets_with_their_clean_source() -> None:
    cases = make_cases(n_two_by_two=2, n_guillotine=2, seed=17)
    assert [c.set for c in cases] == ["two_by_two"] * 2 + ["guillotine"] * 2
    for case in cases:
        assert [r.id for r in case.plan.rooms] == [r.id for r in case.source.rooms]
        assert case.plan != case.source


def test_one_case_runs_every_method_and_every_ablation() -> None:
    case = make_cases(n_two_by_two=1, n_guillotine=0, seed=17)[0]
    rows = run_case(case, ax.legalize, time_limit=1.0)
    keys = {(r["config"], r["method"]) for r in rows}
    for method in ("archlux", "grid_snap", "milp", "milp_order"):
        assert ("main", method) in keys
    for config in ("no_tiling", "budget_0", "budget_16", "min_width_0", "min_width_3", "no_walls"):
        assert (config, "archlux") in keys
    assert ("no_walls", "milp") in keys
    main = {r["method"]: r for r in rows if r["config"] == "main"}
    assert main["archlux"]["valid"] is True
    assert main["archlux"]["validator_valid"] is True
    # valid = exact proof AND independent validator (which also checks the minimum width).
    assert all(r["validator_valid"] is True for r in rows if r["valid"] is True)
    assert main["milp"]["milp_status"] == "optimal"
    # On a 2 x 2 plan the fixed order is the global optimum.
    assert abs(float(str(main["archlux"]["l1_m"])) - float(str(main["milp"]["l1_m"]))) < 1e-6
    assert all(set(r) <= set(FIELDS) for r in rows)
    summary = summarize_repair(rows, seed=17)
    assert "## Cost of the fixed relative order" in summary
    assert "| two_by_two | main | 1 | 1/1 |" in summary


def test_the_study_writes_rows_summary_and_manifest(tmp_path: Path) -> None:
    run_repair_study(
        tmp_path, ax.legalize, n_two_by_two=1, n_guillotine=1, command="test", time_limit=0.5
    )
    with (tmp_path / "p65_repair_baselines_raw.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert tuple(rows[0]) == FIELDS
    assert {r["set"] for r in rows} == {"two_by_two", "guillotine"}
    text = (tmp_path / "p65_repair_baselines.md").read_text(encoding="utf-8")
    assert text.startswith("# Repair baselines and ablations")
    manifest = json.loads((tmp_path / "p65_repair_baselines_manifest.json").read_text("utf-8"))
    assert manifest["seed"] == 17
    assert manifest["parameters"]["n_guillotine"] == 1
