"""One plan under eight orientations (milestone 3 review, ``experiments/j3_orientation.py``).

The plan is a 12 x 9 m 2 x 2 tiling, living rooms on the west, bedrooms on the east. For
each azimuth it is legalized twice: without objective (the L1 projection) and with a
daylight objective. The distance between the two says how much the objective moves the
plan at that azimuth. The dependence on the azimuth is summarized by a circular-linear
fit, which is descriptive: eight equally spaced angles are uniform by design, so a
Rayleigh test could not reject anything.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass

import numpy as np

from archlux.orient.circular import circular_linear_regression
from archlux.types import Context, Orientation, Plan, Regulation, Room, Structure

__all__ = ["QUAD_OUTLINE", "SweepPoint", "harmonic_summary", "orientation_sweep", "quad_plan"]

QUAD_OUTLINE = ((0.0, 0.0), (12.0, 0.0), (12.0, 9.0), (0.0, 9.0))
"""Outline of :func:`quad_plan`, in metres."""

_QUAD_ROOMS = (
    ("sw", "living_room", 0, 0),
    ("se", "bedroom", 6, 0),
    ("nw", "living_room", 0, 4.5),
    ("ne", "bedroom", 6, 4.5),
)


def quad_plan() -> Plan:
    """The 2 x 2 tiling of :data:`QUAD_OUTLINE` into four 6 x 4.5 m rooms.

    Returns
    -------
    Plan
        Rooms ``sw`` and ``nw`` (living rooms), ``se`` and ``ne`` (bedrooms), no wall.
    """
    rooms = tuple(Room(id=i, type=t, x=x, y=y, w=6, h=4.5) for i, t, x, y in _QUAD_ROOMS)
    return Plan(rooms, (), (), QUAD_OUTLINE)


@dataclass(frozen=True)
class SweepPoint:
    """The plan chosen at one azimuth, and how far the objective moved it.

    Attributes
    ----------
    deg : int
        Azimuth in degrees.
    plan : Plan
        The plan legalized with the objective.
    moved : float
        Sum over rooms of ``|w - w_L1| + |h - h_L1|``, in metres.
    """

    deg: int
    plan: Plan
    moved: float


def orientation_sweep(
    plan: Plan,
    regulation: Regulation,
    legalize: Callable[..., Plan],
    objective: object,
    *,
    azimuths: Iterable[int] = range(0, 360, 45),
) -> list[SweepPoint]:
    """Legalize ``plan`` at each azimuth, with and without ``objective``.

    Parameters
    ----------
    plan : Plan
        The plan to sweep; its outline is the context's.
    regulation : Regulation
        Regulation of every context.
    legalize : callable
        :func:`archlux.legalize`, passed in because ``bench`` may not import ``api``.
    objective : object
        The objective handed to ``legalize`` (a surrogate or a daylight objective).
    azimuths : iterable of int, optional
        Azimuths in degrees (default every 45 degrees).

    Returns
    -------
    list of SweepPoint
        One point per azimuth, in order.
    """
    points = []
    for deg in azimuths:
        ctx = Context(
            structure=Structure(()),
            orientation=Orientation(float(deg)),
            outline=plan.outline,
            regulation=regulation,
        )
        l1 = {r.id: r for r in legalize(plan, ctx).rooms}
        out = legalize(plan, ctx, objective=objective)
        moved = sum(abs(r.w - l1[r.id].w) + abs(r.h - l1[r.id].h) for r in out.rooms)
        points.append(SweepPoint(deg, out, moved))
    return points


def harmonic_summary(points: list[SweepPoint]) -> tuple[float, float, float]:
    r"""Fit ``moved ~ a cos(theta) + b sin(theta) + c`` over the sweep.

    Parameters
    ----------
    points : list of SweepPoint
        A sweep of at least three azimuths.

    Returns
    -------
    tuple of float
        Amplitude :math:`\sqrt{a^2 + b^2}` in metres, azimuth of its peak in degrees
        (in ``[0, 360)``), and the coefficient of determination.
    """
    moves = [p.moved for p in points]
    fit = circular_linear_regression(
        np.array([p.deg for p in points], dtype=float), np.asarray(moves, dtype=float)
    )
    mean = sum(moves) / len(moves)
    r2 = 1 - sum(fit.residuals**2) / sum((m - mean) ** 2 for m in moves)
    amplitude = math.hypot(fit.a, fit.b)
    return amplitude, math.degrees(math.atan2(fit.b, fit.a)) % 360, float(r2)
