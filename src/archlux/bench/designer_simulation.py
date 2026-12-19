"""Simulated designer who asks a generator for plans until one is certified (bench B15).

No human behaviour is measured: every outcome is read from measured repair results, and
only the order of the requests is drawn at random. The simulation illustrates the intended
use; it establishes nothing about decision support.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

__all__ = ["Outcome", "ScenarioResult", "simulate_designer"]


@dataclass(frozen=True, slots=True)
class Outcome:
    """Measured result of repairing one generated plan.

    Attributes
    ----------
    certified : bool
        True if the plan was certified valid.
    relative_displacement : float
        Largest wall move divided by the plan side (ignored when not certified).
    time_ms : float
        Repair time in milliseconds.
    """

    certified: bool
    relative_displacement: float
    time_ms: float


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    """Mean over programs of the simulated designer's outcomes.

    Attributes
    ----------
    success : float
        Probability of obtaining an acceptable plan within the request limit.
    requests : float
        Mean number of requests made.
    time_ms : float
        Mean repair time spent, in milliseconds.
    """

    success: float
    requests: float
    time_ms: float


def simulate_designer(
    programs: Mapping[str, Sequence[Outcome]],
    *,
    max_requests: int,
    tolerance: float | None,
    draws: int = 2000,
    seed: int = 17,
) -> ScenarioResult:
    """Simulate a designer over every program and average (each program weighs the same).

    The designer asks for plans of one program one at a time, in random order, keeps the
    first that is certified and, if ``tolerance`` is given, moves walls by at most that
    relative displacement, and gives up after ``max_requests`` requests.

    Parameters
    ----------
    programs : Mapping[str, Sequence[Outcome]]
        Measured outcomes of the plans generated for each program.
    max_requests : int
        Number of requests after which the designer gives up.
    tolerance : float or None
        Largest accepted relative displacement; ``None`` accepts any certified plan.
    draws : int
        Random orders drawn per program.
    seed : int
        Random seed.

    Returns
    -------
    ScenarioResult
        Success probability, mean requests and mean time, averaged over programs.
    """
    rng = np.random.default_rng(seed)
    stats = []
    for outcomes in programs.values():
        n = len(outcomes)
        ok = np.array(
            [
                o.certified and (tolerance is None or o.relative_displacement <= tolerance)
                for o in outcomes
            ]
        )
        ms = np.array([o.time_ms for o in outcomes])
        order = np.argsort(rng.random((draws, n)), axis=1)[:, : min(max_requests, n)]
        hit = ok[order]
        first = np.where(hit.any(axis=1), hit.argmax(axis=1), order.shape[1] - 1)
        used = first + 1
        spent = np.take_along_axis(np.cumsum(ms[order], axis=1), first[:, None], axis=1)[:, 0]
        stats.append((hit.any(axis=1).mean(), used.mean(), spent.mean()))
    mean = np.mean(stats, axis=0)
    return ScenarioResult(float(mean[0]), float(mean[1]), float(mean[2]))
