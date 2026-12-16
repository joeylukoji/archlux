"""The 6.4 protocol (``bench.selection_adjusted``) on a small population.

The policy here is a fixed move towards more glazing-facing width, standing in for
``legalize`` so that the test runs in a second; ``experiments/p64_selection.py`` is run
with the real policy by ``tests/test_experiments.py``.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from archlux.bench import selection as sel, selection_adjusted as p64
from archlux.errors import InvariantViolation
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.protocol import Surrogate
from archlux.light.split_flux import SplitFluxOracle
from archlux.seeds import derive
from archlux.types import Orientation


def _policy(model: Surrogate, q_hat: float) -> sel.Policy:
    def move(x: np.ndarray, orientation: Orientation) -> np.ndarray:
        return x + 0.05 * np.sign(model.gradient(x, orientation))

    return move


@pytest.fixture(scope="module")
def run() -> tuple[list[sel.CoverageRow], list[dict[str, object]]]:
    return p64.run_protocol(
        sel.two_room_variants(80, seed=derive(17, "6.4/sources")),
        base=AnalyticSurrogate(),
        oracle=SplitFluxOracle(),
        make_policy=_policy,
        seed=17,
        repetitions=3,
    )


def test_every_procedure_is_measured_on_every_draw(
    run: tuple[list[sel.CoverageRow], list[dict[str, object]]],
) -> None:
    rows, records = run
    assert {(r.procedure, r.repetition) for r in rows} == {
        (p, k) for p in p64.PROCEDURES for k in range(3)
    }
    assert len(records) == 3


def test_the_selected_procedures_see_the_same_kept_plans(
    run: tuple[list[sel.CoverageRow], list[dict[str, object]]],
) -> None:
    rows, records = run
    for k, record in enumerate(records):
        samples = {
            p: [r.sample for r in rows if r.procedure == p and r.repetition == k]
            for p in p64.PROCEDURES
        }
        assert samples["policy"] == samples["selection_adjusted"] == samples["passive_on_selected"]
        assert len(samples["selection_adjusted"]) == record["n_kept"]
        assert 0 < int(str(record["n_kept"])) <= len(samples["passive"])


def test_the_rule_is_fixed_by_the_passive_half_and_recorded(
    run: tuple[list[sel.CoverageRow], list[dict[str, object]]],
) -> None:
    _, records = run
    for k, record in enumerate(records):
        assert record["select_seed"] == derive(17, f"6.4/select/{k}")
        assert record["split_seed"] == derive(17, f"6.4/rep/{k}")
        assert float(str(record["rule_scale"])) > 0.0
        assert record["rule_sharpness"] == p64.SHARPNESS


def test_the_summary_reports_the_preregistered_statistics(
    run: tuple[list[sel.CoverageRow], list[dict[str, object]]],
) -> None:
    rows, records = run
    summaries = p64.summarize(p64.draws(rows))
    assert [s.procedure for s in summaries] == list(p64.PROCEDURES)
    for s in summaries:
        assert len(s.coverages) == 3 and 0.0 <= s.pooled_low <= s.pooled <= s.pooled_high <= 1.0
        assert 0.0 <= s.tost_p <= 1.0 and 0.0 <= s.within_share <= 1.0
        assert all(w > 0.0 for w in s.widths)
    success, text = p64.verdict(summaries)
    assert isinstance(success, bool) and "TOST" in text and "Wilcoxon" in text
    body = p64.to_markdown(rows, records)
    assert "| selection_adjusted | selected |" in body and "| passive | exchangeable |" in body
    assert "## Deviations from the preregistration" in body


def test_infinite_weighted_intervals_are_counted_not_hidden(
    run: tuple[list[sel.CoverageRow], list[dict[str, object]]],
) -> None:
    """Ten calibration points cannot carry heavy weights: some intervals are infinite."""
    rows, records = run
    for k, record in enumerate(records):
        mine = [r for r in rows if r.procedure == "selection_adjusted" and r.repetition == k]
        infinite = [r for r in mine if not math.isfinite(r.upper - r.lower)]
        assert len(infinite) == record["n_infinite"]
        assert all(r.covered for r in infinite)


def test_zero_repetitions_are_refused() -> None:
    with pytest.raises(InvariantViolation):
        p64.run_protocol(
            [],
            base=AnalyticSurrogate(),
            oracle=SplitFluxOracle(),
            make_policy=_policy,
            seed=17,
            repetitions=0,
        )
