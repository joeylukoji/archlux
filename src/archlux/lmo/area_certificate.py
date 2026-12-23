"""Search for an infeasibility certificate that uses the minimum areas.

When the rows of a polytope contradict each other only once the minimum areas are
counted, multipliers of the rows alone prove nothing. The auxiliary problem of
:func:`archlux.lmo.solver.phase_one` is then solved with tangents of ``w h = a``, added
where its solution falls short of a minimum area (Kelley, 1960), until the rows and the
tangents contradict each other or no area is short.

Nothing here is trusted: the result is a claim, and
:func:`archlux.certify.farkas.verify_infeasibility` rebuilds every tangent exactly from
the minimum areas before accepting it.
"""

from __future__ import annotations

from collections.abc import Mapping
from math import sqrt
from typing import TYPE_CHECKING

from archlux.arrays import FloatVector
from archlux.lmo.cuts import Cut, area_cut
from archlux.lmo.solver import PhaseOne, phase_one
from archlux.tolerances import AREA_PROOF_M2

if TYPE_CHECKING:
    from archlux.geom.polytope import Polytope

__all__ = ["area_certificate"]

_INITIAL_TANGENTS = 9
"""Tangents per room before the first solve, spread evenly in aspect ratio."""
_WIDEST_RATIO = 8.0
"""Largest ``w / sqrt(a)`` of the initial tangents, and the inverse of the smallest."""
_MAX_ROUNDS = 12
"""Refinements of the auxiliary problem before giving up."""
_CLEAR_CONFLICT_M = 1e-4
"""Total violation, in metres, above which refining the tangents adds nothing."""


def area_certificate(
    poly: Polytope, minima: Mapping[str, float]
) -> tuple[FloatVector, FloatVector, tuple[tuple[str, float, float], ...]] | None:
    """Multipliers of the rows, the equalities and the area tangents that conflict.

    Parameters
    ----------
    poly : Polytope
        Domain to prove empty of any plan that meets ``minima``.
    minima : mapping of str to float
        Minimum area of each room, in square metres; zero or less means none.

    Returns
    -------
    tuple or None
        ``(y, z, tangents)``, each tangent being ``(room, slope, weight)`` for
        ``slope w + (a / slope) h >= 2 a``; ``None`` when no conflict was found.

    Guarantees
    ----------
    - Geometric: **none**, by design. Only the exact check of the result is a proof.
    """
    need = {room: area for room, area in minima.items() if area > 0.0}
    cuts, phase = _conflict(poly, need)
    if phase is None or phase.total <= 0.0:
        return None
    tangents = tuple(
        (_room_of(cut), dict(cut.coefficients)[f"{_room_of(cut)}.w"], float(weight))
        for cut, weight in zip(cuts, phase.cut_weights, strict=True)
        if weight > 0.0
    )
    return phase.y, phase.z, tangents


def _conflict(poly: Polytope, need: Mapping[str, float]) -> tuple[list[Cut], PhaseOne | None]:
    """The tangents of the last auxiliary problem solved, and its optimum.

    Parameters
    ----------
    poly
        Domain of the auxiliary problem.
    need
        Positive minimum area of each room, by identifier.

    Returns
    -------
    tuple
        The tangents, and the optimum over them (``None`` when the solver finds none).
    """
    cuts = [cut for room, area in need.items() for cut in _initial_tangents(room, area)]
    phase = phase_one(poly, cuts)
    for _ in range(_MAX_ROUNDS):
        if phase is None or phase.total > _CLEAR_CONFLICT_M:
            break
        added = _tangents_where_short(poly, phase.x, need)
        if not added:
            break
        cuts += added
        phase = phase_one(poly, cuts)
    return cuts, phase


def _room_of(cut: Cut) -> str:
    """Identifier of the room a tangent is about.

    Parameters
    ----------
    cut
        Tangent built by :func:`archlux.lmo.cuts.area_cut`.

    Returns
    -------
    str
        The room identifier, prefix of the variables of the cut.
    """
    return cut.coefficients[0][0].rsplit(".", 1)[0]


def _initial_tangents(room: str, area: float) -> list[Cut]:
    """Tangents of ``w h = area`` at points spread evenly in aspect ratio.

    Parameters
    ----------
    room
        Room identifier.
    area
        Minimum area of the room, in square metres.

    Returns
    -------
    list of Cut
        ``_INITIAL_TANGENTS`` tangents.
    """
    side = sqrt(area)
    steps = [2.0 * k / (_INITIAL_TANGENTS - 1) - 1.0 for k in range(_INITIAL_TANGENTS)]
    return [
        area_cut(side * _WIDEST_RATIO**step, side / _WIDEST_RATIO**step, area, room=room)
        for step in steps
    ]


def _tangents_where_short(poly: Polytope, x: FloatVector, need: Mapping[str, float]) -> list[Cut]:
    """One tangent per room of ``x`` below its minimum area, at its aspect ratio.

    Parameters
    ----------
    poly
        Polytope providing the columns.
    x
        Point of the auxiliary problem.
    need
        Positive minimum area of each room, by identifier.

    Returns
    -------
    list of Cut
        The new tangents; empty when every room meets its minimum.
    """
    cuts: list[Cut] = []
    for room, area in need.items():
        width, height = float(x[poly.index[f"{room}.w"]]), float(x[poly.index[f"{room}.h"]])
        if width > 0.0 and height > 0.0 and width * height + AREA_PROOF_M2 < area:
            cuts.append(area_cut(width, height, area, room=room))
    return cuts
