"""Guillotine scenarios of the repair baselines (``archlux.data.guillotine``, PLAN.md 6.5)."""

from __future__ import annotations

import pytest

from archlux.certify import verify_exactly
from archlux.data.guillotine import guillotine_scenario, jitter


@pytest.mark.parametrize("index", range(12))
def test_every_scenario_is_valid_under_its_own_context(index: int) -> None:
    scenario = guillotine_scenario(seed=17, index=index)
    assert 4 <= len(scenario.plan.rooms) <= 8
    assert verify_exactly(scenario.plan, scenario.context).valid
    (wall,) = scenario.context.structure.load_bearing_walls
    assert wall.load_bearing


def test_scenarios_are_deterministic_and_distinct() -> None:
    first = guillotine_scenario(seed=17, index=3)
    assert first == guillotine_scenario(seed=17, index=3)
    assert first.plan != guillotine_scenario(seed=17, index=4).plan
    assert first.name == "g17-0003"


def test_jitter_moves_every_coordinate_within_the_amplitude() -> None:
    plan = guillotine_scenario(seed=17, index=0).plan
    noisy = jitter(plan, seed=5, amplitude_m=0.2)
    assert noisy == jitter(plan, seed=5, amplitude_m=0.2)
    for a, b in zip(noisy.rooms, plan.rooms, strict=True):
        assert a.id == b.id
        deltas = (a.x - b.x, a.y - b.y, a.w - b.w, a.h - b.h)
        assert max(abs(d) for d in deltas) <= 0.2
        assert any(d != 0.0 for d in deltas)
