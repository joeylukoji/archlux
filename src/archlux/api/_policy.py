"""Optimizer policy of ``legalize``: its settings, their checks, the calibration check.

Split from :mod:`archlux.api` (tech-debt D1); import from there.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from archlux._deprecation import renamed_parameters
from archlux.arrays import FloatVector
from archlux.certify.bound import (
    PolicyCalibration,
    SelectionCalibration,
    bound_policy_plan,
    bound_selected_plan,
    bound_selection_adjusted,
    check_calibration,
    policy_settings,
)
from archlux.errors import InvalidInput
from archlux.light.protocol import Surrogate
from archlux.types import PerformanceBound

if TYPE_CHECKING:
    from archlux.certify.bound import Calibration


@renamed_parameters({"x_propose": "x_proposed"})
def gradient_distance(x_proposed: FloatVector) -> FloatVector:
    r"""Cost vector of the L1 epigraph: zeros on :math:`x`, ones on :math:`e`.

    .. math::

        c = (0,\\ldots,0, 1,\\ldots,1) \\in \\mathbb{R}^{2n},
        \\qquad \\min\\, c^\\top (x,e) = \\min \\sum_i e_i.

    ``x_proposed`` only fixes the dimension :math:`n`; the :math:`\\hat{x}_i` enter the
    constraints of :func:`extend_l1_slack`, not ``c``.

    Parameters
    ----------
    x_proposed : numpy.ndarray
        Proposed plan, vectorized, dimension n.

    Returns
    -------
    numpy.ndarray
        Vector ``c`` of dimension ``2n``.

    Notes
    -----
    Epigraph: ``docs/formulas/l1-epigraph.md``.
    """
    n_var = int(x_proposed.shape[0])
    costs = np.zeros(2 * n_var, dtype=float)
    costs[n_var:] = 1.0
    return costs


@dataclass(frozen=True, slots=True)
class _Optimizer:
    """Frank-Wolfe settings exposed by :func:`legalize` (defaults: the 1.x behaviour).

    Attributes
    ----------
    max_iter : int
        Iteration budget.
    penalty : float
        Weight of the proximity penalty ``penalty / 2 * ||x - x_ref||^2``.
    stall_window : int or None
        Stagnation window, or ``None`` for no stagnation stop.
    """

    max_iter: int = 50
    penalty: float = 0.0
    stall_window: int | None = None

    def check(self) -> None:
        """Refuse settings Frank-Wolfe would refuse, before any solving.

        Raises
        ------
        InvalidInput
            ``max_iter < 1``, a negative or non-finite ``penalty``, ``stall_window < 2``.
        """
        _check_count("max_iter", self.max_iter, low=1)
        if not (np.isfinite(self.penalty) and self.penalty >= 0.0):
            raise InvalidInput("penalty", f"must be finite and >= 0, got {self.penalty!r}")
        if self.stall_window is not None:
            _check_count("stall_window", self.stall_window, low=2)


def _check_count(name: str, value: object, *, low: int) -> None:
    """Refuse anything but an ``int`` (``bool`` excluded) of at least ``low``.

    Parameters
    ----------
    name
        Argument name, reported in the error.
    value
        Value passed.
    low
        Smallest allowed value.

    Raises
    ------
    InvalidInput
        ``value`` is not such an int.
    """
    if isinstance(value, bool) or not isinstance(value, int) or value < low:
        raise InvalidInput(name, f"must be an int >= {low}, got {value!r}")


def _check_policy(
    calibration: Calibration | PolicyCalibration | SelectionCalibration | None,
    objective: Surrogate | None,
    *,
    budget: float | None,
    tiling: bool,
    optimizer: _Optimizer,
) -> None:
    """Refuse a policy or selection calibration fitted for another policy than this call's.

    Parameters
    ----------
    calibration
        Calibration passed to :func:`legalize`.
    objective
        Surrogate to maximize.
    budget, tiling, optimizer
        Settings of this call.

    Raises
    ------
    InvalidInput
        The calibration's ``settings`` differ from :func:`policy_settings` of this call.
    """
    if not isinstance(calibration, PolicyCalibration | SelectionCalibration):
        return
    expected = _policy_of(objective, budget=budget, tiling=tiling, optimizer=optimizer)
    if calibration.settings != expected:
        raise InvalidInput(
            "calibration",
            f"fitted for the policy {dict(calibration.settings)}, "
            f"not for this call's {dict(expected)}",
            "legalize with the settings the calibration was fitted for, or recalibrate",
        )


def _bound_returned(
    value: float,
    calibration: Calibration | PolicyCalibration | SelectionCalibration,
    *,
    uncertainty: float,
) -> PerformanceBound | None:
    """Bound the plan Frank-Wolfe returned, in the regime its calibration allows.

    Parameters
    ----------
    value
        Prediction ``mu`` at the returned plan.
    calibration
        Passive (``selected`` regime), policy (``policy_calibrated``) or selection
        (``selection_adjusted``) calibration.
    uncertainty
        ``sigma`` at the returned plan.

    Returns
    -------
    PerformanceBound or None
        The interval, or ``None`` when it cannot be published.
    """
    if isinstance(calibration, SelectionCalibration):
        return bound_selection_adjusted(value, calibration, uncertainty=uncertainty)
    if isinstance(calibration, PolicyCalibration):
        return bound_policy_plan(value, calibration, uncertainty=uncertainty)
    return bound_selected_plan(value, calibration, uncertainty=uncertainty)


def _policy_of(
    objective: object, *, budget: float | None, tiling: bool, optimizer: _Optimizer
) -> tuple[tuple[str, str], ...]:
    """:func:`policy_settings` of one call of :func:`legalize`.

    Parameters
    ----------
    objective
        Surrogate to maximize.
    budget, tiling, optimizer
        Settings of the call.

    Returns
    -------
    tuple of (str, str)
        The name of the policy this call runs.
    """
    return policy_settings(
        objective,
        budget=budget,
        tiling=tiling,
        max_iter=optimizer.max_iter,
        penalty=optimizer.penalty,
        stall_window=optimizer.stall_window,
    )


def legalize_policy_settings(
    objective: Surrogate,
    *,
    budget: float | None = None,
    tiling: bool = False,
    max_iter: int = 50,
    penalty: float = 0.0,
    stall_window: int | None = None,
) -> tuple[tuple[str, str], ...]:
    """The ``settings`` to give :func:`archlux.certify.bound.calibrate_policy`.

    Pass the very arguments the calibration runs of :func:`legalize` used; a
    ``PolicyCalibration`` is then accepted by every later call with the same ones.

    Parameters
    ----------
    objective : Surrogate
        Objective of the frozen policy.
    budget, tiling, max_iter, penalty, stall_window
        As in :func:`legalize`.

    Returns
    -------
    tuple of (str, str)
        The policy's name.
    """
    optimizer = _Optimizer(max_iter=max_iter, penalty=penalty, stall_window=stall_window)
    return _policy_of(objective, budget=budget, tiling=tiling, optimizer=optimizer)


def _check_calibration(
    objective: Surrogate | None,
    calibration: Calibration | PolicyCalibration | SelectionCalibration | None,
) -> None:
    """Refuse a calibration that cannot bound the objective.

    Parameters
    ----------
    objective
        Surrogate to maximize, or ``None``.
    calibration
        Conformal calibration, or ``None``.

    Returns
    -------
    None
        Nothing; raises when the calibration cannot bound the objective.
    """
    if calibration is None:
        return
    if objective is None:
        raise InvalidInput(
            "calibration",
            "requires an objective: classic mode claims no performance",
            "pass objective=<surrogate> or drop calibration",
        )
    check_calibration(calibration)
    if calibration.indicator != objective.indicator:
        raise InvalidInput(
            "calibration",
            f"calibration of {calibration.indicator!r} cannot bound {objective.indicator!r}",
            "calibrate the same indicator as the objective",
        )


_RENAMED_MEMBERS = {
    "evaluer": "evaluate",
    "incertitude": "uncertainty",
    "indicateur": "indicator",
    "evaluer_pieces": "evaluate_rooms",
}
"""Surrogate protocol members renamed in wave 5 without an alias (users implement them)."""


def _not_a_surrogate(objective: object) -> str:
    """Build the TypeError message for ``objective``.

    It names the members to rename when the object has the pre-rename French ones
    (review of the stack, #9).

    Parameters
    ----------
    objective
        Object passed as objective.

    Returns
    -------
    TypeError
        The error naming the members the object lacks.
    """
    message = "objective must implement archlux.light.protocol.Surrogate"
    legacy = [old for old in _RENAMED_MEMBERS if hasattr(objective, old)]
    if not legacy:
        return message
    renames = ", ".join(f"{old} -> {_RENAMED_MEMBERS[old]}" for old in legacy)
    return f"{message}; it has the pre-0.10 French members, rename them: {renames}"
