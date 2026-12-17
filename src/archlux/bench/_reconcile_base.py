"""Shared pieces of the reconciliation: the claim record and the row readers.

Split from :mod:`archlux.bench.reconcile` (tech-debt D1); import from there.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np

from archlux.bench.stats import cluster_bootstrap_proportion
from archlux.export.wilson import wilson_interval

Verdict = Literal["consistent", "article_wrong", "ambiguous", "cannot_verify"]
"""``consistent``: the raw rows give the printed number. ``article_wrong``: they give
another one. ``ambiguous``: the number is right but its wording or denominator misleads.
``cannot_verify``: no raw row backs it (summary file only, or nothing)."""


SEED = 17
"""Seed of every cluster bootstrap below."""

_NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?")


@dataclass(frozen=True, slots=True)
class Claim:
    """One number of the paper, set against the raw rows.

    Attributes
    ----------
    bench : str
        ``"B1"`` to ``"B9"``, ``"synthesis"``, a phase-6 study (``"6.1"``, ...) or
        ``"Graph2Plan"``.
    quantity : str
        What is counted or measured.
    article : str
        The value as printed in the paper.
    recomputed : str
        The value recomputed from ``source``.
    source : str
        File of ``results/`` the value is recomputed from.
    formula : str
        How it is recomputed.
    unit : str
        Statistical unit of the count, and how many independent units it has.
    verdict : Verdict
        See :data:`Verdict`.
    note : str
        Why, when the verdict is not ``consistent``; caveats otherwise.
    """

    bench: str
    quantity: str
    article: str
    recomputed: str
    source: str
    formula: str
    unit: str
    verdict: Verdict
    note: str = ""


def _rows(path: Path) -> list[dict[str, str]]:
    """Read a raw CSV as a list of dicts.

    Parameters
    ----------
    path : Path
        CSV file with a header line.

    Returns
    -------
    list of dict
        One dict per row.
    """
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _pct(k: int, n: int) -> str:
    """``k/n (x.x %)``.

    Parameters
    ----------
    k : int
        Successes.
    n : int
        Total, positive.

    Returns
    -------
    str
        The formatted count.
    """
    return f"{k}/{n} ({100 * k / n:.1f} %)"


def _wilson(k: int, n: int) -> str:
    """Wilson 95 % interval in percent.

    Parameters
    ----------
    k : int
        Successes.
    n : int
        Total, positive.

    Returns
    -------
    str
        ``[low ; high]``.
    """
    low, high = wilson_interval(k, n)
    return f"[{100 * low:.1f} ; {100 * high:.1f}]"


def _cluster(ok: Sequence[bool], groups: Sequence[str]) -> str:
    """Cluster-bootstrap 95 % interval in percent.

    Parameters
    ----------
    ok : Sequence[bool]
        One outcome per row.
    groups : Sequence[str]
        Cluster of each row.

    Returns
    -------
    str
        ``[low ; high]``.
    """
    ci = cluster_bootstrap_proportion(ok, groups, seed=SEED)
    return f"[{100 * ci.low:.1f} ; {100 * ci.high:.1f}]"


def _true(value: str) -> bool:
    """Parse a ``True``/``False`` CSV cell.

    Parameters
    ----------
    value : str
        Cell content.

    Returns
    -------
    bool
        ``value == "True"``.
    """
    return value == "True"


def _column(rows: Sequence[dict[str, str]], key: str) -> np.ndarray:
    """Extract one column as a string array.

    Parameters
    ----------
    rows : Sequence[dict[str, str]]
        Raw rows.
    key : str
        Column name.

    Returns
    -------
    numpy.ndarray
        ``rows[i][key]`` for every row.
    """
    return np.array([r[key] for r in rows], dtype=str)


def _flags(rows: Sequence[dict[str, str]], key: str) -> np.ndarray:
    """Extract one ``True``/``False`` column as a boolean array.

    Parameters
    ----------
    rows : Sequence[dict[str, str]]
        Raw rows.
    key : str
        Column name.

    Returns
    -------
    numpy.ndarray
        ``rows[i][key] == "True"`` for every row.
    """
    flags: np.ndarray = _column(rows, key) == "True"
    return flags


def _n(rows: Sequence[dict[str, str]], key: str) -> int:
    """Count the rows where a ``True``/``False`` column is ``True``.

    Parameters
    ----------
    rows : Sequence[dict[str, str]]
        Raw rows.
    key : str
        Column name.

    Returns
    -------
    int
        Number of ``True`` cells.
    """
    return int(_flags(rows, key).sum())


def _where(rows: Sequence[dict[str, str]], **equal: str) -> list[dict[str, str]]:
    """Keep the rows whose columns equal the given values.

    Parameters
    ----------
    rows : Sequence[dict[str, str]]
        Raw rows.
    **equal : str
        ``column=value`` filters, all required.

    Returns
    -------
    list of dict
        The matching rows, in order.
    """
    return [r for r in rows if all(r[k] == v for k, v in equal.items())]


def _agree(article: str, recomputed: str) -> Verdict:
    """``consistent`` when the numbers of ``article`` appear, in order, in ``recomputed``.

    The order matters: two values swapped between the printed and the recomputed text
    (a model's rho given to another) are ``article_wrong``.

    Parameters
    ----------
    article : str
        Printed value.
    recomputed : str
        Value recomputed from the raw rows.

    Returns
    -------
    Verdict
        ``consistent`` or ``article_wrong``.
    """
    found = iter(_NUMBER.findall(recomputed))
    ok = all(number in found for number in _NUMBER.findall(article))
    return "consistent" if ok else "article_wrong"


def _claim(
    bench: str,
    quantity: str,
    article: str,
    recomputed: str,
    *,
    source: str,
    formula: str,
    unit: str,
    note: str = "",
    verdict: Verdict | None = None,
) -> Claim:
    """Build a claim, its verdict from :func:`_agree` unless one is given.

    Parameters
    ----------
    bench, quantity, article, recomputed, source, formula, unit, note : str
        See :class:`Claim`.
    verdict : Verdict or None, optional
        ``ambiguous`` or ``cannot_verify``, which no comparison of numbers can decide;
        ``None`` (default) compares ``article`` with ``recomputed``.

    Returns
    -------
    Claim
        The claim.
    """
    decided = _agree(article, recomputed) if verdict is None else verdict
    return Claim(bench, quantity, article, recomputed, source, formula, unit, decided, note)
