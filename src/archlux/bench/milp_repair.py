"""MILP repair over **all** pairwise disjunctions: the global reference of PLAN.md 6.5.

archlux freezes the relative order read from the proposed plan and solves one LP. This
baseline lets every pair of rooms choose its side, so its optimum is the best repair over
*every* relative order; the difference with archlux is the **cost of the fixed order**.

Model (CP-SAT, OR-Tools)
------------------------
Coordinates are integers in millimetres. On each axis a coordinate takes its value in a
finite set: the grid of ``step`` metres anchored on the outline, the outline's ends, the
load-bearing wall lines and every edge of the proposed plan and of ``hint``. Decoding maps
each integer back to the exact float it came from, so a room edge lands **exactly** on a
wall or on the outline. For each room ``i``, start ``x_i``, end ``e_i`` (``y_i``,
``f_i``), size ``w_i = e_i - x_i``:

- **disjunction**, every pair ``i < j``: four Booleans ``l, r, b, a`` with indicator
  constraints ``e_i <= x_j`` (``l``), ``e_j <= x_i`` (``r``), ``f_i <= y_j`` (``b``),
  ``f_j <= y_i`` (``a``) and ``l or r or b or a``: the big-M disjunction written as
  CP-SAT enforcement literals (no M to tune). ``NoOverlap2D`` repeats it for propagation;
- **load-bearing walls**: the same four-way choice between each room and each wall
  segment, so the room never crosses it (the side is free, unlike archlux);
- **outline**: the domains; **minimum width**: ``w_i, h_i >= min_width``;
- **minimum area**: ``p_i = w_i h_i`` (``AddMultiplicationEquality``),
  ``p_i >= a_min - 10^4 mm²`` (1e-2 m² of slack, more than the millimetre rounding of
  ``w h`` costs, so that archlux's own solution, which
  sits on the threshold, is representable; the polish below restores the exact area);
- **tiling** (``tiling=True``): ``sum p_i = area of the outline``. With no overlap and
  every room inside, equal areas mean an exact tiling;
- **objective**: L1 displacement ``sum |x - x^| + |y - y^| + |w - w^| + |h - h^|``, the
  objective of :func:`archlux.legalize`, in millimetres.

The search is deterministic: ``num_workers`` interleaved workers and a **deterministic**
time limit (``time_limit``, CP-SAT's own work unit, about a second), no wall clock. With
``hint`` (archlux's repair), the solver starts from it, and since the hint's coordinates
are in the domains the MILP optimum can never be worse than archlux's.

What it guarantees
------------------
``status == "optimal"`` is optimality **on the discretized domain**. ``bound_m`` is a
lower bound on that domain, not on the continuous problem: the true continuous optimum
can sit below it by the discretization error. :func:`milp_repair` therefore polishes the
MILP plan with :func:`archlux.bench.fixed_order.legalize_in_order`, the exact LP in the
order the MILP chose, and returns the better valid plan of the two. Rectangular outlines
and axis-aligned walls only; no fused rooms.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Literal

from ortools.sat.python import cp_model

from archlux.bench.fixed_order import legalize_in_order
from archlux.certify.proof import verify_exactly
from archlux.errors import ArchluxError, Infeasible, InvariantViolation, UnsupportedInput
from archlux.types import Context, Plan, Room, Wall

__all__ = ["DEFAULT_STEP_M", "MilpSolution", "milp_repair", "solve_milp"]

DEFAULT_STEP_M = 0.10
"""Grid step of the coordinate domains, in metres (edges of the inputs are added)."""

_MM = 1000
_AREA_SLACK_MM2 = 10_000
Status = Literal["optimal", "feasible", "infeasible", "unknown"]
_STATUS: dict[str, Status] = {
    "OPTIMAL": "optimal",
    "FEASIBLE": "feasible",
    "INFEASIBLE": "infeasible",
}
_Constraint = Any  # cp_model.BoundedLinearExpression; its stubs type ``var <= var`` as bool


@dataclass(frozen=True, slots=True)
class MilpSolution:
    """Outcome of one CP-SAT run.

    Attributes
    ----------
    plan : Plan or None
        Decoded best plan (not polished, not certified); ``None`` without a solution.
    status : {"optimal", "feasible", "infeasible", "unknown"}
        ``feasible``: a plan, optimality not proved within the time limit; ``unknown``:
        no plan and no proof of infeasibility (time limit).
    objective_m : float
        L1 displacement of ``plan`` on the millimetre domain (``nan`` without a plan).
    bound_m : float
        Best lower bound proved on the discretized domain (``nan`` when infeasible).
    """

    plan: Plan | None
    status: Status
    objective_m: float
    bound_m: float

    @property
    def gap(self) -> float:
        """Relative optimality gap ``(objective - bound) / objective`` (0 at a zero optimum).

        Returns
        -------
        float
            The gap in ``[0, 1]``, ``nan`` without a plan.
        """
        if self.plan is None:
            return math.nan
        if self.objective_m <= 0.0:
            return 0.0
        return max(0.0, (self.objective_m - self.bound_m) / self.objective_m)


@dataclass(frozen=True, slots=True)
class _Vars:
    """CP-SAT variables of one room."""

    x: cp_model.IntVar
    e: cp_model.IntVar
    y: cp_model.IntVar
    f: cp_model.IntVar
    w: cp_model.IntVar
    h: cp_model.IntVar
    area: cp_model.IntVar


def _bounds(context: Context, plan: Plan) -> tuple[float, float, float, float]:
    """Bounds of a rectangular outline; anything else is refused.

    Parameters
    ----------
    context : Context
        Its outline wins over the plan's.
    plan : Plan
        Fallback outline.

    Returns
    -------
    tuple of float
        ``(x0, y0, x1, y1)``.

    Raises
    ------
    UnsupportedInput
        Not an axis-aligned rectangle.
    """
    points = context.outline or plan.outline
    xs, ys = sorted({p[0] for p in points}), sorted({p[1] for p in points})
    if len(xs) != 2 or len(ys) != 2 or len(points) != 4:
        raise UnsupportedInput("MILP baseline: rectangular outlines only")
    return xs[0], ys[0], xs[1], ys[1]


def _domain(
    axis: int, low: float, high: float, step: float, plans: list[Plan], walls: tuple[Wall, ...]
) -> dict[int, float]:
    """Allowed values of one axis: integer millimetres -> the exact float they stand for.

    Parameters
    ----------
    axis : int
        0 for x, 1 for y.
    low, high : float
        Outline bounds.
    step : float
        Grid step.
    plans : list of Plan
        Plans whose edges join the domain (proposed plan, hint).
    walls : tuple of Wall
        Load-bearing walls, whose lines and ends join the domain.

    Returns
    -------
    dict of int to float
        Sorted by key; the first float met for a millimetre is kept (outline first).
    """
    n = max(1, round((high - low) / step))
    values = [low, high, *(low + k * (high - low) / n for k in range(1, n))]
    for room in (r for p in plans for r in p.rooms):
        start, size = (room.x, room.w) if axis == 0 else (room.y, room.h)
        values += [start, start + size]
    values += [point[axis] for wall in walls for point in (wall.a, wall.b)]
    domain: dict[int, float] = {}
    for value in values:
        if low <= value <= high:
            domain.setdefault(round(value * _MM), value)
    return dict(sorted(domain.items()))


def _room_vars(
    model: cp_model.CpModel,
    room: Room,
    domains: tuple[dict[int, float], dict[int, float]],
    min_width: int,
) -> _Vars:
    """Variables, size links and area product of one room.

    Parameters
    ----------
    model : cp_model.CpModel
        Model being built.
    room : Room
        The room.
    domains : tuple of dict
        x and y domains of :func:`_domain`.
    min_width : int
        Minimum width in millimetres.

    Returns
    -------
    _Vars
        The room's variables.
    """
    (xs, ys), name = domains, room.id

    def var(keys: list[int], label: str) -> cp_model.IntVar:
        return model.new_int_var_from_domain(cp_model.Domain.from_values(keys), f"{label}_{name}")

    x, e = var(list(xs)[:-1], "x"), var(list(xs)[1:], "e")
    y, f = var(list(ys)[:-1], "y"), var(list(ys)[1:], "f")
    span_x, span_y = max(xs) - min(xs), max(ys) - min(ys)
    w = model.new_int_var(min(min_width, span_x), span_x, f"w_{name}")
    h = model.new_int_var(min(min_width, span_y), span_y, f"h_{name}")
    model.add(w == e - x)
    model.add(h == f - y)
    area = model.new_int_var(0, span_x * span_y, f"p_{name}")
    model.add_multiplication_equality(area, [w, h])
    return _Vars(x=x, e=e, y=y, f=f, w=w, h=h, area=area)


def _either_side(model: cp_model.CpModel, options: list[_Constraint]) -> None:
    """At least one of four separations holds (enforcement literals, i.e. big-M free).

    Parameters
    ----------
    model : cp_model.CpModel
        Model being built.
    options : list of BoundedLinearExpression
        The four separations.
    """
    literals = [model.new_bool_var("side") for _ in options]
    for literal, option in zip(literals, options, strict=True):
        model.add(option).only_enforce_if(literal)
    model.add_bool_or(literals)


def _wall_options(v: _Vars, wall: Wall) -> list[_Constraint]:
    """The four ways for a room to stay clear of an axis-aligned wall segment.

    Parameters
    ----------
    v : _Vars
        The room's variables.
    wall : Wall
        Load-bearing wall.

    Returns
    -------
    list of BoundedLinearExpression
        Left, right, below and above the segment (for a vertical wall; rotated otherwise).

    Raises
    ------
    UnsupportedInput
        Oblique wall.
    """
    (ax, ay), (bx, by) = wall.a, wall.b
    if ax == bx:
        line, lo, hi = round(ax * _MM), round(min(ay, by) * _MM), round(max(ay, by) * _MM)
        return [v.e <= line, v.x >= line, v.f <= lo, v.y >= hi]
    if ay == by:
        line, lo, hi = round(ay * _MM), round(min(ax, bx) * _MM), round(max(ax, bx) * _MM)
        return [v.f <= line, v.y >= line, v.e <= lo, v.x >= hi]
    raise UnsupportedInput(f"MILP baseline: oblique load-bearing wall {wall.id}")


def _build(
    plan: Plan, context: Context, *, tiling: bool, step: float, hint: Plan | None
) -> tuple[cp_model.CpModel, dict[str, _Vars], tuple[dict[int, float], dict[int, float]]]:
    """The full model of the module docstring.

    Parameters
    ----------
    plan : Plan
        Proposed plan.
    context : Context
        Outline, walls, regulation.
    tiling : bool
        Impose the area-sum tiling constraint.
    step : float
        Grid step.
    hint : Plan or None
        Warm start, whose edges join the domains.

    Returns
    -------
    tuple
        Model, variables by room id, and the two domains.
    """
    x0, y0, x1, y1 = _bounds(context, plan)
    walls = context.structure.load_bearing_walls
    plans = [plan] + ([hint] if hint is not None else [])
    domains = (_domain(0, x0, x1, step, plans, walls), _domain(1, y0, y1, step, plans, walls))
    model = cp_model.CpModel()
    min_width = math.ceil(context.regulation.min_width * _MM - 1e-6)
    v = {r.id: _room_vars(model, r, domains, min_width) for r in plan.rooms}
    _constraints(model, plan, context, v, tiling=tiling)
    _objective(model, plan, v)
    if hint is not None:
        _hint(model, hint, v)
    return model, v, domains


def _constraints(
    model: cp_model.CpModel, plan: Plan, context: Context, v: dict[str, _Vars], *, tiling: bool
) -> None:
    """Disjunctions, walls, areas and tiling.

    Parameters
    ----------
    model : cp_model.CpModel
        Model being built.
    plan : Plan
        Proposed plan.
    context : Context
        Walls, regulation, outline.
    v : dict of str to _Vars
        Variables by room id.
    tiling : bool
        Impose the area sum.
    """
    ids = [r.id for r in plan.rooms]
    for k, i in enumerate(ids):
        for j in ids[k + 1 :]:
            a, b = v[i], v[j]
            _either_side(model, [a.e <= b.x, b.e <= a.x, a.f <= b.y, b.f <= a.y])
    for wall in context.structure.load_bearing_walls:
        for variables in v.values():
            _either_side(model, _wall_options(variables, wall))
    xs = [model.new_interval_var(r.x, r.w, r.e, "ix") for r in v.values()]
    ys = [model.new_interval_var(r.y, r.h, r.f, "iy") for r in v.values()]
    model.add_no_overlap_2d(xs, ys)
    _areas(model, plan, context, v, tiling=tiling)


def _areas(
    model: cp_model.CpModel, plan: Plan, context: Context, v: dict[str, _Vars], *, tiling: bool
) -> None:
    """Minimum areas, and the area sum that makes a tiling.

    Parameters
    ----------
    model : cp_model.CpModel
        Model being built.
    plan : Plan
        Proposed plan.
    context : Context
        Regulation and outline.
    v : dict of str to _Vars
        Variables by room id.
    tiling : bool
        Impose the area sum.
    """
    for room in plan.rooms:
        minimum = context.regulation.min_area(room.type)
        if minimum > 0.0:
            model.add(v[room.id].area >= round(minimum * _MM * _MM) - _AREA_SLACK_MM2)
    if tiling:
        x0, y0, x1, y1 = _bounds(context, plan)
        total = (round(x1 * _MM) - round(x0 * _MM)) * (round(y1 * _MM) - round(y0 * _MM))
        model.add(sum(r.area for r in v.values()) == total)


def _objective(model: cp_model.CpModel, plan: Plan, v: dict[str, _Vars]) -> None:
    """Minimize the L1 displacement from the proposed plan, in millimetres.

    Parameters
    ----------
    model : cp_model.CpModel
        Model being built.
    plan : Plan
        Proposed plan.
    v : dict of str to _Vars
        Variables by room id.
    """
    terms = []
    for room in plan.rooms:
        r = v[room.id]
        for var, target in ((r.x, room.x), (r.y, room.y), (r.w, room.w), (r.h, room.h)):
            gap = model.new_int_var(0, 10**9, "d")
            model.add_abs_equality(gap, var - round(target * _MM))
            terms.append(gap)
    model.minimize(sum(terms))


def _hint(model: cp_model.CpModel, hint: Plan, v: dict[str, _Vars]) -> None:
    """Start the search from ``hint`` (rooms matched by identifier).

    Parameters
    ----------
    model : cp_model.CpModel
        Model being built.
    hint : Plan
        Warm start.
    v : dict of str to _Vars
        Variables by room id.
    """
    for room in hint.rooms:
        r = v.get(room.id)
        if r is None:
            continue
        for var, value in (
            (r.x, room.x),
            (r.e, room.x + room.w),
            (r.y, room.y),
            (r.f, room.y + room.h),
        ):
            model.add_hint(var, round(value * _MM))


def solve_milp(
    plan: Plan,
    context: Context,
    *,
    tiling: bool = True,
    step: float = DEFAULT_STEP_M,
    time_limit: float = 10.0,
    workers: int = 4,
    hint: Plan | None = None,
) -> MilpSolution:
    """Run CP-SAT on the model of the module docstring.

    Parameters
    ----------
    plan : Plan
        Proposed plan.
    context : Context
        Rectangular outline, axis-aligned load-bearing walls, regulation.
    tiling : bool, optional
        Impose an exact tiling of the outline (default ``True``).
    step : float, optional
        Grid step of the domains, in metres.
    time_limit : float, optional
        **Deterministic** time limit (CP-SAT work units, about seconds), default 10.
    workers : int, optional
        Interleaved workers (deterministic), default 4.
    hint : Plan or None, optional
        Warm start; its edges join the domains.

    Returns
    -------
    MilpSolution
        Decoded plan, status, objective and bound, in metres.
    """
    model, v, (xs, ys) = _build(plan, context, tiling=tiling, step=step, hint=hint)
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = workers
    solver.parameters.interleave_search = True
    solver.parameters.max_deterministic_time = time_limit
    code = solver.solve(model)
    status = _STATUS.get(solver.status_name(code), "unknown")
    if status in ("infeasible", "unknown"):
        bound = math.nan if status == "infeasible" else solver.best_objective_bound / _MM
        return MilpSolution(plan=None, status=status, objective_m=math.nan, bound_m=bound)
    rooms = []
    for room in plan.rooms:
        r = v[room.id]
        x, e = xs[solver.value(r.x)], xs[solver.value(r.e)]
        y, f = ys[solver.value(r.y)], ys[solver.value(r.f)]
        rooms.append(replace(room, x=x, y=y, w=e - x, h=f - y))
    decoded = replace(
        plan, rooms=tuple(rooms), outline=context.outline or plan.outline, certificate=None
    )
    return MilpSolution(
        plan=decoded,
        status=status,
        objective_m=solver.objective_value / _MM,
        bound_m=solver.best_objective_bound / _MM,
    )


def milp_repair(
    plan: Plan,
    context: Context,
    /,
    *,
    tiling: bool = True,
    repair_budget: int = 0,
    time_limit: float = 10.0,
    hint: Plan | None = None,
) -> Plan:
    """The MILP repair as an injectable ``legalize``: best valid of raw and polished plan.

    Parameters
    ----------
    plan : Plan
        Proposed plan.
    context : Context
        Rectangular outline, walls, regulation.
    tiling : bool, optional
        Impose an exact tiling (default ``True``).
    repair_budget : int, optional
        Ignored: kept for the signature of :class:`archlux.bench.generation.Legalize`.
    time_limit : float, optional
        Deterministic time limit of CP-SAT.
    hint : Plan or None, optional
        Warm start.

    Returns
    -------
    Plan
        The polished plan (:func:`~archlux.bench.fixed_order.legalize_in_order` on the
        MILP's order) when it is valid and no farther, else the raw MILP plan.

    Raises
    ------
    Infeasible
        CP-SAT proved the discretized model infeasible.
    InvariantViolation
        No plan within the time limit.
    """
    del repair_budget
    solution = solve_milp(plan, context, tiling=tiling, time_limit=time_limit, hint=hint)
    if solution.plan is None:
        if solution.status == "infeasible":
            raise Infeasible(
                None, ("MILP: no plan on the discretized domain",), scope=("grid step",)
            )
        raise InvariantViolation(("MILP: no plan within the time limit",))
    return best_of(plan, context, solution.plan, tiling=tiling)


def best_of(plan: Plan, context: Context, raw: Plan, *, tiling: bool) -> Plan:
    """The polished MILP plan when it is valid and no farther than ``raw``, else ``raw``.

    Parameters
    ----------
    plan : Plan
        Proposed plan.
    context : Context
        Its context.
    raw : Plan
        Decoded MILP plan.
    tiling : bool
        Whether the polish imposes the grid of ``raw``.

    Returns
    -------
    Plan
        The plan the baseline reports.
    """
    try:
        polished = legalize_in_order(plan, context, raw, tiling=tiling)
    except ArchluxError:
        return raw
    if not verify_exactly(raw, context).valid:
        return polished
    return polished if _l1(polished, plan) <= _l1(raw, plan) + 1e-9 else raw


def _l1(after: Plan, before: Plan) -> float:
    """L1 displacement of ``(x, y, w, h)`` over the rooms, matched by identifier.

    Parameters
    ----------
    after, before : Plan
        The two plans.

    Returns
    -------
    float
        The sum of absolute coordinate changes.
    """
    by_id = {r.id: r for r in before.rooms}
    return sum(
        abs(r.x - by_id[r.id].x)
        + abs(r.y - by_id[r.id].y)
        + abs(r.w - by_id[r.id].w)
        + abs(r.h - by_id[r.id].h)
        for r in after.rooms
    )
