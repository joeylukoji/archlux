"""Daylight objective: the conformal bound, not the point prediction.

``J = μ̂ − q̂ · σ̂`` (sDA). Where the surrogate does not know, ``σ̂`` is large, the margin
widens, the objective drops, and the optimizer is discouraged from going there. The
safeguard is not bolted on: it follows from the uncertainty.

``q_hat`` is an already calibrated **float**. This module does not import ``uq``
(`ARCHITECTURE.md` §5: ``light`` ← ``types``, ``errors``, ``orient``).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from archlux._deprecation import renamed_attributes
from archlux.errors import InvariantViolation
from archlux.light.protocol import Glazing, PerRoomSurrogate, Surrogate
from archlux.light.scalarisation import Scalarisation, scalarise
from archlux.types import Indicator, Orientation, ScalarisationKind

__all__ = ["Daylight"]

_EPS_SIGMA = 1e-5


@renamed_attributes({"q_chapeau": "q_hat", "pessimiste": "pessimistic"})
@dataclass(frozen=True, slots=True)
class Daylight:
    """Surrogate whose :meth:`evaluate` returns the pessimistic bound ``μ − q σ``.

    Implements :class:`~archlux.light.protocol.Surrogate`: Frank-Wolfe need not know that
    the objective is a bound rather than a prediction.

    With ``scalarisation`` (PLAN.md 6.1), ``μ̂`` is no longer the plan value of the
    surrogate but an explicit scalarisation of its **per-room** values
    (:mod:`archlux.light.scalarisation`): area-weighted mean, smooth minimum over the
    rooms, or smoothed share of rooms above a threshold. The surrogate must then be a
    :class:`~archlux.light.protocol.PerRoomSurrogate`, and no conformal margin applies
    (``pessimistic=False`` or ``q_hat=0``): ``σ̂`` is calibrated on the plan value, not on
    the scalarisation. ``legalize`` checks both at the door. The certificate's
    performance bound stays centred on the plan prediction
    (:func:`~archlux.light.protocol.point_prediction`).

    Attributes
    ----------
    surrogate : Surrogate
        Wrapped surrogate.
    q_hat : float
        Calibrated conformal quantile, ``>= 0``.
    pessimistic : bool
        Return ``μ̂ − q̂ σ̂`` when ``True``, ``μ̂`` otherwise.
    scalarisation : Scalarisation, str or None
        Per-room scalarisation, by name (default settings) or in full; ``None`` keeps the
        plan value of the surrogate.
    """

    surrogate: Surrogate
    q_hat: float
    pessimistic: bool = True
    scalarisation: Scalarisation | ScalarisationKind | None = None

    def __post_init__(self) -> None:
        """Refuse a negative quantile: the conformal margin does not reverse the sense."""
        if self.q_hat < 0.0:
            raise InvariantViolation(("q_hat must be ≥ 0",))

    @property
    def indicator(self) -> Indicator:
        """Name of the modelled indicator, delegated to the wrapped surrogate.

        Returns
        -------
        Indicator
            The indicator of the wrapped surrogate.
        """
        return self.surrogate.indicator

    def evaluate(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> float:
        """Return ``μ̂ − q̂ σ̂`` if ``pessimistic``, otherwise ``μ̂`` alone.

        Parameters
        ----------
        x : numpy.ndarray
            Decision vector.
        orientation : Orientation
            Azimuth.
        glazing : Glazing or None, optional
            Glazing, forwarded unchanged to the wrapped surrogate.

        Returns
        -------
        float
            Objective to maximize. **Probabilistic**: a bound, not a proof.

        Notes
        -----
        For ASE, the surrogate must already return a **negative** value (contract of
        ``AnalyticSurrogate`` / ``SplitFluxOracle``). Then ``μ − qσ`` keeps the right
        sense under maximization: uncertainty worsens the objective. Do not wrap a raw
        positive ASE.
        """
        mu = (
            float(self.surrogate.evaluate(x, orientation, glazing=glazing))
            if self.scalarisation is None
            else self._scalarised(x, orientation, glazing, with_gradient=False)[0]
        )
        if not self.pessimistic:
            return mu
        sigma = float(self.surrogate.uncertainty(x, orientation, glazing=glazing))
        return mu - self.q_hat * sigma

    def gradient(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> np.ndarray:
        """``∇μ − q̂ ∇σ``. ``∇σ`` by centred finite differences (Nocedal §8.1).

        Parameters
        ----------
        x
            Decision vector of the plan.
        orientation
            Azimuth of the plan.
        glazing
            Glazing of the plan, or ``None``.

        Returns
        -------
        numpy.ndarray
            Gradient of ``mu - q_hat * sigma``.
        """
        grad_mu = (
            np.asarray(self.surrogate.gradient(x, orientation, glazing=glazing), dtype=float)
            if self.scalarisation is None
            else self._scalarised(x, orientation, glazing)[1]
        )
        if not self.pessimistic:
            return grad_mu
        return grad_mu - self.q_hat * self._uncertainty_gradient(x, orientation, glazing)

    def uncertainty(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> float:
        """Standard deviation of the wrapped surrogate, unchanged.

        Parameters
        ----------
        x
            Decision vector of the plan.
        orientation
            Azimuth of the plan.
        glazing
            Glazing of the plan, or ``None``.

        Returns
        -------
        float
            The wrapped surrogate's standard deviation.
        """
        return float(self.surrogate.uncertainty(x, orientation, glazing=glazing))

    def __call__(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> tuple[float, np.ndarray]:
        """Return ``(J, ∇J)`` at once, same convention as :meth:`evaluate`.

        Parameters
        ----------
        x
            Decision vector of the plan.
        orientation
            Azimuth of the plan.
        glazing
            Glazing of the plan, or ``None``.

        Returns
        -------
        tuple of float and numpy.ndarray
            ``(J, grad J)``.
        """
        return self.evaluate(x, orientation, glazing=glazing), self.gradient(
            x, orientation, glazing=glazing
        )

    def _scalarised(
        self,
        x: np.ndarray,
        orientation: Orientation,
        glazing: Glazing | None,
        *,
        with_gradient: bool = True,
    ) -> tuple[float, np.ndarray]:
        """Scalarised per-room value and gradient; the door has checked the surrogate.

        Parameters
        ----------
        x
            Decision vector of the plan.
        orientation
            Azimuth of the plan.
        glazing
            Glazing of the plan, or ``None``.
        with_gradient
            ``False`` computes the value alone.

        Returns
        -------
        tuple of float and numpy.ndarray
            The scalarisation and its gradient.
        """
        if self.scalarisation is None or not isinstance(self.surrogate, PerRoomSurrogate):
            raise InvariantViolation(("scalarisation needs a PerRoomSurrogate",))
        return scalarise(
            self.scalarisation,
            self.surrogate,
            x,
            orientation,
            glazing=glazing,
            with_gradient=with_gradient,
        )

    def _uncertainty_gradient(
        self, x: np.ndarray, orientation: Orientation, glazing: Glazing | None
    ) -> np.ndarray:
        x0 = np.asarray(x, dtype=float).ravel()
        grad = np.empty_like(x0)
        for i in range(x0.size):
            plus = x0.copy()
            minus = x0.copy()
            plus[i] += _EPS_SIGMA
            minus[i] -= _EPS_SIGMA
            high = float(self.surrogate.uncertainty(plus, orientation, glazing=glazing))
            low = float(self.surrogate.uncertainty(minus, orientation, glazing=glazing))
            grad[i] = (high - low) / (2.0 * _EPS_SIGMA)
        return grad
