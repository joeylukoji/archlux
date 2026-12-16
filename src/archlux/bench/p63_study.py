"""PLAN.md 6.3: per-room surrogate with openings against trivial baselines.

Frozen preregistration: ``docs/preregistration/6.3-surrogate-vs-baselines.md``. This
module holds the pieces: the per-room table built from Swiss Dwellings apartments, the
cap of the site split to the preregistered size, the five models, their scores and the
cluster bootstrap by site. :mod:`archlux.bench.p63_report` runs them end to end.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields

import numpy as np
from scipy.stats import rankdata

from archlux.bench.stats import Interval
from archlux.data.loaders import split_by_site
from archlux.data.sd_rooms import SDApartment
from archlux.light.protocol import Glazing
from archlux.light.room_features import room_features
from archlux.light.room_model import PerceptronConfig, fit_room_ensemble, fit_room_perceptron
from archlux.light.split_flux import SplitFluxOracle
from archlux.seeds import derive

__all__ = [
    "B7B_APARTMENTS",
    "MIN_TEST_ROOMS",
    "MODELS",
    "SEED",
    "Prediction",
    "RoomTable",
    "build_table",
    "cap_splits",
    "cluster_bootstrap",
    "fit_and_predict",
    "score",
    "split_table",
]

SEED = 17
"""Root seed of every 6.3 stream (``derive(17, "6.3/...")``)."""
MIN_TEST_ROOMS = 11_919
"""Preregistered test size (``experiments/prereg_power.py``)."""
B7B_APARTMENTS = (1205, 426, 369)
"""Train / calibration / test apartments of B7b: the proportions the cap keeps."""
MODELS = (
    "constant (train mean)",
    "floor area alone",
    "analytic per room",
    "perceptron with openings",
    "ensemble",
)
"""The five predictors, in report order. The criterion compares the 4th with the 2nd."""


@dataclass(frozen=True, slots=True)
class RoomTable:
    """One row per labelled room.

    Attributes
    ----------
    apartment, site, room : numpy.ndarray
        Identifiers (strings): ``apartment_id``, ``site_id``, ``area_id``.
    area : numpy.ndarray
        Floor area, m².
    target : numpy.ndarray
        Simulated label.
    analytic : numpy.ndarray
        Raw per-room value of the frozen :class:`~archlux.light.split_flux.SplitFluxOracle`,
        the analytic reference the preregistration names.
    features : numpy.ndarray
        :func:`~archlux.light.room_features.room_features` rows.
    """

    apartment: np.ndarray
    site: np.ndarray
    room: np.ndarray
    area: np.ndarray
    target: np.ndarray
    analytic: np.ndarray
    features: np.ndarray

    def __len__(self) -> int:
        """Number of rooms.

        Returns
        -------
        int
            Row count.
        """
        return int(self.target.size)

    def select(self, mask: np.ndarray) -> RoomTable:
        """Rows where ``mask`` holds.

        Parameters
        ----------
        mask : numpy.ndarray
            Boolean row mask.

        Returns
        -------
        RoomTable
            The selected rows.
        """
        return RoomTable(*(getattr(self, f.name)[mask] for f in fields(self)))


@dataclass(frozen=True, slots=True)
class Prediction:
    """Predictions of one model on the test rooms.

    Attributes
    ----------
    mean : numpy.ndarray
        Point prediction per room.
    sigma : numpy.ndarray or None
        Per-room spread, for the ensemble only.
    """

    mean: np.ndarray
    sigma: np.ndarray | None = None


def build_table(
    apartments: Sequence[SDApartment], labels: Mapping[tuple[str, str], tuple[float, float]]
) -> RoomTable:
    """Per-room table of the labelled rooms.

    Features are computed on the whole apartment (all rooms and windows), then only the
    rooms with a simulation are kept.

    Parameters
    ----------
    apartments : sequence of SDApartment
        Apartments read by :func:`~archlux.data.sd_rooms.load_sd_rooms`.
    labels : Mapping
        ``(apartment_id, area_id) -> (value, area)`` from
        :func:`~archlux.data.loaders.load_sd_labels`.

    Returns
    -------
    RoomTable
        One row per labelled room, apartments in input order.
    """
    analytic = SplitFluxOracle()
    ids: list[tuple[str, str, str]] = []
    numbers: list[np.ndarray] = []
    for flat in apartments:
        x = flat.vector()
        glazing = Glazing(walls=flat.walls, openings=flat.openings)
        feats = room_features(x, flat.orientation, glazing)
        raw = analytic.evaluate_rooms(x, flat.orientation)
        for i, area_id in enumerate(flat.area_ids):
            if (flat.id, area_id) in labels:
                ids.append((flat.id, flat.site_id, area_id))
                value = labels[(flat.id, area_id)][0]
                area = flat.rooms[i].area
                numbers.append(np.concatenate([[area, value, raw[i]], feats[i]]))
    text = np.array(ids, dtype=str).reshape(-1, 3)
    data = np.array(numbers, dtype=float).reshape(len(numbers), -1)
    return RoomTable(
        text[:, 0], text[:, 1], text[:, 2], data[:, 0], data[:, 1], data[:, 2], data[:, 3:]
    )


def _take_sites(
    apartments: Sequence[SDApartment],
    rooms: Mapping[str, int],
    seed: int,
    *,
    rooms_goal: int,
    apartments_goal: int,
) -> list[SDApartment]:
    """Whole sites, in seeded order, until a room or an apartment count is reached.

    Parameters
    ----------
    apartments
        One split.
    rooms
        Labelled rooms per apartment.
    seed
        Seed of the site order.
    rooms_goal, apartments_goal
        Stop once either count is reached (``0`` disables a goal).

    Returns
    -------
    list of SDApartment
        The kept apartments, grouped by site.
    """
    by_site: dict[str, list[SDApartment]] = {}
    for flat in apartments:
        by_site.setdefault(flat.site_id, []).append(flat)
    order = sorted(by_site)
    kept: list[SDApartment] = []
    n_rooms = 0
    for k in np.random.default_rng(seed).permutation(len(order)):
        if (rooms_goal and n_rooms >= rooms_goal) or (
            apartments_goal and len(kept) >= apartments_goal
        ):
            break
        batch = by_site[order[int(k)]]
        kept.extend(batch)
        n_rooms += sum(rooms.get(a.id, 0) for a in batch)
    return kept


def cap_splits(
    splits: tuple[list[SDApartment], list[SDApartment], list[SDApartment]],
    rooms: Mapping[str, int],
    *,
    min_test_rooms: int = MIN_TEST_ROOMS,
    proportions: tuple[int, int, int] = B7B_APARTMENTS,
    seed: int,
) -> tuple[list[SDApartment], list[SDApartment], list[SDApartment]]:
    """Cap a site split to the preregistered size, by whole sites.

    The test split takes sites until it holds ``min_test_rooms`` labelled rooms; train
    and calibration then take sites until their apartment counts reach the B7b
    proportions of the test apartments. A test split that cannot reach the count is
    returned whole, as are the others: the report must then flag the shortfall.

    Parameters
    ----------
    splits : tuple of three lists of SDApartment
        Output of :func:`~archlux.data.loaders.split_by_site`.
    rooms : Mapping
        Labelled rooms per ``apartment_id``.
    min_test_rooms : int, optional
        Preregistered test size.
    proportions : tuple of int, optional
        Train / calibration / test apartments.
    seed : int
        Root seed; split ``i`` orders its sites with ``derive(seed, "cap/<i>")``.

    Returns
    -------
    tuple of three lists of SDApartment
        The capped splits.
    """
    train, calib, test = splits
    if sum(rooms.get(a.id, 0) for a in test) < min_test_rooms:
        return train, calib, test
    test_kept = _take_sites(
        test, rooms, derive(seed, "cap/2"), rooms_goal=min_test_rooms, apartments_goal=0
    )
    goals = [math.ceil(len(test_kept) * p / proportions[2]) for p in proportions[:2]]
    train_kept, calib_kept = (
        _take_sites(split, rooms, derive(seed, f"cap/{i}"), rooms_goal=0, apartments_goal=goal)
        for i, (split, goal) in enumerate(zip((train, calib), goals, strict=True))
    )
    return train_kept, calib_kept, test_kept


def split_table(
    apartments: Sequence[SDApartment], table: RoomTable, *, seed: int
) -> tuple[RoomTable, RoomTable, RoomTable]:
    """Split by site, cap to the preregistered size, and select the table rows.

    Parameters
    ----------
    apartments : sequence of SDApartment
        Every labelled apartment.
    table : RoomTable
        :func:`build_table` of ``apartments``.
    seed : int
        Split seed (``derive(17, "6.3/split")`` or ``".../<k>"``).

    Returns
    -------
    tuple of RoomTable
        Train, calibration, test rooms.
    """
    counts: dict[str, int] = {}
    for apartment in table.apartment.tolist():
        counts[apartment] = counts.get(apartment, 0) + 1
    splits = cap_splits(split_by_site(list(apartments), seed=seed), counts, seed=seed)
    return tuple(  # type: ignore[return-value]
        table.select(np.isin(table.apartment, [a.id for a in part])) for part in splits
    )


def _affine(x_train: np.ndarray, y_train: np.ndarray, x_test: np.ndarray) -> np.ndarray:
    """Least-squares affine rescaling fitted on the train rooms.

    Parameters
    ----------
    x_train, y_train
        Train predictor and target.
    x_test
        Test predictor.

    Returns
    -------
    numpy.ndarray
        Rescaled test predictor.
    """
    slope, intercept = np.polyfit(x_train, y_train, 1)
    rescaled: np.ndarray = slope * x_test + intercept
    return rescaled


def fit_and_predict(
    train: RoomTable,
    test: RoomTable,
    *,
    seed: int = SEED,
    config: PerceptronConfig | None = None,
    n_members: int = 5,
) -> dict[str, Prediction]:
    """Fit the five models on ``train`` and predict ``test``.

    Parameters
    ----------
    train, test : RoomTable
        Disjoint sites.
    seed : int, optional
        Root seed; models use ``derive(seed, "6.3/model/<name>")``.
    config : PerceptronConfig or None, optional
        Perceptron hyperparameters (members included).
    n_members : int, optional
        Ensemble size.

    Returns
    -------
    dict of str to Prediction
        Keyed by :data:`MODELS`, in that order.
    """
    perceptron = fit_room_perceptron(
        train.features, train.target, seed=derive(seed, "6.3/model/perceptron"), config=config
    )
    ensemble = fit_room_ensemble(
        train.features,
        train.target,
        train.site,
        seed=derive(seed, "6.3/model/ensemble"),
        n_members=n_members,
        config=config,
    )
    return {
        MODELS[0]: Prediction(np.full(len(test), float(train.target.mean()))),
        MODELS[1]: Prediction(_affine(train.area, train.target, test.area)),
        MODELS[2]: Prediction(_affine(train.analytic, train.target, test.analytic)),
        MODELS[3]: Prediction(perceptron.predict(test.features)),
        MODELS[4]: Prediction(ensemble.predict(test.features), ensemble.spread(test.features)),
    }


def _spearman(prediction: np.ndarray, target: np.ndarray) -> float:
    """Spearman rank correlation, ``nan`` for a constant input.

    Parameters
    ----------
    prediction, target
        Paired values.

    Returns
    -------
    float
        Rank correlation.
    """
    if np.ptp(prediction) == 0.0 or np.ptp(target) == 0.0:
        return math.nan
    return float(np.corrcoef(rankdata(prediction), rankdata(target))[0, 1])


def score(prediction: np.ndarray, target: np.ndarray) -> dict[str, float]:
    """Spearman ρ, MAE and R² of one prediction.

    Parameters
    ----------
    prediction, target : numpy.ndarray
        Paired values.

    Returns
    -------
    dict of str to float
        ``rho`` (``nan`` for a constant prediction), ``mae``, ``r2``.
    """
    error = target - prediction
    variance = float(target.var())
    r2 = 1.0 - float(np.mean(error**2)) / variance if variance > 0 else math.nan
    return {"rho": _spearman(prediction, target), "mae": float(np.abs(error).mean()), "r2": r2}


def _intervals(point: dict[str, float], draws: list[dict[str, float]]) -> dict[str, Interval]:
    """95 % percentile intervals around point estimates.

    Parameters
    ----------
    point
        Metrics on the full test set.
    draws
        Metrics on each resample.

    Returns
    -------
    dict of str to Interval
        One interval per metric (``nan`` bounds when the metric is undefined).
    """
    out = {}
    for name, value in point.items():
        values = np.array([d[name] for d in draws], dtype=float)
        values = values[np.isfinite(values)]
        low, high = np.percentile(values, [2.5, 97.5]) if values.size else (math.nan,) * 2
        out[name] = Interval(value, float(low), float(high))
    return out


def cluster_bootstrap(
    predictions: Mapping[str, np.ndarray],
    target: np.ndarray,
    sites: np.ndarray,
    *,
    n: int,
    seed: int,
    differences: Sequence[tuple[str, str]] = (),
) -> dict[str, dict[str, Interval]]:
    """Cluster bootstrap by site of ρ, MAE and R², and of paired differences.

    Each resample draws sites with replacement and keeps all their rooms; every model is
    scored on the same resample, so differences are paired.

    Parameters
    ----------
    predictions : Mapping
        Model name -> prediction per room.
    target : numpy.ndarray
        Label per room.
    sites : numpy.ndarray
        Site per room.
    n : int
        Resamples (2,000 preregistered).
    seed : int
        Resampling seed (``derive(17, "6.3/bootstrap")``).
    differences : sequence of (str, str), optional
        Pairs ``(a, b)`` reported as ``"a - b"``.

    Returns
    -------
    dict
        Model or difference name -> metric -> :class:`~archlux.bench.stats.Interval`.
    """
    unique, inverse = np.unique(sites, return_inverse=True)
    rows = [np.flatnonzero(inverse == g) for g in range(unique.size)]
    rng = np.random.default_rng(seed)
    names = [*predictions, *(f"{a} - {b}" for a, b in differences)]
    draws: dict[str, list[dict[str, float]]] = {name: [] for name in names}

    def scored(index: np.ndarray) -> dict[str, dict[str, float]]:
        out = {m: score(p[index], target[index]) for m, p in predictions.items()}
        for a, b in differences:
            out[f"{a} - {b}"] = {k: out[a][k] - out[b][k] for k in out[a]}
        return out

    point = scored(np.arange(target.size))
    for _ in range(n):
        index = np.concatenate([rows[g] for g in rng.integers(0, unique.size, unique.size)])
        for name, metrics in scored(index).items():
            draws[name].append(metrics)
    return {name: _intervals(point[name], draws[name]) for name in names}
