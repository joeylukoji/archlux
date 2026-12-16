"""Edge cases of ``bench.stats``: the refusals and the zero-variance branch (PLAN.md phase 4,
block 15, item 45). Branch coverage was 77 % before these tests."""

from __future__ import annotations

import pytest

from archlux.bench.stats import (
    holm,
    holm_adjusted,
    mcnemar_exact,
    paired_bootstrap,
    power,
    tost,
)
from archlux.errors import InvariantViolation


def test_bootstrap_refuses_mismatched_or_empty_samples() -> None:
    with pytest.raises(InvariantViolation):
        paired_bootstrap([1.0, 2.0], [1.0], seed=0)
    with pytest.raises(InvariantViolation):
        paired_bootstrap([], [], seed=0)


def test_bootstrap_refuses_no_replication() -> None:
    with pytest.raises(InvariantViolation):
        paired_bootstrap([1.0], [0.0], seed=0, n_replications=0)


def test_tost_refuses_mismatched_short_or_nonpositive_margin() -> None:
    with pytest.raises(InvariantViolation):
        tost([1.0, 2.0], [1.0], delta=0.5)
    with pytest.raises(InvariantViolation):
        tost([1.0], [1.0], delta=0.5)
    with pytest.raises(InvariantViolation):
        tost([1.0, 2.0], [1.0, 2.0], delta=0.0)


def test_tost_with_zero_variance_is_decided_by_the_mean_alone() -> None:
    """Every paired difference equal: the standard error is zero, so the test is on the mean."""
    assert tost([3.0, 3.0, 3.0], [1.0, 1.0, 1.0], delta=2.5) == (True, 0.0)
    assert tost([3.0, 3.0, 3.0], [1.0, 1.0, 1.0], delta=0.5) == (False, 1.0)


def test_holm_refuses_empty_family_bad_alpha_or_out_of_range_p() -> None:
    with pytest.raises(InvariantViolation):
        holm([])
    with pytest.raises(InvariantViolation):
        holm([0.01], alpha=1.0)
    with pytest.raises(InvariantViolation):
        holm([1.5])
    with pytest.raises(InvariantViolation):
        holm([float("nan")])


def test_power_refuses_too_few_observations_or_bad_inputs() -> None:
    with pytest.raises(InvariantViolation):
        power(0.5, 1.0, n=1)
    with pytest.raises(InvariantViolation):
        power(0.5, 0.0, n=10)
    with pytest.raises(InvariantViolation):
        power(0.5, 1.0, n=10, alpha=0.0)


def test_holm_adjusted_agrees_with_holm_at_every_level() -> None:
    p_values = [0.001, 0.04, 0.6, 0.012, 0.03]
    adjusted = holm_adjusted(p_values)
    for alpha in (0.01, 0.05, 0.1, 0.5):
        assert holm(p_values, alpha=alpha) == tuple(a <= alpha for a in adjusted)
    assert all(a >= p for a, p in zip(adjusted, p_values, strict=True))


def test_holm_adjusted_refuses_an_empty_family() -> None:
    with pytest.raises(InvariantViolation):
        holm_adjusted([])


def test_exact_mcnemar_is_a_two_sided_binomial_test() -> None:
    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(8, 1) == pytest.approx(2 * 10 / 2**9)
    assert mcnemar_exact(3, 3) == 1.0
    assert mcnemar_exact(5, 0) == mcnemar_exact(0, 5) == pytest.approx(2 / 2**5)
    with pytest.raises(InvariantViolation):
        mcnemar_exact(-1, 2)
