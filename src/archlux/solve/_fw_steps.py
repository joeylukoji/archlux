"""Frank-Wolfe step rules: vertex weights, away steps, line search.

Split from :mod:`archlux.solve.frank_wolfe` (tech-debt D1); import from there.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

import numpy as np

from archlux.arrays import FloatVector

if TYPE_CHECKING:
    from archlux.light.protocol import Glazing, Surrogate
    from archlux.types import Orientation


_MIN_WEIGHT = 1e-12


def _vertex_index(vertices: list[FloatVector], candidate: FloatVector) -> int | None:
    """Index of an already stored vertex, up to tolerance.

    Parameters
    ----------
    vertices
        Stored vertices.
    candidate
        Vertex to look up.

    Returns
    -------
    int or None
        Index of the matching vertex, or ``None``.
    """
    for rank, vertex in enumerate(vertices):
        if np.allclose(vertex, candidate, atol=1e-9, rtol=0.0):
            return rank
    return None


def _normalize(weights: list[float]) -> None:
    """Scale the weights so that they sum to 1, in place.

    Numerically null masses are filtered **before** the call, by the caller, which alone
    can drop the matching vertex at the same time: pruning weights here would
    desynchronize the two lists.

    Parameters
    ----------
    weights
        Weights, rescaled in place.
    """
    total = sum(weights)
    if total <= 0.0:
        return
    for rank, mass in enumerate(weights):
        weights[rank] = mass / total


class StepStrategy(Protocol):
    """The direction and its maximum step, computed once per iteration.

    Injectable so a new step rule (e.g. pairwise Frank-Wolfe) does not require editing
    :func:`frank_wolfe` itself, only a new class satisfying this protocol.
    """

    def propose(
        self,
        gradient: FloatVector,
        x: FloatVector,
        fw_vertex: FloatVector,
        vertices: list[FloatVector],
        weights: list[float],
    ) -> tuple[FloatVector, float, bool, int | None]:
        """Direction, its ``gamma_max``, whether it is an away step, and the away index.

        Parameters
        ----------
        gradient
            Gradient of the surrogate at ``x``.
        x
            Current iterate.
        fw_vertex
            Vertex returned by the linear oracle.
        vertices
            Active vertices.
        weights
            Weight of each active vertex.
        """
        ...


def _step_away(
    gradient: FloatVector,
    x: FloatVector,
    fw_direction: FloatVector,
    vertices: list[FloatVector],
    weights: list[float],
) -> tuple[FloatVector, float, bool, int | None]:
    """Away-step direction (Lacoste-Julien & Jaggi 2015), or the plain one.

    Away is taken when it improves on the plain Frank-Wolfe direction and the worst
    active vertex still has mass to give up.

    Parameters
    ----------
    gradient
        Gradient of the surrogate at ``x``.
    x
        Current iterate.
    fw_direction
        Plain Frank-Wolfe direction.
    vertices
        Active vertices.
    weights
        Weight of each active vertex.

    Returns
    -------
    tuple
        ``(direction, gamma_max, away, away_index)``.
    """
    if len(vertices) <= 1:
        return fw_direction, 1.0, False, None
    scores = [float(gradient @ vertex) for vertex in vertices]
    away_index = int(np.argmin(scores))
    away_direction = x - vertices[away_index]
    if (
        float(gradient @ away_direction) > float(gradient @ fw_direction)
        and weights[away_index] < 1.0 - _MIN_WEIGHT
    ):
        gamma_max = weights[away_index] / (1.0 - weights[away_index])
        return away_direction, gamma_max, True, away_index
    return fw_direction, 1.0, False, None


@dataclass(frozen=True, slots=True)
class AwayStepStrategy:
    """The built-in strategy: away steps when ``enabled``, plain Frank-Wolfe otherwise."""

    enabled: bool = True

    def propose(
        self,
        gradient: FloatVector,
        x: FloatVector,
        fw_vertex: FloatVector,
        vertices: list[FloatVector],
        weights: list[float],
    ) -> tuple[FloatVector, float, bool, int | None]:
        """See :class:`StepStrategy`.

        Parameters
        ----------
        gradient
            Gradient of the surrogate at ``x``.
        x
            Current iterate.
        fw_vertex
            Vertex returned by the linear oracle.
        vertices
            Active vertices.
        weights
            Weight of each active vertex.

        Returns
        -------
        tuple
            ``(direction, gamma_max, away, away_index)``.
        """
        fw_direction = fw_vertex - x
        if not self.enabled:
            return fw_direction, 1.0, False, None
        return _step_away(gradient, x, fw_direction, vertices, weights)


def _resolve_strategy(strategy: StepStrategy | None, *, away_steps: bool) -> StepStrategy:
    """The injected strategy, or the built-in one; warns if ``away_steps=False`` is lost.

    Parameters
    ----------
    strategy
        Injected strategy, or ``None``.
    away_steps
        Whether the built-in strategy takes away steps.

    Returns
    -------
    StepStrategy
        The strategy to use.
    """
    if strategy is None:
        return AwayStepStrategy(enabled=away_steps)
    if not away_steps:
        warnings.warn(
            "frank_wolfe: away_steps=False is ignored because strategy= is given; "
            "pass AwayStepStrategy(enabled=False) instead",
            UserWarning,
            stacklevel=3,
        )
    return strategy


def _line_search(
    surrogate: Surrogate,
    orientation: Orientation,
    x: FloatVector,
    value: float,
    direction: FloatVector,
    gamma_max: float,
    k: int,
    *,
    glazing: Glazing | None,
) -> tuple[FloatVector, float, float] | None:
    """Backtrack from ``2/(k+2)`` (halved while the surrogate would decrease).

    Returns ``(candidate, new_value, gamma)``, or ``None`` if no step in 12 tries
    improved the surrogate (``status = "line_search_failed"`` for the caller).

    Parameters
    ----------
    surrogate
        Objective.
    orientation
        Azimuth of the plan.
    x
        Current iterate.
    value
        Objective at ``x``.
    direction
        Step direction.
    gamma_max
        Largest admissible step.
    k
        Iteration number.
    glazing
        Glazing, or ``None``.

    Returns
    -------
    tuple or None
        ``(candidate, new_value, gamma)``, or ``None`` if no step improved.
    """
    gamma = min(2.0 / (k + 2), gamma_max)
    for _ in range(12):
        candidate = x + gamma * direction
        new_value = float(surrogate.evaluate(candidate, orientation, glazing=glazing))
        if new_value >= value - 1e-12:
            return candidate, new_value, gamma
        gamma *= 0.5
    return None


def _update_weights(
    vertices: list[FloatVector],
    weights: list[float],
    fw_vertex: FloatVector,
    gamma: float,
    *,
    away: bool,
    away_index: int | None,
) -> tuple[list[FloatVector], list[float]]:
    """Move ``gamma`` of mass onto ``fw_vertex`` (or off ``away_index``).

    Also drops the vertices left with near-zero weight, and renormalizes.

    Parameters
    ----------
    vertices
        Active vertices.
    weights
        Weight of each active vertex.
    fw_vertex
        Vertex returned by the linear oracle.
    gamma
        Step taken.
    away
        Whether the step was an away step.
    away_index
        Index of the away vertex, or ``None``.

    Returns
    -------
    tuple of list
        The kept vertices and their renormalized weights.
    """
    if away and away_index is not None:
        for rank in range(len(weights)):
            weights[rank] *= 1.0 + gamma
        weights[away_index] -= gamma
    else:
        for rank in range(len(weights)):
            weights[rank] *= 1.0 - gamma
        existing = _vertex_index(vertices, fw_vertex)
        if existing is None:
            vertices.append(fw_vertex.copy())
            weights.append(gamma)
        else:
            weights[existing] += gamma

    kept_vertices: list[FloatVector] = []
    kept_weights: list[float] = []
    for vertex, mass in zip(vertices, weights, strict=True):
        if mass > _MIN_WEIGHT:
            kept_vertices.append(vertex)
            kept_weights.append(mass)
    _normalize(kept_weights)
    return kept_vertices, kept_weights


_LINE_SEARCH = "2/(k+2), halved at most 12 times"
"""The step rule of :func:`_line_search`, recorded verbatim in ``Trace.parameters``."""
