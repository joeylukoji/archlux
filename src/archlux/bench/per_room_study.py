"""PLAN.md 6.1: per-room surrogate against plan-level surrogate (``experiments/p61_per_room.py``).

Follows the frozen preregistration ``docs/preregistration/6.1-per-room-surrogate.md``:

- **plans**: the HouseDiffusion plans of J8/J9 the repository publishes
  (``results/p61_inputs.json``, rebuilt by ``experiments/p61_inputs.py``), the six B9
  plans excluded, in the order of a permutation seeded by ``derive(17, "6.1/plans")``;
  the first :data:`N_PLANS` that the legalization accepts (tiling, repair budget 16,
  regulatory ``min_width`` 0.90 m) are kept, each at eight azimuths;
- **plan-level arm**: Frank-Wolfe on :class:`~archlux.light.analytic.AnalyticSurrogate`;
- **per-room arms**: Frank-Wolfe on an explicit scalarisation
  (:mod:`archlux.light.scalarisation`) of a per-room surrogate trained on synthetic typed
  four-room plans labelled per room by the frozen
  :class:`~archlux.light.split_flux.SplitFluxOracle` (seed ``derive(17, "6.1/train")``):
  the analytic room values rescaled per room
  (:class:`~archlux.bench.room_selection.RoomAffineSurrogate`). The threshold of
  ``share_above`` is the median per-room intensity of the training labels.

A variant is **saturated** when a room's smaller side is ``<= min_width + 0.001`` m.
Statistics and page: :mod:`archlux.bench.per_room_report`. What this measures: where the
optimiser pushes the rooms; not daylight (the surrogates are closed forms).
"""

from __future__ import annotations

import csv
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from archlux.bench.room_selection import (
    RoomAffineSurrogate,
    _fit_rooms as fit_rooms,
    four_room_variants,
)
from archlux.errors import ArchluxError
from archlux.io.json_io import from_dict
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.objective import Daylight
from archlux.light.protocol import Surrogate
from archlux.light.scalarisation import Scalarisation
from archlux.light.split_flux import SplitFluxOracle
from archlux.seeds import derive
from archlux.types import SCALARISATIONS, Context, Orientation, Plan, Regulation, Structure

__all__ = [
    "ARMS",
    "AZIMUTHS",
    "B9_PLANS",
    "BUDGET_M",
    "MIN_WIDTH_M",
    "N_PLANS",
    "RAW_COLUMNS",
    "REPAIR_BUDGET",
    "SATURATION_TOL_M",
    "SEED",
    "PerRoomModel",
    "draw_order",
    "load_generated_plans",
    "plan_rows",
    "regulatory_context",
    "select_plans",
    "train_per_room",
    "write_raw",
]

SEED = 17
"""Root seed of the preregistration."""
MIN_WIDTH_M = 0.90
"""Regulatory minimum width (``archlux.preset("fr/new-collective-housing")``)."""
BUDGET_M = 3.0
"""Frank-Wolfe displacement budget, as in B9."""
REPAIR_BUDGET = 16
"""Tiling repair budget of the legalization, as in B9 (``j8_generation.py``)."""
AZIMUTHS = tuple(range(0, 360, 45))
"""Eight azimuths, 0 to 315 degrees."""
SATURATION_TOL_M = 1e-3
"""A room is at the floor when its smaller side is ``<= min_width + 1 mm``."""
N_PLANS = 40
"""Frozen sample size: 40 plans x 8 azimuths = 320 variants."""
B9_PLANS = frozenset(
    f"divers/{p}" for p in ("hd0012", "hd0013", "hd0016", "hd0018", "hd0022", "hd0026")
)
"""The six plans that generated the hypothesis, excluded."""
N_TRAIN_SOURCES = 200
"""Synthetic four-room source plans of the training set (4 azimuths each)."""
ARMS = ("plan", *SCALARISATIONS)
"""The plan-level reference arm, then one arm per scalarisation."""

RAW_COLUMNS = (
    "plan",
    "conditioning",
    "azimuth",
    "seed",
    "arm",
    "scalarisation",
    "status",
    "n_rooms",
    "smallest_side_start_m",
    "smallest_side_m",
    "smallest_area_m2",
    "rooms_at_min_width",
    "saturated",
    "objective_before",
    "objective_after",
    "plan_value_before",
    "plan_value_after",
    "iterations",
)
"""Columns of ``p61_per_room_raw.csv``, one row per (plan, azimuth, arm)."""

Row = dict[str, Any]
LegalizeTrace = Callable[..., tuple[Plan, Any]]
"""``archlux.legalize_trace``: returns the plan and its Frank-Wolfe trace."""
PLAN_LEVEL = AnalyticSurrogate(target_indicator="sDA")


@dataclass(frozen=True, slots=True)
class PerRoomModel:
    """The trained per-room surrogate and the ``share_above`` threshold.

    Attributes
    ----------
    surrogate : RoomAffineSurrogate
        Analytic room values rescaled on the oracle's room labels.
    threshold : float
        Median per-room intensity (label per square metre) of the training set.
    n_rooms : int
        Training rooms.
    """

    surrogate: RoomAffineSurrogate
    threshold: float
    n_rooms: int


def train_per_room(*, seed: int = SEED, n_sources: int = N_TRAIN_SOURCES) -> PerRoomModel:
    """Train the per-room surrogate on synthetic plans, disjoint from the optimised ones.

    Parameters
    ----------
    seed : int, optional
        Root seed; the training seed is ``derive(seed, "6.1/train")``.
    n_sources : int, optional
        Synthetic four-room source plans (4 azimuths each).

    Returns
    -------
    PerRoomModel
        The surrogate and the threshold, both fixed before any optimisation.
    """
    train = four_room_variants(n_sources, seed=derive(seed, "6.1/train"), prefix="p61")
    oracle = SplitFluxOracle(target_indicator="sDA")
    surrogate = fit_rooms(AnalyticSurrogate(target_indicator="sDA"), oracle, train)
    intensities = np.concatenate(
        [oracle.evaluate_rooms(v.x, v.orientation) / (v.x[2::4] * v.x[3::4]) for v in train]
    )
    return PerRoomModel(surrogate, float(np.median(intensities)), int(intensities.size))


def load_generated_plans(path: Path) -> dict[str, tuple[str, Plan]]:
    """Generated plans of ``results/p61_inputs.json``: name to (conditioning, plan).

    Parameters
    ----------
    path : pathlib.Path
        ``results/p61_inputs.json``.

    Returns
    -------
    dict
        ``"<conditioning>/<sheet>"`` to its conditioning and proposed plan.
    """
    data = json.loads(path.read_text(encoding="utf-8"))["plans"]
    return {n: (data[n]["conditioning"], from_dict(data[n]["proposed"])) for n in sorted(data)}


def draw_order(names: list[str], *, seed: int = SEED) -> list[str]:
    """Preregistered order: B9 plans removed, permutation seeded by ``derive(seed, "6.1/plans")``.

    Parameters
    ----------
    names : list of str
        Plan names.
    seed : int, optional
        Root seed.

    Returns
    -------
    list of str
        The eligible names, permuted.
    """
    eligible = sorted(n for n in names if n not in B9_PLANS)
    order = np.random.default_rng(derive(seed, "6.1/plans")).permutation(len(eligible))
    return [eligible[int(k)] for k in order]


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


def select_plans(
    plans: dict[str, tuple[str, Plan]],
    legalize_trace: LegalizeTrace,
    *,
    n_plans: int = N_PLANS,
) -> tuple[list[tuple[str, str, Plan]], list[tuple[str, str]]]:
    """Legalize the plans in the preregistered order until ``n_plans`` are accepted.

    Parameters
    ----------
    plans : dict
        Output of :func:`load_generated_plans`.
    legalize_trace : callable
        :func:`archlux.legalize_trace`, injected: ``bench`` may not import ``api``.
    n_plans : int, optional
        Plans to keep.

    Returns
    -------
    tuple of list
        Kept ``(name, conditioning, legalized plan)``, and the ``(name, error)`` skipped
        before the last kept one.
    """
    kept: list[tuple[str, str, Plan]] = []
    skipped: list[tuple[str, str]] = []
    for name in draw_order(list(plans)):
        if len(kept) == n_plans:
            break
        conditioning, proposed = plans[name]
        ctx = regulatory_context(proposed, 0.0)
        try:
            valid = legalize_trace(proposed, ctx, tiling=True, repair_budget=REPAIR_BUDGET)[0]
        except ArchluxError as error:
            skipped.append((name, type(error).__name__))
            continue
        kept.append((name, conditioning, valid))
    return kept, skipped


def _vector(plan: Plan) -> np.ndarray:
    return np.array([v for r in plan.rooms for v in (r.x, r.y, r.w, r.h)], dtype=float)


def _objective(arm: str, model: PerRoomModel) -> Surrogate:
    if arm == "plan":
        return PLAN_LEVEL
    spec = Scalarisation(arm, threshold=model.threshold if arm == "share_above" else None)  # type: ignore[arg-type]
    return Daylight(model.surrogate, q_hat=0.0, pessimistic=False, scalarisation=spec)


def _values(plan: Plan, objective: Surrogate, orientation: Orientation, when: str) -> Row:
    x = _vector(plan)
    return {
        f"objective_{when}": objective.evaluate(x, orientation),
        f"plan_value_{when}": PLAN_LEVEL.evaluate(x, orientation),
    }


def _arm_row(valid: Plan, ctx: Context, objective: Surrogate, legalize: LegalizeTrace) -> Row:
    row = _values(valid, objective, ctx.orientation, "before")
    try:
        variant, trace = legalize(valid, ctx, objective=objective, budget=BUDGET_M)
    except ArchluxError as error:
        return row | {"status": type(error).__name__}
    sides = [min(r.w, r.h) for r in variant.rooms]
    at_min = sum(s <= MIN_WIDTH_M + SATURATION_TOL_M for s in sides)
    return row | {
        "status": "ok",
        "smallest_side_m": min(sides),
        "smallest_area_m2": min(r.w * r.h for r in variant.rooms),
        "rooms_at_min_width": at_min,
        "saturated": at_min > 0,
        "iterations": len(trace.iterations) if trace is not None else 0,
        **_values(variant, objective, ctx.orientation, "after"),
    }


def plan_rows(
    name: str,
    conditioning: str,
    valid: Plan,
    model: PerRoomModel,
    legalize_trace: LegalizeTrace,
) -> list[Row]:
    """Every raw row of one legalized plan: eight azimuths x four arms.

    Parameters
    ----------
    name : str
        Plan name.
    conditioning : str
        HouseDiffusion conditioning of the plan (J8).
    valid : Plan
        The plan legalized at ``min_width`` 0.90 m, start of every arm.
    model : PerRoomModel
        Output of :func:`train_per_room`.
    legalize_trace : callable
        :func:`archlux.legalize_trace`, injected.

    Returns
    -------
    list of dict
        Rows keyed by :data:`RAW_COLUMNS`.
    """
    rows: list[Row] = []
    start = min(min(r.w, r.h) for r in valid.rooms)
    for azimuth in AZIMUTHS:
        ctx = regulatory_context(valid, azimuth)
        base: Row = {
            "plan": name,
            "conditioning": conditioning,
            "azimuth": azimuth,
            "seed": derive(SEED, f"6.1/{name}/{azimuth}"),
            "n_rooms": len(valid.rooms),
            "smallest_side_start_m": start,
        }
        for arm in ARMS:
            label = {"arm": arm, "scalarisation": "none" if arm == "plan" else arm}
            row = _arm_row(valid, ctx, _objective(arm, model), legalize_trace)
            rows.append(base | label | row)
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
