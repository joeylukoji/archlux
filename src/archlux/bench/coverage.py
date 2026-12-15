"""Conformal coverage on held-out and on optimizer-chosen plans (``experiments/j5_coverage.py``).

Milestone 5 review (PLAN.md phase 2). Each run calibrates a conformal interval on 220
two-room plans, then measures its coverage on two samples:

- ``exchangeable``: 280 fresh plans drawn like the calibration set;
- ``selected``: 80 fresh starting plans, each moved by Frank-Wolfe under the
  pessimistic daylight objective of the calibrated interval. The optimizer chooses
  where the plans go, so they are no longer exchangeable with the calibration set.

Every draw uses a named sub-seed of the run (``cal/<run>``, ``starts/<run>``,
``test/<run>``): no stream is shared between runs or samples.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from archlux.data.synthetic import TWO_ROOM_OUTLINE, two_room_plan, two_room_vectors
from archlux.geom.polytope import decision_vector
from archlux.light.objective import Daylight
from archlux.light.protocol import Surrogate
from archlux.seeds import derive
from archlux.types import Context, Orientation, Plan, Regime, Regulation, Structure
from archlux.uq.conformal import ConformalCalibrator
from archlux.uq.reliability import measure_coverage

__all__ = ["COVERAGE_HEADER", "coverage_rows", "prediction_columns", "selected_vectors"]

Vectors = tuple[np.ndarray, ...]
Orientations = tuple[Orientation, ...]

COVERAGE_HEADER = ("run", "regime", "n", "coverage", "low", "high", "mean_width", "target_std")
"""Columns of :func:`coverage_rows`."""


def prediction_columns(
    model: Surrogate, oracle: Surrogate, xs: Vectors, orientations: Orientations
) -> list[np.ndarray]:
    """Prediction, reference value and uncertainty of each plan, as three arrays.

    Parameters
    ----------
    model : Surrogate
        The surrogate whose interval is calibrated.
    oracle : Surrogate
        The reference.
    xs : tuple of numpy.ndarray
        Decision vectors.
    orientations : tuple of Orientation
        Their orientations.

    Returns
    -------
    list of numpy.ndarray
        ``[predictions, truths, uncertainties]``, the argument order of
        :meth:`archlux.uq.conformal.ConformalCalibrator.fit`.
    """
    fs = (model.evaluate, oracle.evaluate, model.uncertainty)
    return [np.array([f(x, o) for x, o in zip(xs, orientations, strict=True)]) for f in fs]


def selected_vectors(
    model: Surrogate,
    xs: Vectors,
    orientations: Orientations,
    q: float,
    legalize: Callable[..., Plan],
) -> Vectors:
    """Start from each plan and let Frank-Wolfe choose where it goes.

    Parameters
    ----------
    model : Surrogate
        The surrogate of the daylight objective.
    xs : tuple of numpy.ndarray
        Starting two-room decision vectors.
    orientations : tuple of Orientation
        Their orientations.
    q : float
        Calibrated conformal quantile, the objective's ``q_hat``.
    legalize : callable
        :func:`archlux.legalize`, passed in because ``bench`` may not import ``api``.

    Returns
    -------
    tuple of numpy.ndarray
        Decision vectors of the optimized plans.
    """
    fw, ref = Daylight(model, q_hat=q), Regulation((), 1.0)
    ctx = [
        Context(structure=Structure(()), orientation=o, outline=TWO_ROOM_OUTLINE, regulation=ref)
        for o in orientations
    ]
    plans = (legalize(two_room_plan(x), c, objective=fw) for x, c in zip(xs, ctx, strict=True))
    return tuple(decision_vector(plan) for plan in plans)


def coverage_rows(
    run: int,
    model: Surrogate,
    oracle: Surrogate,
    legalize: Callable[..., Plan],
    *,
    seed: int = 17,
    alpha: float = 0.10,
) -> list[tuple[object, ...]]:
    """Calibrate once and measure coverage under both regimes.

    Parameters
    ----------
    run : int
        Index of the run, used in the sub-seed names.
    model, oracle : Surrogate
        The surrogate and its reference.
    legalize : callable
        :func:`archlux.legalize`.
    seed : int, optional
        Root seed (default 17).
    alpha : float, optional
        Miscoverage level (default 0.10).

    Returns
    -------
    list of tuple
        Two rows keyed by :data:`COVERAGE_HEADER`, ``exchangeable`` then ``selected``;
        the statistics are formatted to four decimals.
    """
    cal = ConformalCalibrator()
    calibration = two_room_vectors(220, seed=derive(seed, f"cal/{run}"))
    cal.fit(*prediction_columns(model, oracle, *calibration), alpha=alpha)
    starts, orientations = two_room_vectors(80, seed=derive(seed, f"starts/{run}"))
    selected = (selected_vectors(model, starts, orientations, cal.q, legalize), orientations)
    exchangeable = two_room_vectors(280, seed=derive(seed, f"test/{run}"))
    regimes: tuple[tuple[Regime, tuple[Vectors, Orientations]], ...] = (
        ("exchangeable", exchangeable),
        ("selected", selected),
    )
    rows: list[tuple[object, ...]] = []
    for regime, sample in regimes:
        r = measure_coverage(cal, *prediction_columns(model, oracle, *sample), regime=regime)
        stats = (r.coverage, r.coverage_low, r.coverage_high, r.mean_width, r.target_std)
        rows.append((run, regime, r.n, *(f"{v:.4f}" for v in stats)))
    return rows
