"""Randomized selection of the plans the optimizer returned (PLAN.md 6.4).

Keeping "the plans that predict best" with a hard rule (a threshold, the best of a
batch) leaves no likelihood ratio between kept and unselected plans: no conformal
procedure can then correct the winner's curse without a model of the shift. Keeping each
plan with a **known** probability ``p > 0`` of its prediction does leave one, ``p``
itself, which :mod:`archlux.uq.weighted` turns into a valid interval. This module draws
the coins; it reads the surrogate through the :class:`~archlux.light.protocol.Surrogate`
protocol only, and the probability function is injected (``solve`` never imports
``uq``).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from archlux.errors import InvariantViolation
from archlux.light.protocol import Surrogate
from archlux.types import Orientation

__all__ = ["RandomizedSelection", "select_randomized"]

KeepProbability = Callable[[np.ndarray], np.ndarray]
"""Predictions -> keep probabilities in ``]0, 1]``, e.g. ``SoftSelection.probability``."""


@dataclass(frozen=True, slots=True)
class RandomizedSelection:
    """Outcome of one randomized selection.

    Attributes
    ----------
    kept : numpy.ndarray
        Boolean mask: whether each candidate was kept.
    probabilities : numpy.ndarray
        Keep probability of each candidate (the weights of the conformal step).
    predictions : numpy.ndarray
        Surrogate prediction at each candidate.
    """

    kept: np.ndarray
    probabilities: np.ndarray
    predictions: np.ndarray

    @property
    def indices(self) -> np.ndarray:
        """Positions of the kept candidates.

        Returns
        -------
        numpy.ndarray
            Increasing integer indices.
        """
        return np.flatnonzero(self.kept)


def select_randomized(
    objective: Surrogate,
    candidates: Sequence[tuple[np.ndarray, Orientation]],
    probability: KeepProbability,
    *,
    seed: int,
) -> RandomizedSelection:
    """Keep each candidate plan with probability ``probability(prediction)``.

    Parameters
    ----------
    objective : Surrogate
        Surrogate whose prediction drives the choice (protocol only).
    candidates : Sequence[tuple[numpy.ndarray, Orientation]]
        ``(decision vector, azimuth)`` of the plans the frozen policy returned.
    probability : KeepProbability
        Keep probability of each prediction; every value must lie in ``]0, 1]``.
    seed : int
        Seed of the coins (record it: the guarantee is over this draw).

    Returns
    -------
    RandomizedSelection
        Mask, probabilities and predictions.

    Raises
    ------
    InvariantViolation
        A probability outside ``]0, 1]`` or of the wrong length.
    """
    predictions = np.array([objective.evaluate(x, o) for x, o in candidates], dtype=float)
    p = np.asarray(probability(predictions), dtype=float).ravel()
    if p.size != predictions.size or not bool(np.all((p > 0.0) & (p <= 1.0))):
        raise InvariantViolation(("keep probabilities must be in ]0, 1], one per candidate",))
    coins = np.random.default_rng(seed).uniform(size=p.size)
    return RandomizedSelection(kept=coins < p, probabilities=p, predictions=predictions)
