"""The B7 breakdown against the closed form, end to end (``experiments/j7_sd_groups.py``).

The paper's B7 compares the surrogate with Swiss Dwellings simulations
(``experiments/j7_sd_labels.py``, ``experiments/j7_sd_per_room.py``); that corpus is not
redistributed. This study runs the **same breakdown** on what is available everywhere:
typed four-room synthetic plans x 4 azimuths, split by source plan (train 50 % / test
50 %), reference = the frozen split-flux oracle (a closed form, **not** a simulation).
It measures how well each surrogate (affine analytic, dense network, bootstrap ensemble)
reproduces that oracle, by orientation and dominant room type, then per room for the
analytic surrogate rescaled per room. It never measures daylight.

Glazing cannot be broken down here: the synthetic plans carry no openings and the oracle
ignores glazing (its WWR is a constant).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from archlux.bench import breakdown as bd, repro, room_selection as rs
from archlux.bench.ensemble import fit_dense_ensemble
from archlux.bench.selection import fit_affine
from archlux.data.provenance import check_no_group_leakage, split_by_group
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.base import DenseSurrogate
from archlux.light.evaluation import orientation_sector
from archlux.light.protocol import Surrogate
from archlux.light.split_flux import SplitFluxOracle

__all__ = ["run_closed_form_breakdown"]

_FRACTIONS = (0.5, 0.0, 0.0, 0.5)
"""Train / calibration / validation / test shares of the split by source plan."""

_EPOCHS = 60
"""Training epochs of the dense network."""


@dataclass(frozen=True)
class _Level:
    """The rows of one breakdown: predictions per model, truths, clusters and labels."""

    ids: list[str]
    clusters: list[str]
    predictions: dict[str, np.ndarray | list[float]]
    truth: np.ndarray
    labels: dict[str, list[str]]


def _dominant(v: rs.RoomVariant) -> str:
    """Type of the largest room (the plan-level label of :mod:`archlux.light.evaluation`).

    Parameters
    ----------
    v : RoomVariant
        A four-room variant.

    Returns
    -------
    str
        The type of its largest room.
    """
    areas = [v.x[4 * k + 2] * v.x[4 * k + 3] for k in range(len(rs.ROOM_IDS))]
    return v.room_types[int(np.argmax(areas))]


def _fit_models(
    train: list[rs.RoomVariant],
    oracle: Surrogate,
    analytic: AnalyticSurrogate,
    *,
    seed: int,
    k: int,
) -> dict[str, Surrogate]:
    """Fit the affine analytic surrogate, the dense network and the bootstrap ensemble.

    Parameters
    ----------
    train : list of RoomVariant
        Training variants.
    oracle : Surrogate
        The closed-form reference that labels them.
    analytic : AnalyticSurrogate
        The analytic surrogate to rescale.
    seed : int
        Training seed.
    k : int
        Members of the ensemble.

    Returns
    -------
    dict of str to Surrogate
        ``analytic_affine``, ``dense`` and ``ensemble``, in that order.
    """
    xs, oris = [v.x for v in train], [v.orientation for v in train]
    y_train = np.array([oracle.evaluate(v.x, v.orientation) for v in train])
    dense = DenseSurrogate()
    models: dict[str, Surrogate] = {
        "analytic_affine": fit_affine(analytic, xs, oris, y_train),
        "dense": dense,
        "ensemble": fit_dense_ensemble(xs, y_train, oris, k=k, seed=seed),
    }
    dense.fit(tuple(xs), y_train, tuple(oris), seed=seed, epochs=_EPOCHS)
    return models


def _plan_level(
    test: list[rs.RoomVariant], models: dict[str, Surrogate], oracle: Surrogate
) -> _Level:
    """Plan-level rows: one per test variant, labelled by orientation and dominant room.

    Parameters
    ----------
    test : list of RoomVariant
        Test variants.
    models : dict of str to Surrogate
        The fitted surrogates.
    oracle : Surrogate
        The reference.

    Returns
    -------
    _Level
        The rows; glazing is labelled as not represented.
    """
    return _Level(
        ids=[v.id.key for v in test],
        clusters=[v.id.source for v in test],
        predictions={
            name: [m.evaluate(v.x, v.orientation) for v in test] for name, m in models.items()
        },
        truth=np.array([oracle.evaluate(v.x, v.orientation) for v in test]),
        labels={
            "orientation": [orientation_sector(v.orientation.deg) for v in test],
            "dominant_room_type": [_dominant(v) for v in test],
            "glazing": ["not represented (no openings; oracle ignores glazing)"] * len(test),
        },
    )


def _rescaled_rooms(
    train: list[rs.RoomVariant],
    test: list[rs.RoomVariant],
    analytic: AnalyticSurrogate,
    oracle: SplitFluxOracle,
) -> tuple[np.ndarray, float, float]:
    """Per-room predictions of the analytic surrogate, rescaled by one affine map.

    Parameters
    ----------
    train, test : list of RoomVariant
        The map is fitted on ``train`` and applied to ``test``.
    analytic : AnalyticSurrogate
        The per-room surrogate, in arbitrary units.
    oracle : SplitFluxOracle
        The per-room reference.

    Returns
    -------
    tuple
        The test predictions (one per room), then the scale and offset.
    """
    raw = np.concatenate([analytic.evaluate_rooms(v.x, v.orientation) for v in train])
    room_y = np.concatenate([oracle.evaluate_rooms(v.x, v.orientation) for v in train])
    scale, offset = np.polyfit(raw, room_y, 1)
    pred = np.concatenate(
        [offset + scale * analytic.evaluate_rooms(v.x, v.orientation) for v in test]
    )
    return pred, float(scale), float(offset)


def _room_level(test: list[rs.RoomVariant], pred: np.ndarray, oracle: SplitFluxOracle) -> _Level:
    """Room-level rows of the rescaled analytic surrogate (unit = room).

    Parameters
    ----------
    test : list of RoomVariant
        Test variants.
    pred : numpy.ndarray
        Rescaled predictions, one per room of ``test``, in order.
    oracle : SplitFluxOracle
        The per-room reference.

    Returns
    -------
    _Level
        The rows, labelled by room type and orientation.
    """
    return _Level(
        ids=[f"{v.id.key}/{r}" for v in test for r in rs.ROOM_IDS],
        clusters=[v.id.source for v in test for _ in rs.ROOM_IDS],
        predictions={"analytic_affine_per_room": pred},
        truth=np.concatenate([oracle.evaluate_rooms(v.x, v.orientation) for v in test]),
        labels={
            "room_type": [t for v in test for t in v.room_types],
            "orientation": [
                orientation_sector(v.orientation.deg) for v in test for _ in rs.ROOM_IDS
            ],
        },
    )


def _summary(plans: _Level, rooms: _Level, *, header: str, seed: int) -> str:
    """Markdown summary: one breakdown per plan-level model, then the room level.

    Parameters
    ----------
    plans, rooms : _Level
        Plan-level and room-level rows.
    header : str
        Title and protocol paragraph.
    seed : int
        Seed of the cluster bootstrap.

    Returns
    -------
    str
        The Markdown document.
    """
    body = ""
    for name, p in plans.predictions.items():
        table = bd.breakdown(p, plans.truth, plans.clusters, plans.labels, seed=seed)
        body += f"## Plan level: `{name}`\n\n" + bd.to_markdown(table, unit="score") + "\n"
    body += "## Room level: analytic surrogate rescaled per room\n\n"
    (pred,) = rooms.predictions.values()
    table = bd.breakdown(pred, rooms.truth, rooms.clusters, rooms.labels, seed=seed)
    return header + body + bd.to_markdown(table, unit="score")


def run_closed_form_breakdown(
    out: Path, *, n_sources: int, command: str, seed: int = 17, k: int = 5
) -> None:
    """Fit the three surrogates, break their errors down and write the results.

    Parameters
    ----------
    out : pathlib.Path
        Output directory: ``j7_sd_groups_raw.csv``, ``j7_sd_groups_rooms_raw.csv``,
        ``j7_sd_groups.md`` and ``j7_sd_groups_manifest.json``.
    n_sources : int
        Number of typed four-room source plans.
    command : str
        The command line recorded in the manifest.
    seed : int, optional
        Root seed (default 17).
    k : int, optional
        Members of the bootstrap ensemble (default 5).
    """
    oracle, analytic = SplitFluxOracle(), AnalyticSurrogate()
    variants = rs.four_room_variants(n_sources, seed=seed)
    split = split_by_group([v.id.source for v in variants], seed=seed, fractions=_FRACTIONS)
    train = [v for v in variants if v.id.source in set(split.groups["train"])]
    test = [v for v in variants if v.id.source in set(split.groups["test"])]
    check_no_group_leakage({"train": [v.id for v in train], "test": [v.id for v in test]})

    plans = _plan_level(test, _fit_models(train, oracle, analytic, seed=seed, k=k), oracle)
    pred, scale, offset = _rescaled_rooms(train, test, analytic, oracle)
    rooms = _room_level(test, pred, oracle)
    for name, level in (("j7_sd_groups_raw.csv", plans), ("j7_sd_groups_rooms_raw.csv", rooms)):
        bd.write_breakdown_rows(
            out / name, level.ids, level.clusters, level.predictions, level.truth, level.labels
        )

    header = "# B7 breakdown against the closed form (not against simulations)\n\n"
    header += f"{n_sources} typed four-room synthetic source plans x 4 azimuths, split by "
    header += f"source (train {len(split.groups['train'])} / test {len(split.groups['test'])} "
    header += f"sources), seed {seed}. Reference: frozen `SplitFluxOracle`, a closed form: "
    header += "these errors say how well a surrogate reproduces that oracle, **not** daylight. "
    header += "Intervals resample whole source plans. Glazing is not represented (no openings, "
    header += "oracle ignores glazing): that breakdown needs the Swiss Dwellings run of "
    header += "`j7_sd_labels.py`.\n\n"
    (out / "j7_sd_groups.md").write_text(
        _summary(plans, rooms, header=header, seed=seed), encoding="utf-8"
    )

    params: dict[str, object] = {"n_sources": n_sources, "azimuths": 4}
    params |= {"fractions": _FRACTIONS, "ensemble_k": k, "dense_epochs": _EPOCHS}
    params |= {"room_affine": (scale, offset)}
    names = ("j7_sd_groups_raw.csv", "j7_sd_groups_rooms_raw.csv", "j7_sd_groups.md")
    run = repro.record(
        seed=seed, command=command, parameters=params, outputs=[out / n for n in names]
    )
    repro.write_record(out / "j7_sd_groups_manifest.json", run)
