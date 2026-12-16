"""Repair baselines and ablations of PLAN.md 6.5: the cases, the runs, the raw rows.

Two input sets, both synthetic (the generator corpora are not redistributed):

- ``two_by_two``: the 2 x 2 plans of milestone 2 (:func:`archlux.data.synthetic.generate_corpus`)
  in their B1 context (load-bearing wall, minima at 80 %), one room corrupted at 0.25 m,
  as in ``results/ablations.md``;
- ``guillotine``: 4 to 8 rooms (:mod:`archlux.data.guillotine`), every coordinate of
  every room jittered by up to ``jitter_m``, the way a generator misplaces all its walls.

Every case goes through four methods in the **main** configuration (``tiling=True``,
``repair_budget=4``, nominal minimum width, load-bearing walls):

- ``archlux``: the injected ``legalize`` (``bench`` may not import ``api``);
- ``grid_snap``: :func:`archlux.bench.grid_snap.grid_snap_repair`;
- ``milp``: :func:`archlux.bench.milp_repair.solve_milp` over all disjunctions, warm
  started from archlux's plan when there is one, then the better valid of raw and
  polished (:func:`archlux.bench.milp_repair.best_of`);
- ``milp_order``: archlux's LP in the order the MILP chose
  (:func:`archlux.bench.fixed_order.legalize_in_order`), the "MILP order" arm.

Then the ablations, on archlux (and the grid baseline where the knob applies to it):
no tiling, repair budget 0/4/8/16, minimum width, no load-bearing wall (where the MILP is
run again, since freeing the walls changes the global optimum too).

Every output is judged by the same two checks, never by the method's own claim: the exact
proof (:func:`archlux.certify.verify_exactly`) and the independent validator
(:func:`archlux.certify.validate_plan`, which also checks the minimum width the proof
leaves to the polytope); ``valid`` is their conjunction. Each output is then compared to
the proposed plan (:func:`archlux.bench.resemblance.resemblance`), which is all a method
sees, and to the clean source plan, the intent the fault hid. No timing column. The plans
are reproducible (CP-SAT runs on a deterministic time limit); the CP-SAT lower bound may
drift in its third digit between runs (interleaved workers).
"""

from __future__ import annotations

import csv
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from archlux.bench import repro
from archlux.bench.fixed_order import legalize_in_order
from archlux.bench.generation import Legalize
from archlux.bench.grid_snap import grid_snap_repair
from archlux.bench.milp_repair import DEFAULT_STEP_M, best_of, solve_milp
from archlux.bench.repair_report import summarize_repair
from archlux.bench.resemblance import resemblance
from archlux.bench.seeds import derive
from archlux.certify.proof import verify_exactly
from archlux.certify.validation import validate_plan
from archlux.data.corruption import corrupt
from archlux.data.guillotine import guillotine_scenario, jitter
from archlux.data.synthetic import b1_context, generate_corpus
from archlux.errors import ArchluxError
from archlux.types import Context, Plan, Regulation, Structure

__all__ = [
    "BUDGETS",
    "FIELDS",
    "MIN_WIDTHS",
    "RepairCase",
    "make_cases",
    "run_case",
    "run_repair_study",
    "write_rows",
]

BUDGETS = (0, 4, 8, 16)
"""Repair budgets of the ablation (``legalize(repair_budget=...)``)."""

MIN_WIDTHS = (0.0, 2.0, 3.0)
"""Minimum widths of the ablation, besides the nominal 1.0 m of both sets. The clean
guillotine rooms are at least 2 m wide and the 2 x 2 rooms at least 3.05 m: 1 m never
binds, 0 lets the LP crush a room, 2 and 3 m bind."""

FIELDS = (
    "set", "case", "n_rooms", "config", "method", "outcome", "valid", "overlap", "gaps",
    "areas_ok", "structure_kept", "validator_valid", "mean_iou", "min_iou", "adjacency_jaccard",
    "program_kept", "rooms_kept", "mean_displacement_m", "max_displacement_m", "l1_m",
    "source_iou", "source_adjacency_jaccard",
    "milp_status", "milp_objective_m", "milp_bound_m", "milp_gap",
)  # fmt: skip
"""Columns of the raw CSV, in order."""

Row = dict[str, object]
Method = Callable[[Plan, Context], Plan]


@dataclass(frozen=True, slots=True)
class RepairCase:
    """One proposed plan to repair.

    Attributes
    ----------
    set : str
        ``two_by_two`` or ``guillotine``.
    name : str
        Identifier of the source plan.
    plan : Plan
        The proposed (faulty) plan.
    context : Context
        Its context, nominal configuration.
    source : Plan
        The clean plan the faulty one was made from: the intent, which a repair method
        never sees but against which its output can also be measured.
    """

    set: str
    name: str
    plan: Plan
    context: Context
    source: Plan


def make_cases(
    *, n_two_by_two: int, n_guillotine: int, seed: int, jitter_m: float = 0.30
) -> list[RepairCase]:
    """Both input sets, deterministic.

    Parameters
    ----------
    n_two_by_two : int
        2 x 2 source plans (at most 90).
    n_guillotine : int
        Guillotine scenarios.
    seed : int
        Root seed. Mandatory.
    jitter_m : float, optional
        Jitter amplitude of the guillotine set (default 0.30 m).

    Returns
    -------
    list of RepairCase
        The 2 x 2 cases, then the guillotine cases.
    """
    cases = []
    for name, plan in sorted(generate_corpus(n_two_by_two, seed=seed).items()):
        faulty, _ = corrupt(plan, seed=derive(seed, f"p65/{name}"), amplitude=0.25)
        cases.append(RepairCase("two_by_two", name, faulty, b1_context(plan), plan))
    for index in range(n_guillotine):
        scenario = guillotine_scenario(seed=seed, index=index)
        noisy = jitter(
            scenario.plan, seed=derive(seed, f"p65/{scenario.name}"), amplitude_m=jitter_m
        )
        cases.append(
            RepairCase("guillotine", scenario.name, noisy, scenario.context, scenario.plan)
        )
    return cases


def _judged(case: RepairCase, context: Context, config: str, method: str, out: Plan | str) -> Row:
    """The raw row of one output: exact proof and resemblance, or the refusal.

    Parameters
    ----------
    case : RepairCase
        The case.
    context : Context
        Context of the run (the configuration's).
    config, method : str
        Labels of the run.
    out : Plan or str
        The repaired plan, or the name of the error the method raised.

    Returns
    -------
    dict
        A row keyed by a prefix of :data:`FIELDS` (MILP columns are added by the caller).
    """
    row: Row = {"set": case.set, "case": case.name, "n_rooms": len(case.plan.rooms)}
    row |= {"config": config, "method": method}
    if isinstance(out, str):
        return row | {"outcome": out, "valid": False}
    proof = verify_exactly(out, context, reference=case.plan)
    checked = validate_plan(out, context, reference=case.plan).valid
    row |= {"outcome": "repaired", "valid": proof.valid and checked, "overlap": proof.overlap}
    row |= {"gaps": proof.gaps, "areas_ok": proof.areas_ok, "structure_kept": proof.structure_kept}
    row |= {"validator_valid": checked}
    looks, intent = resemblance(out, case.plan), resemblance(out, case.source)
    row |= {"outcome": "repaired", "valid": proof.valid, "overlap": proof.overlap}
    row |= {"gaps": proof.gaps, "areas_ok": proof.areas_ok, "structure_kept": proof.structure_kept}
    row |= {"mean_iou": looks.mean_iou, "min_iou": looks.min_iou}
    row |= {"adjacency_jaccard": looks.adjacency_jaccard, "program_kept": looks.program_kept}
    row |= {"rooms_kept": looks.rooms_kept, "mean_displacement_m": looks.mean_displacement_m}
    row |= {"max_displacement_m": looks.max_displacement_m, "l1_m": looks.l1_displacement_m}
    return row | {
        "source_iou": intent.mean_iou,
        "source_adjacency_jaccard": intent.adjacency_jaccard,
    }


def _attempt(method: Method, plan: Plan, context: Context) -> Plan | str:
    """Run one method; a typed refusal becomes the name of its exception.

    Parameters
    ----------
    method : callable
        ``(plan, context) -> Plan``.
    plan : Plan
        Proposed plan.
    context : Context
        Context of the run.

    Returns
    -------
    Plan or str
        The output, or the exception's class name.
    """
    try:
        return method(plan, context)
    except ArchluxError as error:
        return type(error).__name__


def _milp_rows(
    case: RepairCase, context: Context, config: str, hint: Plan | str, time_limit: float
) -> list[Row]:
    """The ``milp`` and ``milp_order`` rows of one case and configuration.

    Parameters
    ----------
    case : RepairCase
        The case.
    context : Context
        Context of the run.
    config : str
        Configuration label.
    hint : Plan or str
        archlux's output (warm start) or its refusal.
    time_limit : float
        Deterministic time limit of CP-SAT.

    Returns
    -------
    list of dict
        Two rows.
    """
    warm = hint if isinstance(hint, Plan) else None
    try:
        solution = solve_milp(case.plan, context, time_limit=time_limit, hint=warm)
    except ArchluxError as error:
        name = type(error).__name__
        return [_judged(case, context, config, m, name) for m in ("milp", "milp_order")]
    raw = solution.plan
    reported: Plan | str = (
        "no_solution_" + solution.status
        if raw is None
        else best_of(case.plan, context, raw, tiling=True)
    )
    ordered: Plan | str = (
        reported
        if raw is None
        else _attempt(lambda p, c: legalize_in_order(p, c, raw), case.plan, context)
    )
    milp = _judged(case, context, config, "milp", reported)
    milp |= {"milp_status": solution.status, "milp_objective_m": solution.objective_m}
    milp |= {"milp_bound_m": solution.bound_m, "milp_gap": solution.gap}
    return [milp, _judged(case, context, config, "milp_order", ordered)]


def _variants(context: Context) -> dict[str, Context]:
    """Contexts of the minimum-width and no-wall ablations.

    Parameters
    ----------
    context : Context
        Nominal context.

    Returns
    -------
    dict of str to Context
        ``min_width_<w>`` for each of :data:`MIN_WIDTHS`, and ``no_walls``.
    """
    regulation = context.regulation
    out = {
        f"min_width_{w:g}": replace(context, regulation=Regulation(regulation.min_areas, w))
        for w in MIN_WIDTHS
    }
    out["no_walls"] = replace(context, structure=Structure(load_bearing_walls=()))
    return out


def run_case(case: RepairCase, legalize: Legalize, *, time_limit: float) -> list[Row]:
    """Every method and every ablation of one case.

    Parameters
    ----------
    case : RepairCase
        The case.
    legalize : Legalize
        :func:`archlux.legalize`, injected.
    time_limit : float
        Deterministic time limit of each CP-SAT run.

    Returns
    -------
    list of dict
        Raw rows keyed by :data:`FIELDS`.
    """
    plan, ctx = case.plan, case.context

    def archlux(budget: int, tiling: bool = True) -> Method:
        return lambda p, c: legalize(p, c, tiling=tiling, repair_budget=budget)

    main = _attempt(archlux(4), plan, ctx)
    rows = [_judged(case, ctx, "main", "archlux", main)]
    rows.append(_judged(case, ctx, "main", "grid_snap", grid_snap_repair(plan, ctx)))
    rows += _milp_rows(case, ctx, "main", main, time_limit)
    rows.append(_judged(case, ctx, "no_tiling", "archlux", _attempt(archlux(4, False), plan, ctx)))
    rows.append(
        _judged(case, ctx, "no_tiling", "grid_snap", grid_snap_repair(plan, ctx, tiling=False))
    )
    for budget in BUDGETS:
        rows.append(
            _judged(case, ctx, f"budget_{budget}", "archlux", _attempt(archlux(budget), plan, ctx))
        )
    for config, variant in _variants(ctx).items():
        out = _attempt(archlux(4), plan, variant)
        rows.append(_judged(case, variant, config, "archlux", out))
        rows.append(_judged(case, variant, config, "grid_snap", grid_snap_repair(plan, variant)))
        if config == "no_walls":
            rows += _milp_rows(case, variant, config, out, time_limit)
    return rows


def write_rows(path: Path, rows: Sequence[Row]) -> None:
    """Write the raw rows as CSV, floats to six decimals, missing cells empty.

    Parameters
    ----------
    path : Path
        Output CSV.
    rows : Sequence of dict
        Output of :func:`run_case`, concatenated.
    """
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(FIELDS)
        for row in rows:
            cells = (row.get(name, "") for name in FIELDS)
            writer.writerow(f"{c:.6f}" if isinstance(c, float) else c for c in cells)


def _header(cases: Sequence[RepairCase], *, seed: int, time_limit: float, jitter_m: float) -> str:
    """Protocol paragraph of the summary.

    Parameters
    ----------
    cases : Sequence of RepairCase
        The cases run.
    seed : int
        Root seed.
    time_limit : float
        Deterministic time limit of CP-SAT.
    jitter_m : float
        Jitter amplitude of the guillotine set.

    Returns
    -------
    str
        Markdown.
    """
    count = {s: sum(c.set == s for c in cases) for s in ("two_by_two", "guillotine")}
    rooms = sorted(len(c.plan.rooms) for c in cases if c.set == "guillotine")
    span = f"{rooms[0]} to {rooms[-1]}" if rooms else "-"
    return (
        "# Repair baselines and ablations (PLAN.md 6.5)\n\n"
        f"Root seed {seed}. **two_by_two**: {count['two_by_two']} 2 x 2 plans of milestone 2 in "
        "their B1 context, one room corrupted at 0.25 m. **guillotine**: "
        f"{count['guillotine']} plans of {span} rooms (`archlux.data.guillotine`), every "
        f"coordinate jittered by up to {jitter_m:.2f} m; one load-bearing wall spanning the "
        "building, minimum areas at 70-100 % of the smallest room of each type, minimum "
        "width 1 m. Main configuration: `tiling=True`, `repair_budget=4`. Every output is "
        "judged by `certify.verify_exactly` and `certify.validate_plan` (minimum width "
        "included). Resemblance (`bench.resemblance`) is measured against the proposed "
        "plan and, in the *source* columns, against the clean plan before the fault; its "
        "means are over each method's valid repairs. MILP: CP-SAT over all pairwise and room-wall "
        f"disjunctions, {DEFAULT_STEP_M:.2f} m grid plus the input edges, deterministic "
        f"time limit {time_limit:g}, warm started from archlux's plan; optimal means optimal "
        "on that discretized domain. Formulas: `docs/formulas/repair-baselines.md`. "
        "Raw rows: `p65_repair_baselines_raw.csv`. Synthetic inputs only: the generator "
        "corpora (HouseDiffusion, DiffPlanner) are not in the repository.\n\n"
    )


def run_repair_study(
    out: Path,
    legalize: Legalize,
    *,
    n_two_by_two: int,
    n_guillotine: int,
    command: str,
    seed: int = 17,
    time_limit: float = 5.0,
    jitter_m: float = 0.30,
) -> None:
    """Run every case and write the raw rows, the summary and the manifest into ``out``.

    Parameters
    ----------
    out : Path
        Output directory: ``p65_repair_baselines_raw.csv``, ``p65_repair_baselines.md``
        and ``p65_repair_baselines_manifest.json``.
    legalize : Legalize
        :func:`archlux.legalize`, injected (``bench`` may not import ``api``).
    n_two_by_two, n_guillotine : int
        Sizes of the two input sets.
    command : str
        Command line recorded in the manifest.
    seed : int, optional
        Root seed (default 17).
    time_limit : float, optional
        Deterministic time limit of each CP-SAT run (default 5).
    jitter_m : float, optional
        Jitter of the guillotine set (default 0.30 m).
    """
    cases = make_cases(
        n_two_by_two=n_two_by_two, n_guillotine=n_guillotine, seed=seed, jitter_m=jitter_m
    )
    rows = [row for case in cases for row in run_case(case, legalize, time_limit=time_limit)]
    raw, summary = out / "p65_repair_baselines_raw.csv", out / "p65_repair_baselines.md"
    write_rows(raw, rows)
    head = _header(cases, seed=seed, time_limit=time_limit, jitter_m=jitter_m)
    summary.write_text(head + summarize_repair(rows, seed=seed), encoding="utf-8")
    params: dict[str, object] = {"n_two_by_two": n_two_by_two, "n_guillotine": n_guillotine}
    params |= {"time_limit": time_limit, "jitter_m": jitter_m, "grid_step_m": DEFAULT_STEP_M}
    params |= {"budgets": BUDGETS, "min_widths": MIN_WIDTHS, "two_by_two_amplitude_m": 0.25}
    record = repro.record(seed=seed, command=command, parameters=params, outputs=[raw, summary])
    repro.write_record(out / "p65_repair_baselines_manifest.json", record)
