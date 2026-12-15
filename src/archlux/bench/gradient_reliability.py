"""Surrogate reliability on two-room plans (spec 1.3 / 1.5, ``experiments/j4_reliability.py``).

The reference is a frozen closed form (labelled ``closed_form``): nothing here is
physical. Three measures, each written as raw CSV rows:

- sign agreement of the surrogate gradient with the reference, per 45-degree sector, on
  held-out plans and on the plans Frank-Wolfe returned (:func:`write_reliability_rows`);
- predicted against realised gain of every Frank-Wolfe step (same file, ``fw_steps``);
- predicted against reference gain from the L1 plan to the optimized one, with the
  out-of-distribution flag (:func:`write_before_after_rows`).
"""

from __future__ import annotations

import csv
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

from archlux.arrays import FloatVector
from archlux.bench.ablation import LegalizeTrace
from archlux.data.synthetic import TWO_ROOM_OUTLINE
from archlux.light.evaluation import EvaluationCase, compare_before_after
from archlux.light.ood import FeatureEnvelope
from archlux.light.protocol import Surrogate
from archlux.light.reference import ClosedFormReference
from archlux.light.tokens import plan_to_vector
from archlux.light.trust import StepAudit, gradient_reliability, step_gain_audit
from archlux.types import Context, Orientation, Plan, Regulation, Room, Structure

__all__ = [
    "BEFORE_AFTER_HEADER",
    "RELIABILITY_HEADER",
    "Pair",
    "draw_two_rooms",
    "optimize_two_rooms",
    "write_before_after_rows",
    "write_reliability_rows",
]

RELIABILITY_HEADER = (
    "plans",
    "grouping",
    "group",
    "step_m",
    "n_points",
    "n_coords",
    "sign_agreement",
    "mean_cosine",
    "passed",
)
"""Columns of :func:`write_reliability_rows`."""

BEFORE_AFTER_HEADER = (
    "id",
    "azimuth",
    "predicted_gain_pct",
    "reference_gain_pct",
    "gap_pct",
    "displacement_l1_m",
    "status",
    "ood",
)
"""Columns of :func:`write_before_after_rows`."""

Pair = tuple[str, FloatVector, FloatVector, Orientation, None]
"""``(id, L1 vector, optimized vector, orientation, glazing)`` as
:func:`~archlux.light.evaluation.compare_before_after` reads it."""


def draw_two_rooms(rng: np.random.Generator, n: int) -> tuple[list[np.ndarray], list[Orientation]]:
    """Draw ``n`` two-room vectors (one cut between 4 and 8 m) and uniform azimuths.

    Parameters
    ----------
    rng : numpy.random.Generator
        Source of randomness; the draw consumes ``2 n`` uniforms from it.
    n : int
        Number of plans.

    Returns
    -------
    tuple
        The decision vectors and their orientations.
    """
    xs = [np.array([0.0, 0.0, c, 4.5, c, 0.0, 12.0 - c, 4.5]) for c in rng.uniform(4, 8, n)]
    return xs, [Orientation(float(d)) for d in rng.uniform(0.0, 360.0, n)]


def optimize_two_rooms(
    k: int,
    x: np.ndarray,
    deg: float,
    *,
    net: Surrogate,
    oracle: Surrogate,
    legalize: Callable[..., Plan],
    legalize_trace: LegalizeTrace,
) -> tuple[Pair, tuple[StepAudit, ...]]:
    """L1 plan, Frank-Wolfe plan and step audit of one held-out plan.

    Parameters
    ----------
    k : int
        Index of the plan; its identifier is ``t<k>``.
    x : numpy.ndarray
        Its decision vector (two bedrooms).
    deg : float
        Azimuth in degrees.
    net : Surrogate
        The surrogate Frank-Wolfe follows.
    oracle : Surrogate
        The reference each step is audited against.
    legalize, legalize_trace : callable
        :func:`archlux.legalize` and :func:`archlux.legalize_trace`, passed in because
        ``bench`` may not import ``api``.

    Returns
    -------
    tuple
        The before/after pair and the audit of every Frank-Wolfe step.
    """
    rooms = tuple(
        Room(id=f"r{i}", type="bedroom", x=x[4 * i], y=0.0, w=x[4 * i + 2], h=4.5) for i in (0, 1)
    )
    plan, ori = Plan(rooms, (), (), TWO_ROOM_OUTLINE), Orientation(deg)
    ctx = Context(
        structure=Structure(()),
        orientation=ori,
        outline=TWO_ROOM_OUTLINE,
        regulation=Regulation((), 1.0),
    )
    out, trace = legalize_trace(plan, ctx, objective=net)
    assert trace is not None  # an objective always yields a trace
    steps = step_gain_audit(net, oracle, [it.x for it in trace.iterations], ori)
    before = plan_to_vector(legalize(plan, ctx))
    return (f"t{k}", before, plan_to_vector(out), ori, None), steps


def write_reliability_rows(
    path: Path,
    net: Surrogate,
    oracle: Surrogate,
    groups: Sequence[tuple[str, Sequence[EvaluationCase]]],
    audits: Sequence[StepAudit],
) -> None:
    """Write sign agreement per plan group and sector, then over all Frank-Wolfe steps.

    Parameters
    ----------
    path : pathlib.Path
        CSV file to write.
    net, oracle : Surrogate
        The surrogate and its reference.
    groups : sequence of (str, sequence of EvaluationCase)
        Named plan sets (for example held-out and optimized plans).
    audits : sequence of StepAudit
        Audits of the Frank-Wolfe steps, summarized in one ``fw_steps`` row.
    """
    with path.open("w", newline="", encoding="utf-8") as handle:
        w = csv.writer(handle, lineterminator="\n")
        w.writerow(RELIABILITY_HEADER)
        for name, cases in groups:
            for r in gradient_reliability(net, oracle, cases, sector_deg=45.0):
                a = r.agreement
                if r.grouping in ("all", "azimuth"):
                    sign, cosine = f"{a.sign_agreement:.4f}", f"{a.mean_cosine:.4f}"
                    counts = (a.step, a.n_points, a.n_coordinates)
                    w.writerow((name, r.grouping, r.group, *counts, sign, cosine, r.passed))
        agree = np.mean([s.sign_agrees for s in audits])
        w.writerow(("fw_steps", "all", "all", "", len(audits), "", f"{agree:.4f}", "", ""))


def write_before_after_rows(
    path: Path,
    net: Surrogate,
    oracle: Surrogate,
    pairs: Sequence[Pair],
    envelope: FeatureEnvelope,
) -> None:
    """Write predicted and reference gains of each pair, with its OOD flag.

    Parameters
    ----------
    path : pathlib.Path
        CSV file to write.
    net, oracle : Surrogate
        The surrogate and the closed form it is compared with.
    pairs : sequence of Pair
        Before/after pairs of :func:`optimize_two_rooms`.
    envelope : FeatureEnvelope
        Training envelope; ``ood`` is its ``uncertain`` flag on the optimized plan.
    """
    with path.open("w", newline="", encoding="utf-8") as handle:
        w = csv.writer(handle, lineterminator="\n")
        w.writerow(BEFORE_AFTER_HEADER)
        rows = compare_before_after(net, ClosedFormReference(oracle), pairs)
        for p, b in zip(pairs, rows, strict=True):
            gains = (f"{b.predicted_gain_pct:.4f}", f"{b.reference_gain_pct:.4f}")
            gap = (f"{b.gap_pct:.4f}", f"{b.displacement_l1:.4f}")
            ood = envelope.check(p[2], p[3]).uncertain
            w.writerow((b.id, p[3].deg, *gains, *gap, b.status, ood))
