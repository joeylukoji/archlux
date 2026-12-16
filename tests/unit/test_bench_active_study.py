"""Preregistration 6.6, active against random acquisition (``experiments/p66_active.py``).

The script runs 959 paired campaigns (16 minutes); here each public function is pinned
on a small input, including the verdict branches a single run takes only one of.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from archlux.bench.active_study import (
    CampaignPair,
    analyse,
    campaign_seed,
    run_active_study,
    run_pairs,
    write_rows,
)
from archlux.light.split_flux import SplitFluxOracle
from archlux.seeds import derive


def _pairs(gains: list[float]) -> list[CampaignPair]:
    return [CampaignPair(k, k, 10.0 + g, 10.0) for k, g in enumerate(gains)]


def test_campaign_seeds_follow_the_preregistration() -> None:
    assert campaign_seed(0) == derive(17, "6.6/0")
    assert campaign_seed(958) == derive(17, "6.6/958")
    assert len({campaign_seed(k) for k in range(959)}) == 959


def test_both_strategies_of_a_pair_share_the_campaign_seed() -> None:
    pairs = run_pairs(2, SplitFluxOracle())
    assert [(p.k, p.seed) for p in pairs] == [(0, campaign_seed(0)), (1, campaign_seed(1))]
    assert all(p.width_random > 0 and p.width_active > 0 for p in pairs)


@pytest.mark.parametrize(
    ("gains", "verdict"),
    [
        ([1.0 + 0.01 * k for k in range(40)], "active narrower"),
        ([-1.0 - 0.01 * k for k in range(40)], "active is worse"),
        ([0.01 * (-1) ** k for k in range(40)], "equivalent"),
        ([3.0 * (-1) ** k + 0.3 for k in range(6)], "no measurable effect"),
    ],
)
def test_the_verdict_follows_the_success_criterion(gains: list[float], verdict: str) -> None:
    result = analyse(_pairs(gains), delta=0.528, seed=1)
    assert result.verdict == verdict
    assert result.n == len(gains)
    assert result.effect.low <= result.effect.value <= result.effect.high
    assert result.wins == sum(g > 0 for g in gains)


def test_a_significant_difference_skips_nothing_but_is_not_called_equivalent() -> None:
    result = analyse(_pairs([1.0 + 0.01 * k for k in range(40)]), delta=0.528, seed=1)
    assert result.wilcoxon_p < 0.05
    assert not result.equivalent


def test_the_raw_file_has_the_preregistered_columns(tmp_path: Path) -> None:
    path = tmp_path / "raw.csv"
    write_rows(path, [CampaignPair(0, 12, 7.5, 6.25)])
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    assert rows == [
        ["k", "seed", "width_random", "width_active"],
        ["0", "12", "7.500000", "6.250000"],
    ]


def test_the_study_writes_its_three_files(tmp_path: Path) -> None:
    result = run_active_study(tmp_path, SplitFluxOracle(), n=3, command="p66 test")
    page = (tmp_path / "p66_active.md").read_text(encoding="utf-8")
    assert "Wilcoxon" in page and "TOST" in page and result.verdict in page
    assert "## Deviations from the preregistration" in page
    assert (tmp_path / "p66_active_raw.csv").read_text(encoding="utf-8").count("\n") == 4
    manifest = json.loads((tmp_path / "p66_active_manifest.json").read_text(encoding="utf-8"))
    assert manifest["seed"] == 17 and manifest["command"] == "p66 test"
    assert manifest["parameters"]["campaigns"] == 3
    assert manifest["parameters"]["delta"] == 0.528
    assert {f["path"].rsplit("/", 1)[-1] for f in manifest["files"]} == {
        "p66_active.md",
        "p66_active_raw.csv",
    }
