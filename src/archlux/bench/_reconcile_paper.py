"""Reconciliation of the other numbers the paper draft quotes (J4, J5, ablations, lab).

Split from :mod:`archlux.bench.reconcile`; import from there. These numbers appear in
``paper/OUTLINE.fr.md`` §1 (the evidence of each part of the title) and in the draft.
Each is recomputed from its raw rows; the verdict compares the printed numbers with the
recomputed ones (:func:`archlux.bench._reconcile_base._agree`), except where the
printed text mixes interval types (``ambiguous``).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from archlux.bench._reconcile_base import Claim, _claim, _cluster, _pct, _rows, _true

J4 = "j4_reliability.csv"
J5 = "j5_selection_raw.csv"
ABLATIONS = "ablations_raw.csv"
DEFECTS = Path("lab") / "archlux_by_models" / "results" / "defects.json"
"""The lab's 60 drawn plans, relative to the repository root (``results/``'s parent)."""

Row = dict[str, str]
"""One raw CSV row."""


def _j4(root: Path) -> list[Claim]:
    """J4: gradient against finite differences of the reference, held-out plans.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        Sign agreement and mean cosine over every held-out coordinate.
    """
    row = next(r for r in _rows(root / J4) if (r["plans"], r["grouping"]) == ("held_out", "all"))
    text = (
        f"{float(row['sign_agreement']):.2f} ; {float(row['mean_cosine']):.2f} "
        f"({row['n_points']} points, {row['n_coords']} coordinates)"
    )
    return [
        _claim(
            "J4",
            "held-out sign agreement and mean cosine",
            "0.93 ; 0.91",
            text,
            source=J4,
            formula="row plans=held_out, grouping=all",
            unit="perturbation point on held-out plans",
            note="against finite differences of the frozen closed-form oracle, not of a simulation",
        )
    ]


def _gain(after: float, before: float) -> float:
    """Relative change in percent, ``nan`` when undefined.

    Parameters
    ----------
    after, before : float
        Values.

    Returns
    -------
    float
        ``100 * (after / before - 1)``.
    """
    if not (np.isfinite(after) and np.isfinite(before)) or before == 0.0:
        return float("nan")
    return 100.0 * (after / before - 1.0)


def _valid_pairs(rows: Sequence[dict[str, str]]) -> tuple[list[tuple[Row, Row]], int, int]:
    """``fw_surrogate`` rows paired with their ``repair`` row by (source, init).

    Parameters
    ----------
    rows : Sequence[dict[str, str]]
        Rows of ``ablations_raw.csv``.

    Returns
    -------
    tuple
        ``(pairs where both are valid, valid fw rows, fw rows)``.
    """
    base = {(r["source"], r["init"]): r for r in rows if r["config"] == "repair"}
    fw = [r for r in rows if r["config"] == "fw_surrogate"]
    pairs = [(r, base[r["source"], r["init"]]) for r in fw]
    kept = [(r, b) for r, b in pairs if _true(r["valid"]) and _true(b["valid"])]
    return kept, sum(_true(r["valid"]) for r in fw), len(fw)


def _paired_gains(rows: Sequence[dict[str, str]]) -> tuple[np.ndarray, np.ndarray, int, int]:
    """Gains of ``fw_surrogate`` over ``repair``, paired by (source, init).

    Parameters
    ----------
    rows : Sequence[dict[str, str]]
        Rows of ``ablations_raw.csv``.

    Returns
    -------
    tuple
        ``(surrogate gains, reference gains, valid fw rows, fw rows)``, gains in percent
        on the pairs where both outputs are valid.
    """
    kept, valid, n = _valid_pairs(rows)
    surrogate = [_gain(float(r["surrogate"]), float(b["surrogate"])) for r, b in kept]
    reference = [_gain(float(r["reference"]), float(b["reference"])) for r, b in kept]
    return np.array(surrogate), np.array(reference), valid, n


def _ablations(root: Path) -> list[Claim]:
    """Frank-Wolfe on the surrogate against plain repair, ``ablations_raw.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        Validity, median paired gains and the share of predicted gains contradicted.
    """
    sg, rg, valid, n = _paired_gains(_rows(root / ABLATIONS))
    predicted = sg > 0.0
    contradicted = int((rg[predicted] <= 0.0).sum())
    share = _pct(contradicted, int(predicted.sum())) if predicted.any() else "no predicted gain"
    text = (
        f"{_pct(valid, n)}; median gain {np.nanmedian(sg):+.1f} % / "
        f"{np.nanmedian(rg):+.1f} %; predicted gain contradicted {share}"
    )
    return [
        _claim(
            "ablations",
            "fw_surrogate: valid, surrogate / reference gain",
            "270/270; +1.6 % / +0.7 %; contradicted 7.9 %",
            text,
            source=ABLATIONS,
            formula="config=fw_surrogate paired with config=repair by (source, init)",
            unit="case = plan x initialisation; 90 independent plans",
            verdict="ambiguous",
            note="validity and median gains match; the contradicted share does not: 7.9 % "
            "(21/267) counts, in memory, 6 predicted gains below 1e-4 %, numerical noise "
            "that the CSV's six decimals turn into ties, 3 of them 'contradicted'. Quote "
            "the share recomputed from the raw rows. The reference is the frozen "
            "closed-form oracle: a gain of the model, not a measured daylight gain",
        )
    ]


def _coverage(rows: Sequence[dict[str, str]], procedure: str) -> str:
    """Pooled coverage of one procedure with its cluster interval.

    Parameters
    ----------
    rows : Sequence[dict[str, str]]
        Rows of ``j5_selection_raw.csv``.
    procedure : str
        Procedure to keep.

    Returns
    -------
    str
        ``x.x % [low ; high]``, clusters = (repetition, source).
    """
    kept = [r for r in rows if r["procedure"] == procedure]
    ok = [_true(r["covered"]) for r in kept]
    groups = [f"{r['repetition']}/{r['source']}" for r in kept]
    return f"{100 * sum(ok) / len(ok):.1f} % {_cluster(ok, groups)}"


def _j5(root: Path) -> list[Claim]:
    """J5: coverage before and after selection, ``j5_selection_raw.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        Exchangeable and naively calibrated selected coverage.
    """
    rows = _rows(root / J5)
    unit = "test plan, clustered by (repetition, source plan): 1000 clusters"
    exchangeable = _claim(
        "J5",
        "coverage, exchangeable (passive)",
        "88.6 % [87.6 ; 89.5]",
        _coverage(rows, "passive"),
        source=J5,
        formula="covered over procedure=passive; cluster bootstrap",
        unit=unit,
    )
    selected = _claim(
        "J5",
        "coverage, selected (passive_on_selected)",
        "76.0 % [71.9 ; 80.0]",
        _coverage(rows, "passive_on_selected"),
        source=J5,
        formula="covered over procedure=passive_on_selected; cluster bootstrap",
        unit=unit,
        verdict="ambiguous",
        note="the printed interval is the one over the 10 repetitions (mean 76.0 %), while the "
        "exchangeable one is the cluster interval: quote both with the same interval",
    )
    return [exchangeable, selected]


def _lab(root: Path) -> list[Claim]:
    """The lab's 60 drawn plans: rooms under the minimum and certificates.

    Parameters
    ----------
    root : Path
        The ``results/`` directory; the lab file is read from its parent.

    Returns
    -------
    list of Claim
        Rooms under their minimum area before and after, plans certified.
    """
    plans = json.loads((root.parent / DEFECTS).read_text(encoding="utf-8"))
    before = sum(len(p["under_min_before"]) for p in plans)
    after = sum(len(p["under_min_after"]) for p in plans)
    certified = sum(bool(p["certified"]) for p in plans)
    return [
        _claim(
            "lab",
            "rooms under the minimum, before / after; certified",
            "67 ; 0 ; 60/60",
            f"{before} -> {after}; certified {certified}/{len(plans)}",
            source=DEFECTS.as_posix(),
            formula="under_min_before / under_min_after / certified over the plans",
            unit="drawn plan, 60 (rasterised, read back from pixels)",
            note="plans drawn for the lab with known defects, not generator outputs",
        )
    ]


def paper_claims(root: Path) -> list[Claim]:
    """The draft's numbers outside B1-B9 and the phase-6 studies.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        J4, ablations, J5 and the lab.
    """
    return [*_j4(root), *_ablations(root), *_j5(root), *_lab(root)]
