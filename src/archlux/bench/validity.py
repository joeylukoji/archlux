"""Validity before and after a repair, one CSV row per attempt (``experiments/j2_validity.py``).

Milestone 2 review (PLAN.md phase 2): every plan of a synthetic corpus gets its B1
context (load-bearing wall on its cut, minimum areas at 80 % of the smallest room of each
type), one fault per amplitude, and a repair with and without tiling. Each attempt goes
through :func:`archlux.certify.run_repair`: ``outcome`` is repaired / rejected /
infeasible / computation_failure, and ``validator_valid`` and ``evidence`` come from the
independent validator re-run on the returned plan (``exact`` or ``numeric``). The rows
carry no timing, so they are byte-stable.

The statistical unit is the source plan (``plan_id``): its amplitudes x tiling modes
are not independent.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping

from archlux.certify import run_repair, verify_exactly
from archlux.certify.run import Legalize
from archlux.data.corruption import corrupt
from archlux.data.synthetic import b1_context
from archlux.seeds import derive
from archlux.types import Context, Plan

__all__ = ["FIELDS", "repair_check", "validity_rows"]

FIELDS = (
    "plan_id",
    "amplitude_m",
    "pavage",
    "valid_before",
    "status",
    "valid_after",
    "seed",
    "max_displacement_m",
    "outcome",
    "validator_valid",
    "evidence",
    "refused_constraints",
)
"""Columns of :func:`validity_rows`, in the order they are written."""


def repair_check(
    faulty: Plan, ctx: Context, legalize: Legalize, *, plan_id: str, tiling: bool
) -> dict[str, object]:
    """Repair one faulty plan and describe the outcome as CSV cells.

    Parameters
    ----------
    faulty : Plan
        The plan to repair.
    ctx : Context
        Its context.
    legalize : callable
        :func:`archlux.legalize`, passed in because ``bench`` may not import ``api``.
    plan_id : str
        Identifier recorded in the run report.
    tiling : bool
        Whether the repair must tile the outline.

    Returns
    -------
    dict of str to object
        ``status`` (``"ok"`` or the error type), ``valid_after``, ``outcome``,
        ``validator_valid``, ``evidence``, ``refused_constraints`` (hard constraints the
        validator refused, ``;``-separated) and, for a repaired plan only,
        ``max_displacement_m``.
    """
    report = run_repair(faulty, ctx, legalize=legalize, plan_id=plan_id, tiling=tiling)
    repaired = report.status == "repaired"
    final = report.final
    refused = () if final is None else (*final.violated, *final.unknown)
    row: dict[str, object] = {
        "status": "ok" if repaired else (report.error_type or report.status),
        "valid_after": repaired,
        "outcome": report.status,
        "validator_valid": final.valid if final is not None else False,
        "evidence": final.evidence if final is not None else "-",
        "refused_constraints": ";".join(
            sorted(r.spec.id for r in refused if r.spec.kind == "hard")
        ),
    }
    if report.max_displacement_m is not None and repaired:
        row["max_displacement_m"] = f"{report.max_displacement_m:.6f}"
    return row


def validity_rows(
    plans: Mapping[str, Plan],
    legalize: Legalize,
    *,
    seed: int,
    amplitudes: tuple[float, ...] = (0.1, 0.25, 0.5),
) -> Iterator[dict[str, object]]:
    """One row per plan, amplitude and tiling mode, in a fixed order.

    Parameters
    ----------
    plans : mapping of str to Plan
        Corpus plans of :func:`archlux.data.synthetic.generate_corpus` (each has a room
        ``sw``), visited in identifier order.
    legalize : callable
        :func:`archlux.legalize`.
    seed : int
        Root seed; the fault of a plan at an amplitude uses the named sub-seed
        ``j2/<plan_id>/<amplitude>``.
    amplitudes : tuple of float, optional
        Fault amplitudes in metres (default 0.1, 0.25 and 0.5).

    Yields
    ------
    dict of str to object
        A row keyed by :data:`FIELDS`; ``max_displacement_m`` is absent when the
        repair failed.
    """
    for plan_id, plan in sorted(plans.items()):
        ctx = b1_context(plan)
        for amplitude in amplitudes:
            fault_seed = derive(seed, f"j2/{plan_id}/{amplitude}")
            faulty, _ = corrupt(plan, seed=fault_seed, amplitude=amplitude)
            before = verify_exactly(faulty, ctx).valid
            for tiling in (False, True):
                yield {
                    "plan_id": plan_id,
                    "amplitude_m": amplitude,
                    "pavage": tiling,
                    "seed": fault_seed,
                    "valid_before": before,
                    **repair_check(faulty, ctx, legalize, plan_id=plan_id, tiling=tiling),
                }
