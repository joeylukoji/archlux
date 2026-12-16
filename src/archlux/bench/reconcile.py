"""Reconcile the numbers of the paper with the raw files of ``results/``.

Every number the paper prints (benches B1 to B9) is recomputed here from the raw rows,
with its source file, its formula, its statistical unit and a verdict. Nothing is
corrected by hand: when the paper and the raw rows disagree, the raw rows win and the
verdict says so. When no raw row exists (a Markdown summary only, or no file at all),
the verdict says that too, instead of trusting the summary.

Mapping paper bench -> repository experiment:

==== =============================== ===========================================
B1   synthetic validity              ``j2_validity_raw.csv``
B2   orientation, 2 x 2 plan         ``j3_orientation.csv``
B3   surrogate gradient              ``j4_gradient.csv``
B4   conformal coverage              ``j5_coverage.csv``
B5   active learning, IFC export     ``j6_active.csv``, ``j6_ifc.csv``
B6   MSD idempotence and repair      ``j7_msd_idempotence.md``, ``j7_repair_raw.csv``
B7   surrogate vs Swiss Dwellings    ``j7_sd_labels.md``, ``j7_sd_per_room.md``
B8   HouseDiffusion plans            ``j8_{etoile,plausible,divers}_raw.csv``
B9   Frank-Wolfe by azimuth, timing  ``orientation/hd*.md`` (timing: no file)
6.1  per-room surrogate (PLAN 6.1)   ``p61_per_room_raw.csv``
6.3  surrogate vs trivial baselines ``p63_baselines_raw.csv``
6.4  coverage under selection        ``p64_selection_raw.csv``
6.6  active vs random acquisition    ``p66_active_raw.csv``
G2P  Graph2Plan, milestone-8 bench   ``lab/archlux_by_models/results/graph2plan_raw.csv``
J4   gradient on held-out plans      ``j4_reliability.csv``
J5   coverage before selection fix   ``j5_selection_raw.csv``
abl. Frank-Wolfe ablations           ``ablations_raw.csv``
lab  60 drawn plans                  ``lab/archlux_by_models/results/defects.json``
==== =============================== ===========================================
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import asdict
from pathlib import Path

from archlux.bench._reconcile_base import (  # split, re-exported
    SEED as SEED,
    Claim as Claim,
    Verdict as Verdict,
    _cluster as _cluster,
    _column as _column,
    _flags as _flags,
    _n as _n,
    _pct as _pct,
    _rows as _rows,
    _true as _true,
    _where as _where,
    _wilson as _wilson,
)
from archlux.bench._reconcile_corpus import (  # split, re-exported
    _b6_cases as _b6_cases,
    _b6_idempotence as _b6_idempotence,
    _b6_repair as _b6_repair,
    _b7 as _b7,
    _b8 as _b8,
    _b8_rows as _b8_rows,
    _b9 as _b9,
    _b9_rows as _b9_rows,
    _synthesis as _synthesis,
)
from archlux.bench._reconcile_paper import paper_claims
from archlux.bench._reconcile_phase6 import phase6_claims
from archlux.bench._reconcile_synthetic import (  # split, re-exported
    _b1 as _b1,
    _b2 as _b2,
    _b3 as _b3,
    _b4 as _b4,
    _b5 as _b5,
)

__all__ = ["Claim", "Verdict", "reconcile", "to_json", "to_markdown"]


def reconcile(root: Path | str = "results") -> tuple[Claim, ...]:
    """Recompute every reconciled number of the paper from ``root``.

    Parameters
    ----------
    root : Path or str, optional
        The ``results/`` directory.

    Returns
    -------
    tuple of Claim
        One claim per printed number, in bench order, phase 6 last.

    Raises
    ------
    FileNotFoundError
        A raw file this module reads is missing.
    """
    root = Path(root)
    parts: Iterable[list[Claim]] = (
        _b1(root),
        _b2(root),
        _b3(root),
        _b4(root),
        _b5(root),
        _b6_idempotence(root),
        _b6_repair(root),
        _b7(root),
        _b8(root),
        _b9(root),
        _synthesis(root),
        phase6_claims(root),
        paper_claims(root),
    )
    return tuple(claim for part in parts for claim in part)


def to_markdown(claims: Sequence[Claim]) -> str:
    """Render the claims as the table of ``results/RECONCILIATION.md``.

    Parameters
    ----------
    claims : Sequence[Claim]
        Output of :func:`reconcile`.

    Returns
    -------
    str
        One Markdown table, then the notes of every non-consistent claim.
    """
    head = [
        "| bench | quantity | paper | recomputed | verdict | unit | source |",
        "|---|---|---|---|---|---|---|",
    ]
    body = [
        f"| {c.bench} | {c.quantity} | {c.article} | {c.recomputed} | **{c.verdict}** | "
        f"{c.unit} | `{c.source}` |"
        for c in claims
    ]
    notes = [
        f"- **{c.bench}, {c.quantity}** ({c.verdict}; formula: {c.formula}). {c.note}"
        for c in claims
        if c.note
    ]
    return "\n".join([*head, *body, "", "## Notes", "", *notes, ""])


def to_json(claims: Sequence[Claim]) -> list[dict[str, str]]:
    """Plain dicts, for ``results/reconciliation.json``.

    Parameters
    ----------
    claims : Sequence[Claim]
        Output of :func:`reconcile`.

    Returns
    -------
    list of dict
        One dict per claim, the fields of :class:`Claim`.
    """
    return [asdict(c) for c in claims]
