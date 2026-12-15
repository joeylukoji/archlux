"""What a certificate covers: active constraints, gap-only proofs, budget labels, scope.

Split from :mod:`archlux.api` (tech-debt D1); import from there.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from archlux.geom.graph import RelativeOrder
from archlux.geom.polytope import (
    Polytope,
)
from archlux.geom.rectilinear import (
    RectilinearRoom,
)
from archlux.lmo.solver import LPSolution
from archlux.tolerances import SNAP_M
from archlux.types import GeometricProof

if TYPE_CHECKING:
    pass


_DUAL_THRESHOLD = 1e-9


def _active_origins(sol: LPSolution, poly: Polytope) -> tuple[str, ...]:
    """Labels of the rows, inequalities and equalities, with a non-zero Farkas weight.

    Without a certificate nothing is identified; listing every constraint, as before
    batch 1.5c, wrongly presented all of them as conflicting.

    Parameters
    ----------
    sol
        Solver result carrying the Farkas certificate.
    poly
        Polytope the certificate is about.

    Returns
    -------
    tuple of str
        Labels of the rows with a non-zero Farkas weight; empty without a certificate.
    """
    labels: list[str] = []
    if sol.farkas_certificate is not None:
        labels += [
            label
            for label, weight in zip(poly.origins, sol.farkas_certificate, strict=True)
            if abs(float(weight)) > _DUAL_THRESHOLD
        ]
    if sol.farkas_certificate_eq is not None:
        labels += [
            label
            for label, weight in zip(poly.eq_labels(), sol.farkas_certificate_eq, strict=True)
            if abs(float(weight)) > _DUAL_THRESHOLD
        ]
    return tuple(labels)


def _only_a_gap(geometric_proof: GeometricProof, budget: float | None) -> bool:
    """The proof fails on a gap and on nothing else, read from its flags, never its text.

    Parameters
    ----------
    geometric_proof
        Exact proof of the plan.
    budget
        Displacement budget, or ``None``.

    Returns
    -------
    bool
        ``True`` when the proof fails on a gap and on nothing else.
    """
    return (
        geometric_proof.gaps
        and not geometric_proof.overlap
        and geometric_proof.areas_ok
        and geometric_proof.structure_kept
        and (budget is None or geometric_proof.max_displacement <= budget + SNAP_M)
    )


GRID_LABEL = "tiling grid"
"""Scope entry of the tiling equalities (``tiling=True``)."""


def budget_label(budget: float) -> str:
    """Scope entry of the displacement budget.

    Parameters
    ----------
    budget
        Displacement budget in metres, or ``None``.

    Returns
    -------
    str or None
        Scope entry naming the displacement budget, or ``None`` without a budget.
    """
    return f"budget {budget:g} m"


def _scope(
    order: RelativeOrder,
    merges: tuple[RectilinearRoom, ...],
    grid: bool,
    budget: float | None,
) -> tuple[str, ...]:
    """Restrictions of the solver's domain beyond the relative order, as built.

    Parameters
    ----------
    order
        Relative order of the rooms.
    merges
        Fused rooms, decomposed into sub-rectangles.
    grid
        Tiling grid, or ``None``.
    budget
        Displacement budget, or ``None``.

    Returns
    -------
    tuple of str
        Restrictions of the solver's domain beyond the relative order, as built.
    """
    scope: list[str] = []
    if order.wall_sides:
        scope.append("load-bearing sides")
    if merges:
        scope.append("fused-room seams and area shares")
    if order.shared_sides:
        scope.append("one shared side per fused room straddling a wall")
    if grid:
        scope.append(GRID_LABEL)
    if budget is not None:
        scope.append(budget_label(budget))
    return tuple(scope)
