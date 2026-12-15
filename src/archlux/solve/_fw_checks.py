"""Frank-Wolfe input checks, feasibility audit and stop diagnostics.

Split from :mod:`archlux.solve.frank_wolfe` (tech-debt D1); import from there.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from archlux.arrays import FloatVector
from archlux.errors import InvariantViolation
from archlux.geom.polytope import Polytope
from archlux.solve._fw_steps import _LINE_SEARCH, StepStrategy
from archlux.tolerances import FW_FEASIBILITY_M

if TYPE_CHECKING:
    from archlux.light.protocol import Surrogate


def _check_parameters(
    max_iter: int, tol: float, penalty: float, stall_window: int | None, budget: float | None
) -> None:
    """Refuse settings that cannot describe a run.

    Parameters
    ----------
    max_iter
        Iteration budget, ``>= 0``.
    tol
        Gap tolerance, ``>= 0``.
    penalty
        Displacement penalty, ``>= 0``.
    stall_window
        Stagnation window, ``None`` or ``>= 1``.
    budget
        Displacement budget, ``None`` or ``>= 0``.

    Raises
    ------
    InvariantViolation
        A setting out of its range.
    """
    problems = [
        f"{name} = {value!r} must be >= {low}"
        for name, value, low in (
            ("max_iter", max_iter, 0),
            ("tol", tol, 0),
            ("penalty", penalty, 0),
            ("stall_window", stall_window, 1),
            ("budget", budget, 0),
        )
        if value is not None and not value >= low
    ]
    if problems:
        raise InvariantViolation(tuple(problems))


def _worst_violation(domain: Polytope, x: FloatVector) -> tuple[float, str]:
    """The largest violation of the domain at ``x``, and the constraint that carries it.

    Parameters
    ----------
    domain
        Polytope.
    x
        Point to check.

    Returns
    -------
    tuple of float and str
        The violation in the unit of the row (metres here), and its label.
    """
    names = {column: name for name, column in domain.index.items()}
    worst = (0.0, "")
    if domain.A.shape[0]:
        excess = domain.A @ x - domain.b
        row = int(np.argmax(excess))
        worst = max(worst, (float(excess[row]), domain.origins[row]))
    if domain.A_eq.shape[0]:
        residual = np.abs(domain.A_eq @ x - domain.b_eq)
        row = int(np.argmax(residual))
        worst = max(worst, (float(residual[row]), domain.eq_labels()[row]))
    for column, (low, high) in enumerate(domain.bounds):
        label = names.get(column, f"column {column}")
        worst = max(worst, (low - float(x[column]), f"{label} lower bound"))
        worst = max(worst, (float(x[column]) - high, f"{label} upper bound"))
    return worst


def _check_start(domain: Polytope, x: FloatVector) -> None:
    """Refuse a start outside the domain: every guarantee of the run would be void.

    Parameters
    ----------
    domain
        Polytope of the run.
    x
        Start point.

    Raises
    ------
    InvariantViolation
        ``x`` violates a constraint by more than ``tolerances.FW_FEASIBILITY_M``.
    """
    if domain.contains(x, tol=FW_FEASIBILITY_M):
        return
    excess, label = _worst_violation(domain, x)
    raise InvariantViolation((f"Frank-Wolfe start outside its domain: {label} by {excess:.3g}",))


def _oracle_consistent(
    domain: Polytope, vertex: FloatVector, gradient: FloatVector, x: FloatVector
) -> bool:
    """Whether an "optimal" oracle vertex is in the domain and at least as good as ``x``.

    ``x`` is a point of the domain, so the true minimiser of ``<-gradient, s>`` has a
    gap ``<gradient, s - x> >= 0``. A gap below ``-FW_FEASIBILITY_M * ||gradient||_1``
    cannot come from LP noise: the oracle was not minimised.

    Parameters
    ----------
    domain
        Polytope of the run.
    vertex
        Vertex returned by the oracle.
    gradient
        Gradient the oracle was given (negated).
    x
        Current iterate.

    Returns
    -------
    bool
        ``True`` if the vertex can be used.
    """
    if not domain.contains(vertex, tol=FW_FEASIBILITY_M):
        return False
    slack = FW_FEASIBILITY_M * max(float(np.abs(gradient).sum()), 1.0)
    return float(gradient @ (vertex - x)) >= -slack


def _active_bounds(domain: Polytope, x: FloatVector) -> tuple[str, ...]:
    """Constraints tight at ``x``: bounds as ``<column>:lower|upper``, rows as ``row:``.

    Parameters
    ----------
    domain
        Polytope of the run.
    x
        Returned point.

    Returns
    -------
    tuple of str
        Labels, bounds by column order then rows by row order.
    """
    names = {column: name for name, column in domain.index.items()}
    active: list[str] = []
    for column, (low, high) in enumerate(domain.bounds):
        label = names.get(column, f"column {column}")
        if float(x[column]) <= low + FW_FEASIBILITY_M:
            active.append(f"{label}:lower")
        if float(x[column]) >= high - FW_FEASIBILITY_M:
            active.append(f"{label}:upper")
    if domain.A.shape[0]:
        slack = domain.b - domain.A @ x
        tight = np.flatnonzero(slack <= FW_FEASIBILITY_M)
        active.extend(f"row:{domain.origins[row]}" for row in tight)
    return tuple(active)


def budget_saturation(
    x: FloatVector, center: FloatVector, radius: float, index: dict[str, int]
) -> tuple[str, ...]:
    """Columns of ``x`` that sit on the budget box ``||x - center||_inf <= radius``.

    A column listed here was stopped by the budget, not by the geometry: the surrogate
    would have moved it further. See ``docs/formulas/frank-wolfe.md``, "Why the budget
    saturates".

    Parameters
    ----------
    x
        Point to inspect.
    center
        Centre of the box (the proposed plan).
    radius
        Budget, in metres.
    index
        Column index of the polytope.

    Returns
    -------
    tuple of str
        Column names, in column order.
    """
    names = sorted(index, key=index.__getitem__)
    moved = np.abs(np.asarray(x, dtype=float) - np.asarray(center, dtype=float))
    return tuple(names[i] for i in np.flatnonzero(moved >= radius - FW_FEASIBILITY_M))


def _parameters(
    *,
    max_iter: int,
    tol: float,
    budget: float | None,
    away_steps: bool,
    strategy: StepStrategy,
    penalty: float,
    stall_window: int | None,
    stall_tol: float,
    reference_given: bool,
) -> tuple[tuple[str, str], ...]:
    """Every setting of the run, as sorted ``(name, text)`` pairs.

    Parameters
    ----------
    max_iter, tol, budget, away_steps, strategy, penalty, stall_window, stall_tol
        As :func:`frank_wolfe`.
    reference_given
        Whether a ``reference`` was passed (otherwise the start is the reference).

    Returns
    -------
    tuple of (str, str)
        Sorted by name.
    """
    settings = {
        "max_iter": str(max_iter),
        "tol": f"{tol:g}",
        "budget": "None" if budget is None else f"{budget:g}",
        "away_steps": str(away_steps),
        "strategy": repr(strategy),
        "penalty": f"{penalty:g}",
        "stall_window": str(stall_window),
        "stall_tol": f"{stall_tol:g}",
        "reference": "given" if reference_given else "start",
        "line_search": _LINE_SEARCH,
        "feasibility_tol": f"{FW_FEASIBILITY_M:g}",
    }
    return tuple(sorted(settings.items()))


def _stalled(gains: list[float], window: int | None, stall_tol: float) -> bool:
    """Whether the last ``window`` steps each gained less than ``stall_tol``.

    Parameters
    ----------
    gains
        Objective gain of every step so far.
    window
        Number of steps, or ``None`` (never stalled).
    stall_tol
        Gain under which a step counts as stagnant.

    Returns
    -------
    bool
        ``True`` if the run stagnates.
    """
    if window is None or len(gains) < window:
        return False
    return all(gain < stall_tol for gain in gains[-window:])


def _gradient_refused(surrogate: Surrogate) -> bool:
    """Whether the objective refused its last gradient (optional ``refused`` member).

    ``solve`` may not import :mod:`archlux.light.trust`; a guarded objective says so
    through this attribute instead, which ordinary surrogates do not have.

    Parameters
    ----------
    surrogate
        Objective of the run.

    Returns
    -------
    bool
        ``True`` iff ``surrogate.refused`` exists and is true.
    """
    return bool(getattr(surrogate, "refused", False))
