"""Daylight oracle — BRE split-flux on the **actual glazing**, facade-aware.

:class:`~archlux.light.split_flux.SplitFluxOracle` ignores the fenestration: it puts a
window band on the "south facade" ``w cos²φ + h sin²φ`` of every room and modulates the
sky angle by the plan azimuth alone. Two rooms of the same shape then score the same,
whatever their windows, and a room without any window still receives light.

This oracle reads the windows instead. Each opening is attached to its room by
:func:`~archlux.light.room_features.assign_openings`; its glazed area ``width × (head −
sill)`` enters the split-flux numerator, weighted by the direction its glass faces once
the plan is rotated:

``DF_i = T Σ_k A_k θ g(α_k) / (S_i (1 − R²))``, in percent,

with ``S_i = 2 w h + 2 (w + h) H`` the inner surface of the room, ``θ = 65°`` the visible
sky angle and ``g`` a smooth exposure weight of the absolute facing ``α_k`` (two
harmonics of the angle to south). The orientation term is therefore carried by the
glazed facade, not by the rectangle. ``g`` has three coefficients, to be calibrated per
climate against annual simulations; the default reproduces the range of the eight
sector factors of the analytic surrogate (south 1.00, north 0.45).

A room with no window receives no daylight here (no borrowed light). The assignment of
openings is piecewise constant in ``x``, so the gradient only carries the inner surface
and floor-area terms: windows are on exterior walls, which legalization does not move.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from archlux.errors import InvariantViolation
from archlux.light.protocol import Glazing, separable_room_jacobian
from archlux.light.room_features import assign_openings
from archlux.types import Indicator, Orientation

__all__ = ["DEFAULT_FACING_WEIGHTS", "FacadeFluxOracle", "facing_weight"]

_FIELDS = 4
_EPS = 1e-12
_TRANSMITTANCE = 0.70
_REFLECTANCE = 0.50
_SKY_THETA_DEG = 65.0
_CEILING_HEIGHT = 2.70
_REFLECTION_DENOM = 1.0 - _REFLECTANCE * _REFLECTANCE
_SOUTH = -math.pi / 2.0

DEFAULT_FACING_WEIGHTS = (0.725, 0.275, 0.0)
"""``(a0, a1, a2)`` of ``g(δ) = a0 + a1 cos δ + a2 cos 2δ``, ``δ`` the angle to south."""


def facing_weight(
    facing: float,
    orientation: Orientation,
    weights: tuple[float, float, float] = DEFAULT_FACING_WEIGHTS,
) -> float:
    """Exposure weight of a window, from the direction its glass faces.

    Parameters
    ----------
    facing : float
        Outward normal of the window in the plan frame, radians (``+y`` is north at
        azimuth 0).
    orientation : Orientation
        Azimuth of the plan; the plan is turned counterclockwise by it.
    weights : tuple of float, optional
        ``(a0, a1, a2)`` of ``a0 + a1 cos δ + a2 cos 2δ``.

    Returns
    -------
    float
        The weight; ``a0 + a1 + a2`` for a window facing due south.
    """
    delta = facing + math.radians(orientation.deg) - _SOUTH
    a0, a1, a2 = weights
    return a0 + a1 * math.cos(delta) + a2 * math.cos(2.0 * delta)


def _room_rows(x: np.ndarray) -> np.ndarray:
    """``(x, y, w, h)`` rows of the decision vector.

    Parameters
    ----------
    x
        Decision vector.

    Returns
    -------
    numpy.ndarray
        Shape ``(n_rooms, 4)``.
    """
    flat = np.asarray(x, dtype=float).ravel()
    if flat.size == 0 or flat.size % _FIELDS:
        raise InvariantViolation((f"decision vector of length {flat.size}: not 4 per room",))
    return flat.reshape(-1, _FIELDS)


@dataclass(frozen=True, slots=True)
class FacadeFluxOracle:
    """Split-flux daylight of every room, from its own windows and their facing.

    Same scale as :class:`~archlux.light.split_flux.SplitFluxOracle`: the value of a
    room is ``DF[%] × floor area`` (m²·%), the plan value is their sum. A closed form,
    neither a simulation nor ground truth; its facing weights are meant to be fitted
    to annual simulations of the target climate.

    Attributes
    ----------
    target_indicator : Indicator
        Label of the target. Daylight is maximized, whatever the label.
    sigma_nominal : float
        Constant standard deviation returned by :meth:`uncertainty`.
    facing_weights : tuple of float
        ``(a0, a1, a2)`` of :func:`facing_weight`; ``a0 > |a1| + |a2|`` keeps every
        weight positive.
    """

    target_indicator: Indicator = "sDA"
    sigma_nominal: float = 0.04
    facing_weights: tuple[float, float, float] = DEFAULT_FACING_WEIGHTS

    def __post_init__(self) -> None:
        """Reject weights that could make a window count negatively.

        Raises
        ------
        InvariantViolation
            If ``a0 <= |a1| + |a2|``.
        """
        a0, a1, a2 = self.facing_weights
        if a0 <= abs(a1) + abs(a2):
            raise InvariantViolation((f"facing weights not positive: {self.facing_weights}",))

    @property
    def indicator(self) -> Indicator:
        """Name of the target label (the value is not an LM-83 sDA).

        Returns
        -------
        Indicator
            The target label.
        """
        return self.target_indicator

    def glazing_terms(
        self, x: np.ndarray, orientation: Orientation, glazing: Glazing | None
    ) -> np.ndarray:
        """``Σ_k A_k g(α_k)`` per room, in m²: the facing-weighted glazed area.

        Parameters
        ----------
        x : numpy.ndarray
            Decision vector.
        orientation : Orientation
            Azimuth of the plan.
        glazing : Glazing or None
            Windows of the plan.

        Returns
        -------
        numpy.ndarray
            One value per room, zero for a room without window.
        """
        rows = _room_rows(x)
        terms = np.zeros(rows.shape[0], dtype=float)
        for a in assign_openings(rows.ravel(), glazing):
            weight = facing_weight(a.facing, orientation, self.facing_weights)
            terms[a.room] += a.width * a.height * weight
        return terms

    def daylight_factors(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> np.ndarray:
        """Mean daylight factor of every room, in percent.

        Parameters
        ----------
        x : numpy.ndarray
            Decision vector.
        orientation : Orientation
            Azimuth of the plan.
        glazing : Glazing or None, optional
            Windows of the plan.

        Returns
        -------
        numpy.ndarray
            One DF per room, in percent.
        """
        rows = _room_rows(x)
        w, h = np.maximum(rows[:, 2], _EPS), np.maximum(rows[:, 3], _EPS)
        surface = 2.0 * w * h + 2.0 * (w + h) * _CEILING_HEIGHT
        gain = _TRANSMITTANCE * _SKY_THETA_DEG / _REFLECTION_DENOM
        factors: np.ndarray = gain * self.glazing_terms(x, orientation, glazing) / surface
        return factors

    def evaluate_rooms(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> np.ndarray:
        """``DF[%] × floor area`` of every room; :meth:`evaluate` is their sum.

        Parameters
        ----------
        x : numpy.ndarray
            Decision vector.
        orientation : Orientation
            Azimuth of the plan.
        glazing : Glazing or None, optional
            Windows of the plan.

        Returns
        -------
        numpy.ndarray
            One value per room, m²·%.
        """
        rows = _room_rows(x)
        area = np.maximum(rows[:, 2], _EPS) * np.maximum(rows[:, 3], _EPS)
        values: np.ndarray = self.daylight_factors(x, orientation, glazing=glazing) * area
        return values

    def evaluate(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> float:
        """Plan value: the sum of the room values.

        Parameters
        ----------
        x : numpy.ndarray
            Decision vector.
        orientation : Orientation
            Azimuth of the plan.
        glazing : Glazing or None, optional
            Windows of the plan; ``None`` gives zero.

        Returns
        -------
        float
            The deterministic score, m²·%.
        """
        return float(self.evaluate_rooms(x, orientation, glazing=glazing).sum())

    def gradient(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> np.ndarray:
        """Analytic gradient of :meth:`evaluate`, windows held on their rooms.

        Parameters
        ----------
        x : numpy.ndarray
            Decision vector.
        orientation : Orientation
            Azimuth of the plan.
        glazing : Glazing or None, optional
            Windows of the plan.

        Returns
        -------
        numpy.ndarray
            Same dimension as ``x``; zero on the positions ``(x, y)``.
        """
        rows = _room_rows(x)
        w, h = np.maximum(rows[:, 2], _EPS), np.maximum(rows[:, 3], _EPS)
        surface = 2.0 * w * h + 2.0 * (w + h) * _CEILING_HEIGHT
        gain = _TRANSMITTANCE * _SKY_THETA_DEG / _REFLECTION_DENOM
        c = gain * self.glazing_terms(x, orientation, glazing)
        # value = c * w h / S ;  dS/dw = 2 h + 2 H
        grad = np.zeros_like(rows)
        grad[:, 2] = c * (h * surface - w * h * (2.0 * h + 2.0 * _CEILING_HEIGHT)) / surface**2
        grad[:, 3] = c * (w * surface - w * h * (2.0 * w + 2.0 * _CEILING_HEIGHT)) / surface**2
        return grad.ravel()

    def gradient_rooms(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> np.ndarray:
        """Exact Jacobian of :meth:`evaluate_rooms` (each room depends on its own fields).

        Parameters
        ----------
        x : numpy.ndarray
            Decision vector.
        orientation : Orientation
            Azimuth of the plan.
        glazing : Glazing or None, optional
            Windows of the plan.

        Returns
        -------
        numpy.ndarray
            Shape ``(n_rooms, len(x))``.
        """
        return separable_room_jacobian(self.gradient(x, orientation, glazing=glazing))

    def uncertainty(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> float:
        """Constant nominal standard deviation: no learned error.

        Parameters
        ----------
        x : numpy.ndarray
            Decision vector (unused).
        orientation : Orientation
            Azimuth (unused).
        glazing : Glazing or None, optional
            Unused.

        Returns
        -------
        float
            ``sigma_nominal``.
        """
        del x, orientation, glazing
        return float(self.sigma_nominal)
