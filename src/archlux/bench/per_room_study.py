"""PLAN.md 6.1: per-room surrogate against plan-level surrogate (``experiments/p61_per_room.py``).

Preregistration: ``docs/preregistration/6.1-per-room-surrogate.md``. For every generated
plan held by the repository and each of eight azimuths, the plan is legalized once
(tiling, repair budget 16, regulatory minimum width 0.90 m), then Frank-Wolfe runs from it
within a 3 m budget under four objectives built on the same
:class:`~archlux.light.analytic.AnalyticSurrogate` (the B9 surrogate):

- ``plan``: the plan-level value (the sum of the room values), as in B9;
- ``area_mean``, ``soft_min``, ``share_above``: the explicit scalarisations of
  :mod:`archlux.light.scalarisation`, with their default temperature; the threshold of
  ``share_above`` is the median room intensity of the starting plan at that azimuth.

The primary outcome of a variant is **degenerate**: a room whose smaller side sits on the
regulatory ``min_width`` (within :data:`DEGENERATE_TOL_M`). The statistics and the page
are in :mod:`archlux.bench.per_room_report`.

What this measures: where the optimiser pushes the rooms. Not daylight: the surrogate is a
closed form, not a simulation.
"""

from __future__ import annotations

import csv
import json
import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from archlux.bench.stats import power
from archlux.errors import ArchluxError
from archlux.io.json_io import from_dict
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.objective import Daylight
from archlux.light.protocol import Surrogate
from archlux.light.scalarisation import Scalarisation, room_intensities
from archlux.seeds import derive
from archlux.types import SCALARISATIONS, Context, Orientation, Plan, Regulation, Structure

__all__ = [
    "ARMS",
    "AZIMUTHS",
    "B9_RATE",
    "BUDGET_M",
    "DEGENERATE_TOL_M",
    "MIN_WIDTH_M",
    "RAW_COLUMNS",
    "REPAIR_BUDGET",
    "SEED",
    "load_generated_plans",
    "plan_rows",
    "regulatory_context",
    "required_pairs",
    "write_raw",
]

SEED = 17
"""Root seed of the preregistration: ``derive(17, "6.1/<plan>/<azimuth>")``."""
MIN_WIDTH_M = 0.90
"""Regulatory minimum width (``archlux.preset("fr/new-collective-housing")``)."""
BUDGET_M = 3.0
"""Frank-Wolfe displacement budget, as in B9."""
REPAIR_BUDGET = 16
"""Tiling repair budget of the legalization, as in B9 (``j8_generation.py``)."""
AZIMUTHS = tuple(range(0, 360, 45))
"""Eight azimuths, as in B9."""
DEGENERATE_TOL_M = 1e-3
"""A room sits on the minimum width when its smaller side is within 1 mm of it."""
B9_RATE = 20 / 48
"""Share of B9 variants pushing a room to the 0.50 m floor: the effect sized for power."""
ARMS = ("plan", *SCALARISATIONS)
"""The plan-level reference arm, then one arm per scalarisation."""

RAW_COLUMNS = (
    "plan",
    "azimuth",
    "seed",
    "arm",
    "status",
    "n_rooms",
    "threshold",
    "smallest_side_start_m",
    "smallest_side_m",
    "smallest_area_m2",
    "rooms_at_min_width",
    "degenerate",
    "plan_value_before",
    "plan_value_after",
    "min_intensity_before",
    "min_intensity_after",
    "iterations",
)
"""Columns of ``p61_per_room_raw.csv``, one row per (plan, azimuth, arm)."""

Row = dict[str, Any]
LegalizeTrace = Callable[..., tuple[Plan, Any]]
"""``archlux.legalize_trace``: returns the plan and its Frank-Wolfe trace."""
SURROGATE = AnalyticSurrogate(target_indicator="sDA")


def required_pairs(*, power_target: float = 0.80, alpha: float = 0.05) -> int:
    """Smallest number of (plan, azimuth) pairs that detects the B9 effect.

    The paired difference of the binary outcome is approximated by a one-sample t-test
    (:func:`archlux.bench.stats.power`): mean :data:`B9_RATE` (every degenerate variant
    removed), standard deviation ``sqrt(p (1 - p))``, at the Holm level ``alpha / 3`` of
    the smallest p-value.

    Parameters
    ----------
    power_target : float, optional
        Required power.
    alpha : float, optional
        Family-wise error rate.

    Returns
    -------
    int
        Number of pairs.
    """
    sigma = math.sqrt(B9_RATE * (1.0 - B9_RATE))
    n = 2
    while power(B9_RATE, sigma, n=n, alpha=alpha / len(SCALARISATIONS)) < power_target:
        n += 1
    return n


def load_generated_plans(path: Path) -> dict[str, Plan]:
    """Generated plans stored in the repository: ``timing_plans`` of ``j9_inputs.json``.

    Parameters
    ----------
    path : pathlib.Path
        ``results/j9_inputs.json``.

    Returns
    -------
    dict
        Proposed (generated) plan by name, sorted by name.
    """
    data = json.loads(path.read_text(encoding="utf-8"))["timing_plans"]
    return {name: from_dict(data[name]["proposed"]) for name in sorted(data)}


def regulatory_context(plan: Plan, azimuth: float) -> Context:
    """B9's context with the regulatory minimum width and no minimum area.

    Parameters
    ----------
    plan : Plan
        Plan whose outline and room types define the context.
    azimuth : float
        Orientation, in degrees.

    Returns
    -------
    Context
        No structure, the plan's outline, ``min_width = 0.90`` m.
    """
    kinds = tuple(sorted({r.type for r in plan.rooms}))
    return Context(
        structure=Structure(load_bearing_walls=(), columns=()),
        orientation=Orientation(deg=float(azimuth)),
        outline=plan.outline,
        regulation=Regulation(min_areas=(), min_width=MIN_WIDTH_M),
        program=kinds,
    )


def _vector(plan: Plan) -> np.ndarray:
    return np.array([v for r in plan.rooms for v in (r.x, r.y, r.w, r.h)], dtype=float)


def _objective(arm: str, threshold: float) -> Surrogate:
    if arm == "plan":
        return SURROGATE
    spec = Scalarisation(arm, threshold=threshold if arm == "share_above" else None)  # type: ignore[arg-type]
    return Daylight(SURROGATE, q_hat=0.0, pessimistic=False, scalarisation=spec)


def _measures(plan: Plan, orientation: Orientation, prefix: str) -> Row:
    x = _vector(plan)
    return {
        f"plan_value_{prefix}": SURROGATE.evaluate(x, orientation),
        f"min_intensity_{prefix}": float(room_intensities(SURROGATE, x, orientation).min()),
    }


def _arm_row(valid: Plan, ctx: Context, arm: str, threshold: float, legalize: LegalizeTrace) -> Row:
    try:
        variant, trace = legalize(valid, ctx, objective=_objective(arm, threshold), budget=BUDGET_M)
    except ArchluxError as error:
        return {"status": type(error).__name__}
    sides = [min(r.w, r.h) for r in variant.rooms]
    at_min = sum(s <= MIN_WIDTH_M + DEGENERATE_TOL_M for s in sides)
    return {
        "status": "ok",
        "smallest_side_m": min(sides),
        "smallest_area_m2": min(r.w * r.h for r in variant.rooms),
        "rooms_at_min_width": at_min,
        "degenerate": at_min > 0,
        "iterations": len(trace.iterations) if trace is not None else 0,
        **_measures(variant, ctx.orientation, "after"),
    }


def _azimuth_rows(base: Row, valid: Plan, azimuth: int, legalize: LegalizeTrace) -> list[Row]:
    ctx = regulatory_context(valid, azimuth)
    threshold = float(np.median(room_intensities(SURROGATE, _vector(valid), ctx.orientation)))
    start = base | {
        "threshold": threshold,
        "smallest_side_start_m": min(min(r.w, r.h) for r in valid.rooms),
    }
    start |= _measures(valid, ctx.orientation, "before")
    return [start | {"arm": arm} | _arm_row(valid, ctx, arm, threshold, legalize) for arm in ARMS]


def plan_rows(name: str, proposed: Plan, legalize_trace: LegalizeTrace) -> list[Row]:
    """Every raw row of one generated plan: eight azimuths x four arms.

    Parameters
    ----------
    name : str
        Plan name.
    proposed : Plan
        Generated plan.
    legalize_trace : callable
        :func:`archlux.legalize_trace`, injected: ``bench`` may not import ``api``.

    Returns
    -------
    list of dict
        Rows keyed by :data:`RAW_COLUMNS` (missing measures left empty on a failure).
    """
    valid: Plan | None = None
    failure = ""
    try:
        valid = legalize_trace(
            proposed,
            regulatory_context(proposed, 0.0),
            tiling=True,
            repair_budget=REPAIR_BUDGET,
        )[0]
    except ArchluxError as error:
        failure = f"legalize:{type(error).__name__}"
    rows: list[Row] = []
    for azimuth in AZIMUTHS:
        base: Row = {
            "plan": name,
            "azimuth": azimuth,
            "seed": derive(SEED, f"6.1/{name}/{azimuth}"),
            "n_rooms": len(proposed.rooms),
        }
        if valid is None:
            rows += [base | {"arm": arm, "status": failure} for arm in ARMS]
        else:
            rows += _azimuth_rows(base, valid, azimuth, legalize_trace)
    return rows


def write_raw(path: Path, rows: list[Row]) -> None:
    """Write the raw rows, one per (plan, azimuth, arm), in :data:`RAW_COLUMNS` order.

    Parameters
    ----------
    path : pathlib.Path
        Output CSV.
    rows : list of dict
        Output of :func:`plan_rows`.
    """
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=RAW_COLUMNS, restval="", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: _cell(row.get(k, "")) for k in RAW_COLUMNS})


def _cell(value: object) -> object:
    return f"{value:.9g}" if isinstance(value, float) else value
