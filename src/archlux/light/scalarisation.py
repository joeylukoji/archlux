"""Explicit scalarisations of per-room daylight values (PLAN.md 6.1).

A per-room surrogate (:class:`~archlux.light.protocol.PerRoomSurrogate`) returns one
contribution ``c_i`` per room; Frank-Wolfe maximises **one** scalar. Which scalar is a
modelling choice, so it is a documented parameter, never an implicit mean. Each choice
works on the room **intensity** ``v_i = c_i / a_i``, the contribution per square metre
(``a_i = w_i h_i``), the per-room analogue of an sDA, a quantity defined per room:

- ``"area_mean"``: ``Σ a_i v_i / Σ a_i = Σ c_i / Σ a_i``, the area-weighted mean;
- ``"soft_min"``: ``-τ log Σ exp(-v_i / τ)``, a smooth minimum over the rooms;
- ``"share_above"``: ``(1/n) Σ σ((v_i - t) / τ)``, the smoothed share of rooms whose
  intensity exceeds the threshold ``t``.

Formulas, bounds and their gradients: ``docs/formulas/scalarisation.md``.

This module checks nothing: the door checks are in :mod:`archlux.validation`, run by
``legalize`` (``ARCHITECTURE.md`` §5 keeps ``light`` free of ``validation``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from archlux.light.protocol import PerRoomSurrogate, room_jacobian

if TYPE_CHECKING:
    from archlux.light.protocol import Glazing
    from archlux.types import Orientation, ScalarisationKind

__all__ = ["DEFAULT_TEMPERATURE", "Scalarisation", "room_intensities", "scalarise"]

_FIELDS = 4
_EPS = 1e-12

DEFAULT_TEMPERATURE = 0.05
"""Default smoothing ``τ``, in the unit of the intensity (indicator per square metre).

At ``τ = 0.05`` the smooth minimum is within ``0.05 log n`` of the true minimum (0.12 for
eleven rooms); set it to the scale of the surrogate's intensities when they differ."""


@dataclass(frozen=True, slots=True)
class Scalarisation:
    """How per-room daylight becomes the scalar Frank-Wolfe maximises.

    Attributes
    ----------
    kind : {"area_mean", "soft_min", "share_above"}
        The scalarisation, see the module docstring.
    temperature : float
        Smoothing ``τ > 0`` of ``"soft_min"`` and ``"share_above"``, in the unit of the
        intensity. Ignored by ``"area_mean"``.
    threshold : float or None
        Intensity threshold ``t`` of ``"share_above"``, required there, ignored elsewhere.
    """

    kind: ScalarisationKind
    temperature: float = DEFAULT_TEMPERATURE
    threshold: float | None = None

    @classmethod
    def of(cls, spec: Scalarisation | ScalarisationKind) -> Scalarisation:
        """Accept a name for the default settings, or a full specification.

        Parameters
        ----------
        spec
            A :class:`Scalarisation`, or one of its kinds.

        Returns
        -------
        Scalarisation
            ``spec`` itself, or the default specification of that kind.
        """
        return spec if isinstance(spec, Scalarisation) else cls(spec)

    def value_and_gradient(
        self, contributions: np.ndarray, jacobian: np.ndarray, x: np.ndarray
    ) -> tuple[float, np.ndarray]:
        """Scalar and its gradient with respect to ``x``, by the chain rule.

        Parameters
        ----------
        contributions
            Per-room contributions ``c_i``, shape ``(n,)``.
        jacobian
            ∂c/∂x, shape ``(n, len(x))``.
        x
            Decision vector, ``(x, y, w, h)`` per room.

        Returns
        -------
        tuple of float and numpy.ndarray
            The scalar and its gradient, same dimension as ``x``.
        """
        areas, area_jacobian = _areas(x)
        if self.kind == "area_mean":
            total = float(areas.sum())
            value = float(contributions.sum()) / total
            return value, (jacobian.sum(axis=0) - value * area_jacobian.sum(axis=0)) / total
        intensities = contributions / areas
        d_intensities = (jacobian - intensities[:, None] * area_jacobian) / areas[:, None]
        weights, value = self._weights(intensities)
        return value, weights @ d_intensities

    def _weights(self, intensities: np.ndarray) -> tuple[np.ndarray, float]:
        """∂scalar/∂v and the scalar, for the two smoothed kinds.

        Parameters
        ----------
        intensities
            Room intensities ``v``.

        Returns
        -------
        tuple of numpy.ndarray and float
            The weights ∂scalar/∂v and the scalar.
        """
        tau = float(self.temperature)
        if self.kind == "soft_min":
            lowest = float(intensities.min())
            shifted = np.exp(-(intensities - lowest) / tau)
            total = float(shifted.sum())
            return shifted / total, lowest - tau * float(np.log(total))
        threshold = float(self.threshold if self.threshold is not None else np.nan)
        z = np.clip((intensities - threshold) / tau, -500.0, 500.0)
        sigmoid = 1.0 / (1.0 + np.exp(-z))
        n = intensities.size
        return sigmoid * (1.0 - sigmoid) / (tau * n), float(sigmoid.mean())


def _areas(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Room areas ``w h`` and their Jacobian.

    Parameters
    ----------
    x
        Decision vector, ``(x, y, w, h)`` per room.

    Returns
    -------
    tuple of numpy.ndarray
        Areas, shape ``(n,)``, and their Jacobian, shape ``(n, len(x))``.
    """
    vector = np.asarray(x, dtype=float).ravel()
    n = vector.size // _FIELDS
    widths = np.maximum(vector[2::_FIELDS], _EPS)
    heights = np.maximum(vector[3::_FIELDS], _EPS)
    jacobian = np.zeros((n, vector.size), dtype=float)
    rows = np.arange(n)
    jacobian[rows, rows * _FIELDS + 2] = heights
    jacobian[rows, rows * _FIELDS + 3] = widths
    return widths * heights, jacobian


def room_intensities(
    surrogate: PerRoomSurrogate,
    x: np.ndarray,
    orientation: Orientation,
    *,
    glazing: Glazing | None = None,
) -> np.ndarray:
    """Per-room intensity ``v_i = c_i / a_i``, the quantity the scalarisations read.

    Parameters
    ----------
    surrogate
        Per-room surrogate.
    x
        Decision vector of the plan.
    orientation
        Azimuth of the plan.
    glazing
        Glazing of the plan, or ``None``.

    Returns
    -------
    numpy.ndarray
        One intensity per room, in the indicator's unit per square metre.
    """
    contributions = np.asarray(surrogate.evaluate_rooms(x, orientation, glazing=glazing))
    intensities: np.ndarray = contributions.astype(float) / _areas(x)[0]
    return intensities


def scalarise(
    spec: Scalarisation | ScalarisationKind,
    surrogate: PerRoomSurrogate,
    x: np.ndarray,
    orientation: Orientation,
    *,
    glazing: Glazing | None = None,
    with_gradient: bool = True,
) -> tuple[float, np.ndarray]:
    """Scalarised per-room daylight and its gradient: what Frank-Wolfe maximises.

    Parameters
    ----------
    spec
        Scalarisation, or its name for the default settings.
    surrogate
        Per-room surrogate; its Jacobian comes from
        :func:`~archlux.light.protocol.room_jacobian`.
    x
        Decision vector of the plan.
    orientation
        Azimuth of the plan.
    glazing
        Glazing of the plan, or ``None``.
    with_gradient
        ``False`` skips the Jacobian (the value alone, gradient returned as zeros).

    Returns
    -------
    tuple of float and numpy.ndarray
        The scalar and its gradient. **Probabilistic** like any surrogate value: a
        direction for the optimiser, not a daylight measurement.
    """
    contributions = np.asarray(surrogate.evaluate_rooms(x, orientation, glazing=glazing))
    vector = np.asarray(x, dtype=float).ravel()
    jacobian = (
        room_jacobian(surrogate, x, orientation, glazing=glazing)
        if with_gradient
        else np.zeros((contributions.size, vector.size), dtype=float)
    )
    return Scalarisation.of(spec).value_and_gradient(contributions.astype(float), jacobian, vector)
