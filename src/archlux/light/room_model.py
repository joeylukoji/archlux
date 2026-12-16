"""Per-room perceptron, its bootstrap ensemble, and the per-room surrogate (PLAN.md 6.3).

The model maps the descriptors of :mod:`archlux.light.room_features` to one value per
room. It is a one-hidden-layer ``tanh`` perceptron in NumPy, trained by Adam on
standardised inputs and target: small enough to be fitted ten times in an experiment,
smooth enough to give the optimizer a usable finite-difference Jacobian.

The ensemble follows the recipe of :mod:`archlux.bench.ensemble` (bootstrap members with
distinct derived seeds, mean as prediction, floored sample standard deviation as
``sigma_hat``), with one change: the bootstrap resamples **whole groups** (sites), since
rooms of one site are not independent. Its spread is **not** a calibrated standard
deviation; only a conformal step can turn it into an interval.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from archlux.errors import InvariantViolation
from archlux.light.protocol import Glazing
from archlux.light.room_features import room_features
from archlux.seeds import derive
from archlux.types import Indicator, Orientation

__all__ = [
    "SIGMA_FLOOR",
    "LearnedRoomSurrogate",
    "PerceptronConfig",
    "RoomEnsemble",
    "RoomPerceptron",
    "fit_room_ensemble",
    "fit_room_perceptron",
]

SIGMA_FLOOR = 1e-6
"""Smallest reported spread, as :data:`archlux.bench.ensemble.SIGMA_FLOOR`."""

_BETA1, _BETA2, _ADAM_EPS = 0.9, 0.999, 1e-8


@dataclass(frozen=True, slots=True)
class PerceptronConfig:
    """Hyperparameters of :func:`fit_room_perceptron`.

    Attributes
    ----------
    hidden : int
        Width of the hidden layer.
    epochs : int
        Passes over the training rooms.
    batch : int
        Mini-batch size.
    learning_rate : float
        Adam step size.
    weight_decay : float
        L2 penalty on the weights (not the biases).
    """

    hidden: int = 32
    epochs: int = 150
    batch: int = 256
    learning_rate: float = 3e-3
    weight_decay: float = 1e-4


@dataclass(frozen=True, slots=True)
class RoomPerceptron:
    """A fitted one-hidden-layer perceptron, per room.

    Attributes
    ----------
    centre, scale : numpy.ndarray
        Feature standardisation.
    w1, b1, w2 : numpy.ndarray
        Hidden weights ``(F, H)``, hidden biases ``(H,)``, output weights ``(H,)``.
    b2 : float
        Output bias.
    y_centre, y_scale : float
        Target standardisation.
    residual : float
        Root mean squared training residual, in target units: the constant ``sigma``.
    """

    centre: np.ndarray
    scale: np.ndarray
    w1: np.ndarray
    b1: np.ndarray
    w2: np.ndarray
    b2: float
    y_centre: float
    y_scale: float
    residual: float

    def predict(self, features: np.ndarray) -> np.ndarray:
        """Predict one value per row.

        Parameters
        ----------
        features : numpy.ndarray
            Shape ``(n, F)``, columns as at fit time.

        Returns
        -------
        numpy.ndarray
            Shape ``(n,)``, in target units.

        Raises
        ------
        InvariantViolation
            Wrong number of columns.
        """
        z = _standardise(features, self.centre, self.scale)
        hidden = np.tanh(z @ self.w1 + self.b1)
        out: np.ndarray = (hidden @ self.w2 + self.b2) * self.y_scale + self.y_centre
        return out


@dataclass(frozen=True, slots=True)
class RoomEnsemble:
    """Bootstrap ensemble of :class:`RoomPerceptron`.

    Attributes
    ----------
    members : tuple of RoomPerceptron
        At least two members.
    """

    members: tuple[RoomPerceptron, ...]

    def __post_init__(self) -> None:
        """Refuse fewer than two members.

        Raises
        ------
        InvariantViolation
            One member has no spread.
        """
        if len(self.members) < 2:
            raise InvariantViolation(("an ensemble needs >= 2 members",))

    def predict(self, features: np.ndarray) -> np.ndarray:
        """Mean of the members.

        Parameters
        ----------
        features : numpy.ndarray
            Shape ``(n, F)``.

        Returns
        -------
        numpy.ndarray
            Shape ``(n,)``.
        """
        mean: np.ndarray = self._all(features).mean(axis=0)
        return mean

    def spread(self, features: np.ndarray) -> np.ndarray:
        """Sample standard deviation of the members, floored at :data:`SIGMA_FLOOR`.

        Parameters
        ----------
        features : numpy.ndarray
            Shape ``(n, F)``.

        Returns
        -------
        numpy.ndarray
            Shape ``(n,)``, positive, varying per row.
        """
        sigma: np.ndarray = np.maximum(self._all(features).std(axis=0, ddof=1), SIGMA_FLOOR)
        return sigma

    def _all(self, features: np.ndarray) -> np.ndarray:
        """Predictions of every member.

        Parameters
        ----------
        features
            Shape ``(n, F)``.

        Returns
        -------
        numpy.ndarray
            Shape ``(K, n)``.
        """
        return np.stack([m.predict(features) for m in self.members])


def _standardise(features: np.ndarray, centre: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """Centre and scale the columns, after checking their number.

    Parameters
    ----------
    features
        Shape ``(n, F)``.
    centre, scale
        Per-column statistics.

    Returns
    -------
    numpy.ndarray
        The standardised matrix.

    Raises
    ------
    InvariantViolation
        Not a matrix with ``F`` columns.
    """
    matrix = np.asarray(features, dtype=float)
    if matrix.ndim != 2 or matrix.shape[1] != centre.size:
        raise InvariantViolation((f"features {matrix.shape}: expected {centre.size} columns",))
    standard: np.ndarray = (matrix - centre) / scale
    return standard


def _check(features: np.ndarray, targets: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Validate a training set.

    Parameters
    ----------
    features
        Shape ``(n, F)``.
    targets
        Shape ``(n,)``.

    Returns
    -------
    tuple of numpy.ndarray
        The float arrays.

    Raises
    ------
    InvariantViolation
        Shapes that disagree, fewer than two rows, or non-finite values.
    """
    x = np.asarray(features, dtype=float)
    y = np.asarray(targets, dtype=float).ravel()
    if x.ndim != 2 or x.shape[0] != y.size or y.size < 2:
        raise InvariantViolation((f"features {x.shape} and targets {y.shape} disagree",))
    if not (np.all(np.isfinite(x)) and np.all(np.isfinite(y))):
        raise InvariantViolation(("non-finite training data",))
    return x, y


def _adam_step(
    params: list[np.ndarray], grads: list[np.ndarray], state: list[np.ndarray], t: int, lr: float
) -> None:
    """One in-place Adam update.

    Parameters
    ----------
    params
        Parameter arrays, updated in place.
    grads
        Their gradients.
    state
        First then second moments, two arrays per parameter, updated in place.
    t
        Step number, from 1.
    lr
        Step size.
    """
    for k, (p, g) in enumerate(zip(params, grads, strict=True)):
        m, v = state[2 * k], state[2 * k + 1]
        m *= _BETA1
        m += (1.0 - _BETA1) * g
        v *= _BETA2
        v += (1.0 - _BETA2) * g * g
        p -= lr * (m / (1.0 - _BETA1**t)) / (np.sqrt(v / (1.0 - _BETA2**t)) + _ADAM_EPS)


def _gradients(
    params: list[np.ndarray], z: np.ndarray, y: np.ndarray, decay: float
) -> list[np.ndarray]:
    """Gradient of the mean squared error plus L2 on the weights.

    Parameters
    ----------
    params
        ``[w1, b1, w2, b2]``, ``b2`` as a one-element array.
    z
        Standardised batch features.
    y
        Standardised batch targets.
    decay
        L2 penalty.

    Returns
    -------
    list of numpy.ndarray
        One gradient per parameter.
    """
    w1, b1, w2, b2 = params
    hidden = np.tanh(z @ w1 + b1)
    error = (hidden @ w2 + b2[0] - y) * (2.0 / y.size)
    back = np.outer(error, w2) * (1.0 - hidden**2)
    return [
        z.T @ back + decay * w1,
        back.sum(axis=0),
        hidden.T @ error + decay * w2,
        np.array([error.sum()]),
    ]


def fit_room_perceptron(
    features: np.ndarray,
    targets: np.ndarray,
    *,
    seed: int,
    config: PerceptronConfig | None = None,
) -> RoomPerceptron:
    """Fit a per-room perceptron by Adam on the mean squared error.

    Parameters
    ----------
    features : numpy.ndarray
        Shape ``(n, F)``, one row per room.
    targets : numpy.ndarray
        Shape ``(n,)``.
    seed : int
        Initialisation and shuffling seed. Mandatory (`ARCHITECTURE.md` §7).
    config : PerceptronConfig or None, optional
        Hyperparameters; defaults of :class:`PerceptronConfig` when ``None``.

    Returns
    -------
    RoomPerceptron
        The fitted model; same seed and data give the same weights.

    Raises
    ------
    InvariantViolation
        Shapes that disagree or non-finite data.
    """
    cfg = config if config is not None else PerceptronConfig()
    x, y = _check(features, targets)
    centre, scale = x.mean(axis=0), x.std(axis=0)
    scale = np.where(scale > 0.0, scale, 1.0)
    y_centre, y_scale = float(y.mean()), float(y.std()) or 1.0
    z, t = (x - centre) / scale, (y - y_centre) / y_scale
    rng = np.random.default_rng(seed)
    params = [
        rng.normal(0.0, 1.0 / np.sqrt(x.shape[1]), size=(x.shape[1], cfg.hidden)),
        np.zeros(cfg.hidden),
        rng.normal(0.0, 1.0 / np.sqrt(cfg.hidden), size=cfg.hidden),
        np.zeros(1),
    ]
    state = [np.zeros_like(p) for p in params for _ in range(2)]
    step = 0
    for _ in range(cfg.epochs):
        order = rng.permutation(t.size)
        for start in range(0, t.size, cfg.batch):
            batch = order[start : start + cfg.batch]
            step += 1
            grads = _gradients(params, z[batch], t[batch], cfg.weight_decay)
            _adam_step(params, grads, state, step, cfg.learning_rate)
    model = RoomPerceptron(
        centre, scale, params[0], params[1], params[2], float(params[3][0]), y_centre, y_scale, 0.0
    )
    residual = float(np.sqrt(np.mean((model.predict(x) - y) ** 2)))
    return replace(model, residual=residual)


def fit_room_ensemble(
    features: np.ndarray,
    targets: np.ndarray,
    groups: np.ndarray,
    *,
    seed: int,
    n_members: int = 5,
    config: PerceptronConfig | None = None,
) -> RoomEnsemble:
    """Fit ``n_members`` perceptrons on bootstrap resamples of whole groups.

    Parameters
    ----------
    features : numpy.ndarray
        Shape ``(n, F)``.
    targets : numpy.ndarray
        Shape ``(n,)``.
    groups : numpy.ndarray
        Group label per row (the site): a resample draws groups with replacement.
    seed : int
        Root seed; member ``k`` uses ``derive(seed, "member/<k>")``.
    n_members : int, optional
        Ensemble size, at least two.
    config : PerceptronConfig or None, optional
        Hyperparameters of every member.

    Returns
    -------
    RoomEnsemble
        The fitted ensemble.

    Raises
    ------
    InvariantViolation
        Fewer than two members, or shapes that disagree.
    """
    if n_members < 2:
        raise InvariantViolation(("an ensemble needs >= 2 members",))
    x, y = _check(features, targets)
    labels = np.asarray(groups).ravel()
    if labels.size != y.size:
        raise InvariantViolation((f"{labels.size} groups for {y.size} rows",))
    unique, inverse = np.unique(labels, return_inverse=True)
    rows = [np.flatnonzero(inverse == g) for g in range(unique.size)]
    members = []
    for k in range(n_members):
        member_seed = derive(seed, f"member/{k}")
        drawn = np.random.default_rng(member_seed).integers(0, unique.size, size=unique.size)
        index = np.concatenate([rows[g] for g in drawn])
        members.append(fit_room_perceptron(x[index], y[index], seed=member_seed, config=config))
    return RoomEnsemble(tuple(members))


@dataclass(frozen=True, slots=True)
class LearnedRoomSurrogate:
    """Per-room surrogate over :func:`~archlux.light.room_features.room_features`.

    Implements :class:`~archlux.light.protocol.PerRoomSurrogate`; its Jacobian comes from
    :func:`~archlux.light.protocol.room_jacobian` (finite differences).

    Attributes
    ----------
    model : RoomPerceptron or RoomEnsemble
        Fitted model.
    target_indicator : Indicator
        Label of the learned target. For Swiss Dwellings it is an irradiance at a fixed
        instant, **not** an LM-83 sDA (`docs/data/swiss-dwellings.md`).
    """

    model: RoomPerceptron | RoomEnsemble
    target_indicator: Indicator = "sDA"

    @property
    def indicator(self) -> Indicator:
        """Label of the learned target.

        Returns
        -------
        Indicator
            :attr:`target_indicator`.
        """
        return self.target_indicator

    def evaluate_rooms(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> np.ndarray:
        """One prediction per room.

        Parameters
        ----------
        x : numpy.ndarray
            Decision vector.
        orientation : Orientation
            Azimuth of the plan.
        glazing : Glazing or None, optional
            Openings.

        Returns
        -------
        numpy.ndarray
            Shape ``(len(x) // 4,)``.
        """
        return self.model.predict(room_features(x, orientation, glazing))

    def uncertainty_rooms(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> np.ndarray:
        """``sigma_hat`` per room: the ensemble spread, or the constant training residual.

        Parameters
        ----------
        x : numpy.ndarray
            Decision vector.
        orientation : Orientation
            Azimuth of the plan.
        glazing : Glazing or None, optional
            Openings.

        Returns
        -------
        numpy.ndarray
            Shape ``(len(x) // 4,)``, positive.
        """
        features = room_features(x, orientation, glazing)
        if isinstance(self.model, RoomEnsemble):
            return self.model.spread(features)
        return np.full(features.shape[0], max(self.model.residual, SIGMA_FLOOR))
