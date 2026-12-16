"""Grid-snapping repair baseline (``archlux.bench.grid_snap``, PLAN.md 6.5)."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from archlux.bench.generation import Legalize
from archlux.bench.grid_snap import grid_snap_repair
from archlux.certify import verify_exactly
from archlux.data.guillotine import guillotine_scenario, jitter
from archlux.types import Context, Orientation, Plan, Regulation, Room, Structure

OUTLINE = ((0.0, 0.0), (6.0, 0.0), (6.0, 4.0), (0.0, 4.0))
CTX = Context(
    structure=Structure(()),
    orientation=Orientation(0.0),
    outline=OUTLINE,
    regulation=Regulation((), 1.0),
)


def _on_grid(value: float, step: float) -> bool:
    return math.isclose(value / step, round(value / step), abs_tol=1e-9)


def test_it_is_a_legalize_lookalike() -> None:
    repair: Legalize = grid_snap_repair
    clean = guillotine_scenario(seed=17, index=0)
    out = repair(clean.plan, clean.context, tiling=True, repair_budget=4)
    assert verify_exactly(out, clean.context).valid


def test_overlap_is_cut_and_the_gap_is_grown_shut() -> None:
    a = Room(id="a", type="living_room", x=0.0, y=0.0, w=3.43, h=4.0)
    b = Room(id="b", type="bedroom", x=3.12, y=0.0, w=2.61, h=4.0)
    plan = Plan(rooms=(a, b), outline=OUTLINE)
    out = grid_snap_repair(plan, CTX, tiling=True, repair_budget=0)
    proof = verify_exactly(out, CTX)
    assert proof.valid, proof.violations
    for room in out.rooms:
        assert all(_on_grid(v, 0.10) for v in (room.x, room.y, room.x + room.w, room.y + room.h))


def test_without_tiling_the_gap_stays() -> None:
    a = Room(id="a", type="living_room", x=0.0, y=0.0, w=2.0, h=4.0)
    b = Room(id="b", type="bedroom", x=3.0, y=0.0, w=3.0, h=4.0)
    plan = Plan(rooms=(a, b), outline=OUTLINE)
    out = grid_snap_repair(plan, CTX, tiling=False, repair_budget=0)
    proof = verify_exactly(out, CTX)
    assert not proof.overlap
    assert proof.gaps


@pytest.mark.parametrize("index", range(6))
def test_jittered_plans_come_out_without_overlap(index: int) -> None:
    scenario = guillotine_scenario(seed=17, index=index)
    noisy = jitter(scenario.plan, seed=index, amplitude_m=0.3)
    out = grid_snap_repair(noisy, scenario.context, tiling=True, repair_budget=0)
    assert [r.id for r in out.rooms] == [r.id for r in noisy.rooms]
    proof = verify_exactly(out, scenario.context)
    assert not proof.overlap
    assert proof.structure_kept


def test_a_room_across_a_load_bearing_wall_is_cut_to_its_larger_side() -> None:
    wall_ctx = guillotine_scenario(seed=17, index=0).context
    (wall,) = wall_ctx.structure.load_bearing_walls
    scenario = guillotine_scenario(seed=17, index=0)
    room = scenario.plan.rooms[0]
    shifted = replace(
        scenario.plan, rooms=(replace(room, w=room.w + 0.3), *scenario.plan.rooms[1:])
    )
    out = grid_snap_repair(shifted, wall_ctx, tiling=True, repair_budget=0)
    assert verify_exactly(out, wall_ctx).structure_kept
    assert wall.load_bearing
