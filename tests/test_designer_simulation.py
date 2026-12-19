"""Simulated designer: exact limits and monotonicity."""

import pytest

from archlux.bench.designer_simulation import Outcome, simulate_designer

GOOD = Outcome(True, 0.1, 2.0)
BAD = Outcome(False, 0.0, 1.0)


def test_one_certified_plan_in_four_is_found_with_probability_one_quarter() -> None:
    result = simulate_designer({"p": [GOOD, BAD, BAD, BAD]}, max_requests=1, tolerance=None)
    assert result.success == pytest.approx(0.25, abs=0.03)


def test_all_requests_find_the_plan() -> None:
    result = simulate_designer({"p": [GOOD, BAD, BAD, BAD]}, max_requests=4, tolerance=None)
    assert result.success == 1.0
    assert 1.0 <= result.requests <= 4.0


def test_tolerance_can_only_lower_the_success() -> None:
    programs = {"p": [Outcome(True, 0.5, 1.0), Outcome(True, 0.05, 1.0), BAD]}
    loose = simulate_designer(programs, max_requests=2, tolerance=None).success
    strict = simulate_designer(programs, max_requests=2, tolerance=0.1).success
    assert strict <= loose
