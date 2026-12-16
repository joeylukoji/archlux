"""archlux's L1 legalization on a relative order read from **another** plan (PLAN.md 6.5).

:func:`archlux.legalize` reads the relative order from the proposed plan and solves the
L1 LP in that one cell of the space of plans. :func:`legalize_in_order` solves the same
LP (same polytope builder, same tiling grid, same area cuts, same exact proof) in the
cell of ``order_plan``, while still measuring the displacement from ``plan``.

With ``order_plan`` = the MILP solution of :mod:`archlux.bench.milp_repair`, this is
the "MILP order" arm of the ablation *heuristic order vs MILP order*: it replaces the
MILP's discretized coordinates by the exact continuous optimum of the order the MILP
chose. The difference with :func:`archlux.legalize` is then **only** the order.

Layering: ``geom``, ``lmo`` and ``certify`` only; no ``api`` (``ARCHITECTURE.md`` §5).
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from archlux.certify.proof import verify_exactly
from archlux.errors import Infeasible, InvariantViolation
from archlux.geom.graph import deduce_order
from archlux.geom.polytope import build_polytope, devectorize, extend_l1_slack, vectorize
from archlux.geom.rectilinear import minimum_area_shares
from archlux.geom.tiling import deduce_grid, extend_tiling, snap_to_grid
from archlux.lmo.cuts import solve_with_areas
from archlux.types import Certificate, Context, Plan

__all__ = ["legalize_in_order"]


def legalize_in_order(
    plan: Plan, context: Context, order_plan: Plan, /, *, tiling: bool = True
) -> Plan:
    """Closest valid plan to ``plan`` (L1) in the relative order of ``order_plan``.

    Parameters
    ----------
    plan : Plan
        Proposed plan: the displacement is measured from it.
    context : Context
        Outline (mandatory here), load-bearing walls and regulation.
    order_plan : Plan
        A plan with the same room identifiers whose relative order, load-bearing sides
        and (with ``tiling``) grid incidences define the cell. It must tile the outline
        when ``tiling`` is true (a valid plan does).
    tiling : bool, optional
        Impose the grid of ``order_plan`` (default ``True``), as ``legalize(tiling=True)``
        imposes the grid of the proposed plan.

    Returns
    -------
    Plan
        The L1 optimum of that cell, with an exact geometric certificate.

    Raises
    ------
    Infeasible
        The cell admits no plan under the area cuts (not verified exactly).
    InvariantViolation
        The LP optimum fails the exact proof.
    GridNotRecoverable
        ``order_plan`` does not tile the outline.
    """
    grid = deduce_grid(order_plan, context, repair_budget=0) if tiling else None
    source = order_plan if grid is None else snap_to_grid(order_plan, grid)
    order = deduce_order(source, structure=context.structure)
    base = build_polytope(order, context)
    geometric = extend_tiling(base, grid) if grid is not None else base
    x_ref = vectorize(plan, base.index)
    l1 = extend_l1_slack(geometric, x_ref)
    costs = np.concatenate([np.zeros(len(x_ref)), np.ones(len(x_ref))])
    minima = minimum_area_shares(plan.rooms, (), context.regulation)
    sol = solve_with_areas(l1, costs, context, plan.rooms, minima=minima)
    if sol.status != "optimal":
        raise Infeasible(
            sol.farkas_certificate, ("relative order of order_plan",), scope=("tiling grid",)
        )
    out = replace(devectorize(sol.x, plan, l1.index), outline=context.outline, certificate=None)
    proof = verify_exactly(out, context, reference=plan)
    if not proof.valid:
        raise InvariantViolation(proof.violations)
    return replace(out, certificate=Certificate(geometry=proof))
