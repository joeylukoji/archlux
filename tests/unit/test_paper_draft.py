"""The paper draft quotes only numbers recomputed from ``results/`` (PLAN.md 9.2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from archlux.bench.paper_draft import hand_typed_numbers, render
from archlux.bench.reconcile import Claim, reconcile
from archlux.errors import InvariantViolation

ROOT = Path(__file__).resolve().parents[2]
CLAIMS = (
    Claim("B1", "valid", "1/2", "1/2 (50.0 %)", "a.csv", "f", "plan", "consistent"),
    Claim("B1", "timing", "3 ms", "no raw file", "(none)", "f", "run", "cannot_verify"),
    Claim("B2", "cases", "540", "270 cases", "b.csv", "f", "case", "article_wrong", "why"),
)


def test_a_claim_placeholder_becomes_the_recomputed_value() -> None:
    assert render("Valid: {{claim:B1|valid}}.", CLAIMS) == "Valid: 1/2 (50.0 %)."


def test_the_recomputed_value_wins_over_a_wrong_printed_one() -> None:
    assert render("{{claim:B2|cases}}", CLAIMS) == "270 cases"


@pytest.mark.parametrize("text", ["{{claim:B1|missing}}", "{{claim:B1|timing}}", "{{oops}}"])
def test_unknown_unverifiable_or_malformed_placeholders_are_refused(text: str) -> None:
    with pytest.raises(InvariantViolation):
        render(text, CLAIMS)


def test_a_table_placeholder_lists_the_claims_of_a_bench() -> None:
    table = render("{{table:B1}}", CLAIMS)
    assert "| valid | 1/2 (50.0 %) | plan | `a.csv` |" in table
    assert "timing" in table and "cannot_verify" in table


def test_hand_typed_decimals_percentages_and_counts_are_found_outside_placeholders() -> None:
    text = (
        "Rooms of 4 to 8, a 2 x 2 plan, 0.25 m, 30 %, 39/40 valid, {{claim:B1|valid}}, "
        "§9.2, 2026-12-16, parameter `min_width = 0.50`, `n = 3/4`.\n### 7.1 Generated plans\n"
    )
    assert hand_typed_numbers(text) == ["0.25", "30 %", "39/40"]


def test_the_committed_draft_is_a_fresh_render_of_its_template() -> None:
    template = (ROOT / "paper" / "draft" / "PAPER.template.md").read_text(encoding="utf-8")
    assert hand_typed_numbers(template) == []
    fresh = render(template, reconcile(ROOT / "results"))
    assert (ROOT / "paper" / "draft" / "PAPER.md").read_text(encoding="utf-8") == fresh
