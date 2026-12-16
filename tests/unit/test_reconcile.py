"""The paper's numbers stay pinned to the raw rows of ``results/`` (metric non-regression).

If a raw file changes, a published number moves: these tests fail before the paper is
left quoting a figure nothing produces any more.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from archlux.bench.reconcile import reconcile, to_json, to_markdown
from archlux.bench.stats import cluster_bootstrap_proportion
from archlux.errors import InvariantViolation

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"


@pytest.fixture(scope="module")
def claims():  # type: ignore[no-untyped-def]
    return {(c.bench, c.quantity): c for c in reconcile(RESULTS)}


def test_b1_counts_cases_not_legalize_calls(claims) -> None:  # type: ignore[no-untyped-def]
    claim = claims["B1", "number of corrected cases"]
    assert claim.verdict == "article_wrong"
    assert claim.recomputed.startswith("270 cases")


@pytest.mark.parametrize(
    ("key", "fragment"),
    [
        (("B1", "legalize alone valid after"), "122/270 (45.2 %)"),
        (("B4", "coverage, exchangeable"), "89.8 % mean"),
        (("B4", "coverage, selected"), "87.8 % mean"),
        (("B6", "legalize / tiling / fallback valid after"), "35.9 % / 93.0 % / 93.9 %"),
        (("B8", "repaired at B=16 (tiling)"), "145/740 (19.6 %)"),
        (("B9", "median surrogate gain (IQR; range)"), "17.2 %"),
        (("B9", "variants saturating the 3.0 m radius / at the 0.50 m floor"), "36/48 ; 20/48"),
    ],
)
def test_published_numbers_are_recomputed_from_raw_rows(claims, key, fragment) -> None:  # type: ignore[no-untyped-def]
    assert fragment in claims[key].recomputed


def test_unverifiable_timing_is_not_marked_consistent(claims) -> None:  # type: ignore[no-untyped-def]
    assert claims["B9", "timing: 160 runs (20 plans x 8 azimuths), 160/160 valid"].verdict == (
        "cannot_verify"
    )


def test_committed_reconciliation_matches_a_fresh_one() -> None:
    fresh = to_json(reconcile(RESULTS))
    committed = json.loads((RESULTS / "reconciliation.json").read_text(encoding="utf-8"))
    assert committed == fresh
    assert to_markdown(reconcile(RESULTS)) in (RESULTS / "RECONCILIATION.md").read_text(
        encoding="utf-8"
    )


def test_cluster_bootstrap_is_wider_than_rows_when_clusters_are_homogeneous() -> None:
    # 10 clusters of 10 identical outcomes: the effective sample is 10, not 100.
    ok = [i < 50 for i in range(100)]
    groups = [str(i // 10) for i in range(100)]
    ci = cluster_bootstrap_proportion(ok, groups, seed=1)
    assert ci.value == 0.5
    assert ci.high - ci.low > 0.3  # Wilson on 100 rows would give about 0.19


def test_cluster_bootstrap_is_reproducible_and_checks_lengths() -> None:
    ok, groups = [True, False, True], ["a", "b", "c"]
    assert cluster_bootstrap_proportion(ok, groups, seed=3) == cluster_bootstrap_proportion(
        ok, groups, seed=3
    )
    with pytest.raises(InvariantViolation):
        cluster_bootstrap_proportion(ok, groups[:2], seed=3)


@pytest.mark.parametrize(
    ("key", "fragment"),
    [
        (("6.1", "variants with a room at min_width, soft_min"), "46/320 (14.4 %)"),
        (("6.1", "variants with a room at min_width, share_above"), "134/320 (41.9 %)"),
        (("6.1", "variants with a room at min_width, area_mean"), "190/320 (59.4 %)"),
        (("6.4", "coverage, selected (selection_adjusted)"), "91.2 % [88.9 ; 93.5]"),
        (("6.4", "coverage, exchangeable (passive)"), "88.9 % [86.5 ; 91.3]"),
        (("6.6", "mean width difference, random - active"), "+0.026"),
        (("Graph2Plan", "repaired at B=16 (tiling)"), "105/320 (32.8 %)"),
    ],
)
def test_phase6_numbers_are_recomputed_from_raw_rows(claims, key, fragment) -> None:  # type: ignore[no-untyped-def]
    assert fragment in claims[key].recomputed
    assert claims[key].verdict == "consistent"


def test_phase6_summary_only_numbers_are_not_marked_consistent(claims) -> None:  # type: ignore[no-untyped-def]
    claim = claims["Graph2Plan", "certified / every room kept (arbitrated grid)"]
    assert claim.verdict == "cannot_verify"


@pytest.mark.parametrize(
    ("key", "fragment"),
    [
        (("6.5", "valid repairs, guillotine (archlux / grid / MILP)"), "39/40 / 27/40 / 40/40"),
        (("6.5", "cost of the fixed relative order, guillotine"), "+0.200 m"),
        (("6.5", "valid without tiling, 2 x 2 / guillotine"), "37/90 / 0/40"),
    ],
)
def test_repair_baselines_are_recomputed_from_raw_rows(claims, key, fragment) -> None:  # type: ignore[no-untyped-def]
    assert fragment in claims[key].recomputed
    assert claims[key].verdict == "consistent"


@pytest.mark.parametrize(
    ("key", "fragment", "verdict"),
    [
        (("J4", "held-out sign agreement and mean cosine"), "0.93 ; 0.91", "consistent"),
        (("ablations", "fw_surrogate: valid, surrogate / reference gain"), "18/264", "ambiguous"),
        (("J5", "coverage, exchangeable (passive)"), "88.6 % [87.6 ; 89.5]", "consistent"),
        (("J5", "coverage, selected (passive_on_selected)"), "[74.6 ; 77.2]", "ambiguous"),
        (("lab", "rooms under the minimum, before / after; certified"), "67 -> 0", "consistent"),
    ],
)
def test_draft_numbers_are_recomputed_from_raw_rows(claims, key, fragment, verdict) -> None:  # type: ignore[no-untyped-def]
    assert fragment in claims[key].recomputed
    assert claims[key].verdict == verdict


def test_p63_rank_correlations_are_recomputed_from_raw_rows(claims) -> None:  # type: ignore[no-untyped-def]
    claim = claims["6.3", "Spearman rho: perceptron / ensemble / floor area / analytic"]
    assert "+0.711 / +0.763 / +0.526 / +0.395" in claim.recomputed
    assert "12024 rooms, 48 sites" in claim.recomputed
    assert claim.verdict == "consistent"


def test_printed_numbers_must_appear_in_the_recomputed_order() -> None:
    from archlux.bench._reconcile_phase6 import _agree

    assert _agree("+0.711 / +0.763", "+0.711 / +0.763 (12024 rooms)") == "consistent"
    assert _agree("+0.763 / +0.711", "+0.711 / +0.763 (12024 rooms)") == "article_wrong"
    assert _agree("29/39", "on 39 cases; 29/39") == "consistent"
