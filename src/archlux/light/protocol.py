"""``Surrogate`` protocol: the **only** interface between the pure core and the learned part.

Three methods, not one more. That narrowness is what allows three interchangeable
implementations (analytic with closed forms, learned with a transformer, and the
split-flux oracle) without ``solve`` knowing which one it handles.

`solve` depends on **this file**, never on :mod:`archlux.light.learned`. The dependency
test (`tests/test_dependances.py`) fails the CI if this rule is crossed.

**Vector input only.** A surrogate taking an image as input has a gradient of zero almost
everywhere: the optimizer goes blind and the project is impossible (`ARCHITECTURE.md`
§10, first anti-pattern).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

import numpy as np

from archlux._deprecation import Alias, lazy_aliases, renamed_parameters
from archlux.types import Indicator, indicator_sign

if TYPE_CHECKING:
    from archlux.arrays import FloatVector
    from archlux.types import Opening, Orientation, Wall

__all__ = [
    "Adjustable",
    "Glazing",
    "PerRoomGradientSurrogate",
    "PerRoomSurrogate",
    "Surrogate",
    "WrapsSurrogate",
    "point_prediction",
    "room_jacobian",
    "separable_room_jacobian",
]

_FIELDS_PER_ROOM = 4
"""``(x, y, w, h)`` per room, the contract of ``geom.polytope.FIELDS`` (not imported:
``light`` does not depend on ``geom``)."""

_JACOBIAN_STEP = 1e-6
"""Centred finite-difference step, in metres, of the default per-room Jacobian."""


@dataclass(frozen=True, slots=True)
class Glazing:
    """Glazing of a plan, **invariant** during the optimization.

    The decision vector only carries ``(x, y, w, h)`` per room: it says **nothing** about
    the openings. Yet they are what determines daylight. Measured on 369 Swiss
    apartments, target = irradiance simulated by ray tracing, split by site: the analytic
    surrogate gets ``R² = −0.000`` and the perceptron ``R² = −0.667``, both at or below
    the plain mean. No model can do better from rectangles without windows; this is not a
    capacity defect, it is an input defect.

    Openings are described **relatively to their wall** (`ARCHITECTURE.md` §10) and do not
    move during Frank-Wolfe: only the partitions move, and the openings follow without
    synchronization. This object is therefore built once, at the start, and passed on
    unchanged to every iteration.

    Attributes
    ----------
    walls : tuple of Wall
        Walls carrying the openings. Needed to derive an absolute position on demand,
        never to store it.
    openings : tuple of Opening
        Openings, in relative coordinates ``(wall_id, s, relative_width)``.
    """

    walls: tuple[Wall, ...] = ()
    openings: tuple[Opening, ...] = ()

    @property
    def empty(self) -> bool:
        """Say whether no glazing is described.

        A surrogate that receives empty glazing must behave **exactly** as if it had
        received none: that is what makes the extension of the protocol backward
        compatible.

        Returns
        -------
        bool
            ``True`` when no opening is described.
        """
        return not self.openings


@runtime_checkable
class PerRoomSurrogate(Protocol):
    """Surrogate that exposes its values **per room**, not only their sum.

    Why this protocol exists
    ------------------------
    :class:`Surrogate` returns **one scalar per plan**. Daylight is a **per-room**
    quantity, and the measurement is unambiguous: over 367,466 rooms of Swiss Dwellings,
    **92 % of the variance is within the apartment**. The identity of the building, which
    carries urban mask, climate and sun position, explains only 2.6 %.

    Aggregating to a dwelling mean therefore amounts to predicting a quantity whose
    variance is only 7.7 % of the phenomenon. That explains the measured ``R² ≈ 0``, more
    than the poverty of the inputs does.

    Consequence: **no sDA-type indicator is representable** by a plan scalar. The sDA is
    defined per room (share of the floor above 300 lux), never per dwelling.

    This protocol is **optional** and **additive**. ``solve`` keeps using only
    :class:`Surrogate`: the scalarization stays explicit and is the caller's job, which
    keeps an implicit mean from slipping into the optimization objective.
    """

    def evaluate_rooms(
        self, x: FloatVector, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> FloatVector:
        """Return one value per room, in the order of ``Polytope.index``.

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
            Dimension ``len(x) // 4``: one value per room.

        Guarantees
        ----------
        - Consistency: the scalarization chosen by the implementation must give back
          :meth:`Surrogate.evaluate`. For the analytic surrogates of the repository this
          is the **sum**, checked by a test.
        """
        ...


@runtime_checkable
class PerRoomGradientSurrogate(PerRoomSurrogate, Protocol):
    """A :class:`PerRoomSurrogate` that also differentiates each room's value.

    Optional, like :class:`PerRoomSurrogate`: :func:`room_jacobian` gives a Jacobian to
    any per-room surrogate, by finite differences when this method is missing, so an
    existing implementation keeps working unchanged (PLAN.md 6.1).
    """

    def gradient_rooms(
        self, x: FloatVector, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> FloatVector:
        """Return the Jacobian of :meth:`PerRoomSurrogate.evaluate_rooms`.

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
            Shape ``(len(x) // 4, len(x))``: row ``i`` is ∂value_i/∂x. The rows sum to
            :meth:`Surrogate.gradient` when the values sum to :meth:`Surrogate.evaluate`.
        """
        ...


def separable_room_jacobian(gradient: FloatVector) -> FloatVector:
    """Per-room Jacobian of a surrogate whose room values depend on their own fields only.

    For such a surrogate (both closed forms of the repository), ∂value_i/∂x is zero
    outside the four fields of room ``i``, and inside them it equals the plan gradient,
    since the plan value is the sum of the room values. The Jacobian is therefore the
    plan gradient spread on a block diagonal: exact, not approximated.

    Parameters
    ----------
    gradient
        Plan gradient, ``(x, y, w, h)`` per room.

    Returns
    -------
    numpy.ndarray
        Shape ``(len(gradient) // 4, len(gradient))``.
    """
    flat = np.asarray(gradient, dtype=float).ravel()
    n_rooms = flat.size // _FIELDS_PER_ROOM
    jacobian = np.zeros((n_rooms, flat.size), dtype=float)
    for i in range(n_rooms):
        block = slice(i * _FIELDS_PER_ROOM, (i + 1) * _FIELDS_PER_ROOM)
        jacobian[i, block] = flat[block]
    return jacobian


def room_jacobian(
    surrogate: PerRoomSurrogate,
    x: FloatVector,
    orientation: Orientation,
    *,
    glazing: Glazing | None = None,
) -> FloatVector:
    """Per-room Jacobian of any per-room surrogate: the default adapter.

    Uses :meth:`PerRoomGradientSurrogate.gradient_rooms` when the surrogate has it, and
    centred finite differences of :meth:`PerRoomSurrogate.evaluate_rooms` otherwise
    (step ``1e-6`` m, ``2 len(x)`` evaluations).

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
        Shape ``(n_rooms, len(x))``.
    """
    if isinstance(surrogate, PerRoomGradientSurrogate):
        return np.asarray(surrogate.gradient_rooms(x, orientation, glazing=glazing), dtype=float)
    x0 = np.asarray(x, dtype=float).ravel()
    columns = []
    for k in range(x0.size):
        plus, minus = x0.copy(), x0.copy()
        plus[k] += _JACOBIAN_STEP
        minus[k] -= _JACOBIAN_STEP
        high = np.asarray(surrogate.evaluate_rooms(plus, orientation, glazing=glazing))
        low = np.asarray(surrogate.evaluate_rooms(minus, orientation, glazing=glazing))
        columns.append((high - low) / (2.0 * _JACOBIAN_STEP))
    return np.stack(columns, axis=1).astype(float)


@runtime_checkable
class Surrogate(Protocol):
    """Differentiable model of a daylight indicator.

    Every implementation honours three obligations:

    1. the input is the decision vector of the polytope, never a raster and, since the
       extension of the protocol, the :class:`Glazing` that goes with it;
    2. :meth:`gradient` is consistent with :meth:`evaluate`, checked by
       :func:`archlux.light.validation.validate_gradient`;
    3. :meth:`uncertainty` never returns a bare scalar without its scale.
    """

    @property
    def indicator(self) -> Indicator:
        """Name of the modelled indicator (``"sDA"``, ``"ASE"``, ...)."""
        ...

    def evaluate(
        self, x: FloatVector, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> float:
        """Estimate the indicator for the plan encoded by ``x``.

        Parameters
        ----------
        x : numpy.ndarray
            Decision vector, ordered by ``Polytope.index``.
        orientation : Orientation
            Azimuth, treated as a circular variable.
        glazing : Glazing or None, optional
            Glazing, constant during the optimization. ``None``, the default, means
            "information absent": the implementation must then fall back on its default
            assumption, as before the extension of the protocol. An implementation may
            ignore it.

        Returns
        -------
        float
            Point estimate. **No guarantee** in itself: the guarantee comes from
            :mod:`archlux.uq`, which attaches a conformal interval to it.

        Guarantees
        ----------
        - Performance: **probabilistic only**, and only once the value has gone through
          the conformal calibration. This method alone guarantees nothing.
        """
        ...

    def gradient(
        self, x: FloatVector, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> FloatVector:
        """Return ∂indicator/∂x, in the basis of the polytope.

        This is **all** that learning provides to the system: a direction. The generator
        decides the order, the solver decides the dimensions.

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
            Same dimension as ``x``.
        """
        ...

    def uncertainty(
        self, x: FloatVector, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> float:
        """Predictive standard deviation, in the unit of the indicator.

        Serves as the non-conformity score of :mod:`archlux.uq.conformal` and as the
        sampling criterion of the active learning of milestone 6.

        Parameters
        ----------
        x
            Decision vector of the plan.
        orientation
            Azimuth of the plan.
        glazing
            Glazing of the plan, or ``None``.
        """
        ...


@runtime_checkable
class Adjustable(Surrogate, Protocol):
    """A :class:`Surrogate` that can also be retrained from labeled data.

    Not every surrogate is adjustable: the analytic and split-flux ones are frozen,
    closed-form. This protocol documents the contract :class:`archlux.active.loop.Loop`
    relies on (PLAN.md phase 4, block 12, item 34). At run time ``Loop`` still tests
    for a callable ``fit`` attribute rather than ``isinstance(surrogate, Adjustable)``:
    the protocol check would also demand ``gradient``, which ``Loop`` never calls, and
    on Python >= 3.12 it ignores ``__getattr__``, so a forwarding wrapper would be
    silently left untrained.
    """

    def fit(
        self,
        xs: tuple[FloatVector, ...],
        ys: FloatVector,
        orientations: tuple[Orientation, ...],
        *,
        seed: int,
        epochs: int = 120,
        lr: float = 0.08,
        glazing: tuple[Glazing | None, ...] | None = None,
    ) -> None:
        """Retrain in place from labeled data.

        Parameters
        ----------
        xs
            Decision vectors of the training plans.
        ys
            Target indicator of each plan.
        orientations
            Azimuth of each plan.
        seed
            Seed of the training.
        epochs
            Number of passes over the data.
        lr
            Learning rate.
        glazing
            Glazing of each plan, or ``None``.
        """
        ...


@runtime_checkable
class WrapsSurrogate(Protocol):
    """An objective built on a surrogate, such as the pessimistic ``Daylight``.

    Its :meth:`Surrogate.evaluate` may return ``mu - q sigma`` rather than a prediction;
    ``surrogate`` gives access to the prediction itself (PLAN.md batch 1.6).
    """

    @property
    def surrogate(self) -> Surrogate:
        """The wrapped surrogate, whose ``evaluate`` is a point prediction."""
        ...


@renamed_parameters({"baies": "glazing"})
def point_prediction(
    objective: Surrogate,
    x: FloatVector,
    orientation: Orientation,
    *,
    glazing: Glazing | None = None,
) -> tuple[float, float]:
    """Point prediction ``mu`` and uncertainty ``sigma`` behind an objective.

    ``mu`` is in the sign of the indicator (see below).

    A conformal interval is centred on the prediction, never on a pessimistic objective:
    centring it on ``mu - q sigma`` would subtract the margin twice. Every wrapping layer
    is removed, so that ``Daylight(Daylight(s))`` does not keep one margin.

    Surrogates return ASE **negated**, so that Frank-Wolfe, which maximizes, reduces
    glare (:class:`archlux.light.analytic.AnalyticSurrogate`). The prediction is
    given back as a positive ASE, the quantity the calibration and the report read.

    Parameters
    ----------
    objective
        Objective, possibly wrapping a surrogate.
    x
        Decision vector of the plan.
    orientation
        Azimuth of the plan.
    glazing
        Glazing of the plan, or ``None``.

    Returns
    -------
    tuple of float
        ``(mu, sigma)`` of the underlying surrogate.
    """
    surrogate: Surrogate = objective
    while isinstance(surrogate, WrapsSurrogate):
        surrogate = surrogate.surrogate
    mu = float(surrogate.evaluate(x, orientation, glazing=glazing))
    sigma = float(surrogate.uncertainty(x, orientation, glazing=glazing))
    mu *= indicator_sign(surrogate.indicator)
    return mu, sigma


__getattr__ = lazy_aliases(
    __name__,
    {
        "Substitut": Alias(Surrogate, "archlux.light.protocol.Surrogate"),
        "Baies": Alias(Glazing, "archlux.light.protocol.Glazing"),
        "SubstitutParPiece": Alias(PerRoomSurrogate, "archlux.light.protocol.PerRoomSurrogate"),
    },
)
