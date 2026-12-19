"""Global MILP repair and its fixed-order polish (``archlux.bench.milp_repair``, PLAN 6.5)."""

from __future__ import annotations

import pytest

import archlux as ax
from archlux.bench.fixed_order import legalize_in_order
from archlux.bench.generation import Legalize
from archlux.bench.milp_repair import milp_repair, solve_milp
from archlux.bench.resemblance import resemblance
from archlux.certify import verify_exactly
from archlux.data.guillotine import guillotine_scenario, jitter
from archlux.errors import Infeasible, UnsupportedInput
from archlux.types import Context, Orientation, Plan, Regulation, Room, Structure, Wall

OUTLINE = ((0.0, 0.0), (6.0, 0.0), (6.0, 4.0), (0.0, 4.0))


def _ctx(min_areas: tuple[tuple[str, float], ...] = (), walls: tuple[Wall, ...] = ()) -> Context:
    return Context(
        structure=Structure(walls),
        orientation=Orientation(0.0),
        outline=OUTLINE,
        regulation=Regulation(min_areas, 1.0),
    )


OVERLAP = Plan(
    rooms=(
        Room(id="a", type="living_room", x=0.0, y=0.0, w=3.4, h=4.0),
        Room(id="b", type="bedroom", x=3.2, y=0.0, w=2.8, h=4.0),
    ),
    outline=OUTLINE,
)


def test_two_overlapping_rooms_reach_the_known_optimum() -> None:
    # a ends where b starts at t: |t - 3.4| + |t - 3.2| + |2.8 - (6 - t)|, minimum 0.2 at t = 3.2.
    solution = solve_milp(OVERLAP, _ctx(), time_limit=5.0)
    assert solution.status == "optimal"
    assert solution.objective_m == pytest.approx(0.2)
    assert solution.gap == pytest.approx(0.0)
    assert solution.plan is not None
    assert verify_exactly(solution.plan, _ctx()).valid


def test_it_is_a_legalize_lookalike_and_never_worse_than_archlux_with_its_hint() -> None:
    repair: Legalize = milp_repair
    scenario = guillotine_scenario(seed=17, index=2)
    noisy = jitter(scenario.plan, seed=2, amplitude_m=0.3)
    fixed = ax.legalize(noisy, scenario.context, tiling=True, repair_budget=8)
    out = repair(noisy, scenario.context, tiling=True, repair_budget=8)
    assert verify_exactly(out, scenario.context).valid
    solution = solve_milp(noisy, scenario.context, time_limit=5.0, hint=fixed)
    assert solution.plan is not None
    archlux_l1 = resemblance(fixed, noisy).l1_displacement_m
    assert solution.objective_m <= archlux_l1 + 0.01  # millimetre rounding of the targets
    assert solution.bound_m <= solution.objective_m + 1e-9


def test_the_load_bearing_wall_is_never_crossed() -> None:
    wall = Wall(id="lb", a=(3.0, 0.0), b=(3.0, 4.0), load_bearing=True)
    out = milp_repair(OVERLAP, _ctx(walls=(wall,)), tiling=True, repair_budget=0, time_limit=5.0)
    proof = verify_exactly(out, _ctx(walls=(wall,)))
    assert proof.valid, proof.violations
    assert {r.x + r.w for r in out.rooms} >= {3.0}


def test_an_impossible_program_is_reported_infeasible() -> None:
    ctx = _ctx(min_areas=(("living_room", 15.0), ("bedroom", 15.0)))
    assert solve_milp(OVERLAP, ctx, time_limit=5.0).status == "infeasible"
    with pytest.raises(Infeasible):
        milp_repair(OVERLAP, ctx, tiling=True, repair_budget=0, time_limit=5.0)


def test_a_non_rectangular_outline_is_refused() -> None:
    ell = ((0.0, 0.0), (6.0, 0.0), (6.0, 2.0), (3.0, 2.0), (3.0, 4.0), (0.0, 4.0))
    ctx = Context(Structure(()), Orientation(0.0), Regulation((), 1.0), outline=ell)
    with pytest.raises(UnsupportedInput):
        solve_milp(OVERLAP, ctx, time_limit=1.0)


def test_the_polish_solves_archlux_lp_in_the_order_of_another_plan() -> None:
    scenario = guillotine_scenario(seed=17, index=1)
    noisy = jitter(scenario.plan, seed=1, amplitude_m=0.3)
    # In its own order (the clean plan has the order of the noisy one), the polish is
    # archlux's own L1 optimum.
    own = legalize_in_order(noisy, scenario.context, scenario.plan, tiling=True)
    assert own.certificate is not None
    assert own.certificate.geometry.valid
    fixed = ax.legalize(noisy, scenario.context, tiling=True, repair_budget=8)
    assert resemblance(own, noisy).l1_displacement_m == pytest.approx(
        resemblance(fixed, noisy).l1_displacement_m, abs=1e-6
    )
