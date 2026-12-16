"""PLAN.md 6.3 end to end: read Swiss Dwellings, fit, test, write the three files.

Frozen preregistration: ``docs/preregistration/6.3-surrogate-vs-baselines.md``. The
pieces live in :mod:`archlux.bench.p63_study`; this module chains them with the frozen
seeds and writes ``p63_baselines.md``, ``p63_baselines_raw.csv`` and
``p63_baselines_manifest.json``.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from archlux.bench import repro
from archlux.bench.p63_study import (
    MIN_TEST_ROOMS,
    MODELS,
    SEED,
    Prediction,
    RoomTable,
    build_table,
    cluster_bootstrap,
    fit_and_predict,
    score,
    split_table,
)
from archlux.bench.stats import Interval, nadeau_bengio
from archlux.data.loaders import DEFAULT_SUN_COLUMN, load_sd_labels
from archlux.data.sd_rooms import SDApartment, load_sd_rooms
from archlux.light.room_model import PerceptronConfig, fit_room_perceptron
from archlux.seeds import derive

__all__ = ["DEVIATIONS", "P63Result", "repeated_gains", "run_p63"]

SURROGATE, AREA = MODELS[3], MODELS[1]
"""The criterion compares these two."""

DEVIATIONS = (
    "Rooms are read from Swiss Dwellings `geometries.csv` directly "
    "(`archlux.data.sd_rooms.load_sd_rooms`), not through the MSD join of B7b: the room "
    "population is larger and differs from B7b, so rho(area) need not equal 0.572.",
    "Each room is one rectangle centred on its straightened bounding box, with the box's "
    "aspect ratio and the polygon's exact area: floor area is exact, L-shapes are not.",
    "Each window is a full-width opening on its own long axis; sill and head heights are "
    "the `Opening` defaults (1.00 m, 2.15 m): Swiss Dwellings heights are not read.",
    "The loader reads every apartment, then the site split is capped by whole sites to the "
    "preregistered test count and the B7b proportions (`cap_splits`); the outcome rule is "
    "the preregistered one, the order of reading is not streamed.",
    "The analytic baseline is the frozen `SplitFluxOracle` per room, affinely rescaled on "
    "the train rooms, as the analytic surrogate was in B7b.",
    "The calibration sites are drawn and capped but not used: this preregistration has no "
    "conformal step. Hyperparameters are the library defaults, fixed before the run.",
)
"""Deviations known before the run; data-dependent ones are added by :func:`run_p63`."""


@dataclass(frozen=True, slots=True)
class P63Result:
    """Outcome of the 6.3 run.

    Attributes
    ----------
    success : bool
        ρ(surrogate) > ρ(area) with disjoint 95 % cluster intervals.
    intervals : dict
        Model or difference -> metric -> Interval.
    sizes : dict of str to int
        Apartments, sites and rooms per split.
    nadeau_bengio : tuple of float
        ``(t, p)`` on the repeated splits.
    gains : tuple of float
        ρ(surrogate) − ρ(area) per repeated split.
    """

    success: bool
    intervals: dict[str, dict[str, Interval]]
    sizes: dict[str, int]
    nadeau_bengio: tuple[float, float]
    gains: tuple[float, ...]


def repeated_gains(
    apartments: list[SDApartment],
    table: RoomTable,
    *,
    n_repeats: int,
    config: PerceptronConfig | None = None,
) -> tuple[list[float], float, float]:
    """ρ(perceptron) − ρ(area) on ``n_repeats`` site splits ``derive(17, "6.3/split/<k>")``.

    Parameters
    ----------
    apartments : list of SDApartment
        Labelled apartments.
    table : RoomTable
        Their rooms.
    n_repeats : int
        Number of splits (10 preregistered).
    config : PerceptronConfig or None, optional
        Perceptron hyperparameters.

    Returns
    -------
    tuple
        ``(gains, mean train rooms, mean test rooms)``.
    """
    gains, n_train, n_test = [], [], []
    for k in range(n_repeats):
        train, _, test = split_table(apartments, table, seed=derive(SEED, f"6.3/split/{k}"))
        model = fit_room_perceptron(
            train.features,
            train.target,
            seed=derive(SEED, "6.3/model/perceptron"),
            config=config,
        )
        slope, intercept = np.polyfit(train.area, train.target, 1)
        rho = score(model.predict(test.features), test.target)["rho"]
        gains.append(rho - score(slope * test.area + intercept, test.target)["rho"])
        n_train.append(len(train))
        n_test.append(len(test))
    return gains, float(np.mean(n_train)), float(np.mean(n_test))


def _write_raw(path: Path, test: RoomTable, predictions: dict[str, Prediction]) -> None:
    """One row per test room and model.

    Target and prediction are written with ``repr`` (exact round trip): rounded values
    tie, and the ranks recomputed from the file would then differ from the report's
    (the analytic baseline's predictions span about 1e-5).

    Parameters
    ----------
    path
        CSV file.
    test
        Test rooms.
    predictions
        Model -> predictions.
    """
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["model", "apartment", "site", "room", "area", "target", "prediction"])
        for name, prediction in predictions.items():
            for i in range(len(test)):
                writer.writerow(
                    [
                        name,
                        test.apartment[i],
                        test.site[i],
                        test.room[i],
                        f"{test.area[i]:.4f}",
                        repr(float(test.target[i])),
                        repr(float(prediction.mean[i])),
                    ]
                )


def _cell(interval: Interval, signed: bool = False) -> str:
    """``value [low; high]``, or an em dash when undefined.

    Parameters
    ----------
    interval
        Point and bounds.
    signed
        Print a sign.

    Returns
    -------
    str
        The table cell.
    """
    if math.isnan(interval.value):
        return "—"
    f = "{:+.3f}" if signed else "{:.3f}"
    return f"{f.format(interval.value)} [{f.format(interval.low)}; {f.format(interval.high)}]"


def _sigma_line(prediction: Prediction, target: np.ndarray) -> str:
    """Summarise the ensemble spread: does it vary, and does it follow the error.

    Parameters
    ----------
    prediction
        Ensemble prediction with its sigma.
    target
        Test labels.

    Returns
    -------
    str
        One sentence.
    """
    sigma = prediction.sigma if prediction.sigma is not None else np.zeros_like(target)
    p10, p50, p90 = np.percentile(sigma, [10, 50, 90])
    follow = score(sigma, np.abs(target - prediction.mean))["rho"]
    return (
        f"Ensemble sigma per room: median {p50:.3f}, 10th-90th percentiles "
        f"{p10:.3f}-{p90:.3f}; Spearman(sigma, |error|) = {follow:+.3f} (reported, not part "
        "of the criterion)."
    )


def _page(
    result: P63Result,
    provenance: str,
    sigma_line: str,
    deviations: list[str],
) -> str:
    """Markdown report.

    Parameters
    ----------
    result
        Outcome.
    provenance
        Data provenance paragraph.
    sigma_line
        Ensemble spread sentence.
    deviations
        Deviation bullets.

    Returns
    -------
    str
        The page.
    """
    s, b = result.intervals, result.sizes
    rows = [
        f"| {name} | {_cell(s[name]['rho'], True)} | {_cell(s[name]['mae'])} | "
        f"{_cell(s[name]['r2'], True)} |"
        for name in s
    ]
    t, p = result.nadeau_bengio
    gains = ", ".join(f"{g:+.3f}" for g in result.gains)
    verdict = "**met**" if result.success else "**not met**"
    return "\n".join(
        [
            "# 6.3: per-room surrogate with openings against trivial baselines\n",
            "Preregistration: `docs/preregistration/6.3-surrogate-vs-baselines.md` (frozen). "
            f"Target `{DEFAULT_SUN_COLUMN}` per room (an irradiance at one instant, not an "
            'sDA). Split by site, seed `derive(17, "6.3/split")`.\n',
            f"## Data\n\n{provenance}\n",
            f"Apartments / sites / rooms: train {b['train_apartments']} / {b['train_sites']} / "
            f"{b['train_rooms']}, test {b['test_apartments']} / {b['test_sites']} / "
            f"{b['test_rooms']} (preregistered: at least {MIN_TEST_ROOMS} test rooms; "
            f"shortfall {max(MIN_TEST_ROOMS - b['test_rooms'], 0)}).\n",
            "## Test sites (95 % cluster bootstrap by site, 2,000 resamples unless stated)\n",
            "| model | Spearman rho | MAE | R2 |",
            "|---|--:|--:|--:|",
            *rows,
            "",
            sigma_line + "\n",
            f"Nadeau-Bengio on {len(result.gains)} repeated site splits, "
            f"rho(perceptron) - rho(area): gains {gains}; t = {t:+.2f}, p = {p:.3g} "
            "(two-sided).\n",
            f"## Verdict\n\nSuccess criterion (rho(surrogate) > rho(area alone), disjoint 95 % "
            f"cluster intervals): {verdict}. rho(perceptron with openings) = "
            f"{_cell(s[SURROGATE]['rho'], True)}, rho(floor area alone) = "
            f"{_cell(s[AREA]['rho'], True)}.\n",
            "## Deviations from the preregistration\n",
            *(f"- {d}" for d in deviations),
            "",
        ]
    )


def _sizes(train: RoomTable, test: RoomTable) -> dict[str, int]:
    """Apartment, site and room counts.

    Parameters
    ----------
    train, test
        Splits.

    Returns
    -------
    dict of str to int
        Counts keyed ``<split>_<unit>``.
    """
    out = {}
    for name, part in (("train", train), ("test", test)):
        out[f"{name}_apartments"] = len(set(part.apartment.tolist()))
        out[f"{name}_sites"] = len(set(part.site.tolist()))
        out[f"{name}_rooms"] = len(part)
    return out


def run_p63(
    sd_path: Path,
    out: Path,
    *,
    command: str,
    n_bootstrap: int = 2000,
    n_repeats: int = 10,
    config: PerceptronConfig | None = None,
    provenance: str = "",
) -> P63Result:
    """Run 6.3 and write its three files into ``out``.

    Parameters
    ----------
    sd_path : Path
        ``swiss-dwellings-v3.0.0.zip`` (``geometries.csv`` and ``simulations.csv``).
    out : Path
        Output directory.
    command : str
        Command line recorded in the manifest.
    n_bootstrap : int, optional
        Cluster bootstrap resamples (2,000 preregistered).
    n_repeats : int, optional
        Repeated splits for Nadeau-Bengio (10 preregistered).
    config : PerceptronConfig or None, optional
        Perceptron hyperparameters.
    provenance : str, optional
        Data provenance paragraph (record id, file, checksums).

    Returns
    -------
    P63Result
        The outcome, also written to ``out``.
    """
    labels = load_sd_labels(sd_path)
    apartments = [a for a in load_sd_rooms(sd_path) if any((a.id, r) in labels for r in a.area_ids)]
    table = build_table(apartments, labels)
    train, _, test = split_table(apartments, table, seed=derive(SEED, "6.3/split"))
    predictions = fit_and_predict(train, test, seed=SEED, config=config)
    intervals = cluster_bootstrap(
        {name: p.mean for name, p in predictions.items()},
        test.target,
        test.site,
        n=n_bootstrap,
        seed=derive(SEED, "6.3/bootstrap"),
        differences=[(SURROGATE, AREA), (MODELS[4], AREA)],
    )
    gains, n_train, n_test = repeated_gains(apartments, table, n_repeats=n_repeats, config=config)
    rho_s, rho_a = intervals[SURROGATE]["rho"], intervals[AREA]["rho"]
    result = P63Result(
        success=rho_s.value > rho_a.value and rho_s.low > rho_a.high,
        intervals=intervals,
        sizes=_sizes(train, test),
        nadeau_bengio=nadeau_bengio(gains, n_train=round(n_train), n_test=round(n_test)),
        gains=tuple(gains),
    )
    deviations = list(DEVIATIONS)
    if len(test) < MIN_TEST_ROOMS:
        deviations.append(f"Test shortfall: {len(test)} rooms < {MIN_TEST_ROOMS} preregistered.")
    if n_bootstrap != 2000 or n_repeats != 10:
        deviations.append(f"{n_bootstrap} resamples and {n_repeats} repeated splits.")
    out.mkdir(parents=True, exist_ok=True)
    page, raw = out / "p63_baselines.md", out / "p63_baselines_raw.csv"
    _write_raw(raw, test, predictions)
    sigma_line = _sigma_line(predictions[MODELS[4]], test.target)
    page.write_text(_page(result, provenance, sigma_line, deviations), encoding="utf-8")
    parameters = {"n_bootstrap": n_bootstrap, "n_repeats": n_repeats, "sizes": result.sizes}
    record = repro.record(
        seed=SEED,
        command=command,
        parameters=parameters,
        restricted=[sd_path],
        outputs=[page, raw],
    )
    repro.write_record(out / "p63_baselines_manifest.json", record)
    return result
