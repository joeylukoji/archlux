"""Render the paper draft from a template whose numbers all come from ``results/``.

PLAN.md 9.2: no number of the paper is copied by hand. The template
(``paper/draft/PAPER.template.md``) names each number by its reconciled claim, and
:func:`render` replaces the name with the value :mod:`archlux.bench.reconcile`
recomputes from the raw rows. Two placeholders exist:

- ``{{claim:BENCH|quantity}}``: the recomputed value of one claim. A claim without raw
  rows (``cannot_verify``) has no value to quote and is refused.
- ``{{table:BENCH}}``: every claim of one bench, as a Markdown table with its unit,
  source file and verdict.

:func:`hand_typed_numbers` finds the decimals, percentages and counts (``39/40``) a
template would print outside a placeholder; the test of the committed draft requires
none. Numbers in backticks are parameters (``min_width = 0.50``) or identifiers (study
``6.3``), not results, and are allowed, as are section numbers (``§7.1``, ``### 7.1``).
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from archlux.bench._reconcile_base import Claim
from archlux.errors import InvariantViolation

__all__ = ["hand_typed_numbers", "render"]

_PLACEHOLDER = re.compile(r"\{\{(.*?)\}\}")
_CODE = re.compile(r"`[^`]*`")
_HEADING = re.compile(r"^#+ [\d.]+", re.MULTILINE)
_HAND_TYPED = re.compile(r"(?<![§\d.])\d+\.\d+|\d+(?:\.\d+)?\s?%|(?<![\w/])\d+/\d+")


def _claim(spec: str, claims: dict[tuple[str, str], Claim]) -> str:
    """Recomputed value of the claim named ``BENCH|quantity``.

    Parameters
    ----------
    spec : str
        Bench and quantity, separated by ``|``.
    claims : dict
        Claims keyed by ``(bench, quantity)``.

    Returns
    -------
    str
        The recomputed value.

    Raises
    ------
    InvariantViolation
        Unknown claim, or a claim with no raw rows.
    """
    bench, _, quantity = spec.partition("|")
    claim = claims.get((bench, quantity))
    if claim is None:
        raise InvariantViolation((f"no reconciled claim {spec!r}",))
    if claim.verdict == "cannot_verify":
        raise InvariantViolation((f"claim {spec!r} has no raw rows to quote",))
    return claim.recomputed


def _table(bench: str, claims: Sequence[Claim]) -> str:
    """Markdown table of the claims of one bench.

    Parameters
    ----------
    bench : str
        Bench label (``"B1"``, ``"6.5"``, ...).
    claims : Sequence[Claim]
        Every claim.

    Returns
    -------
    str
        Header and one row per claim of ``bench``.

    Raises
    ------
    InvariantViolation
        The bench has no claim.
    """
    rows = [c for c in claims if c.bench == bench]
    if not rows:
        raise InvariantViolation((f"no reconciled claim for bench {bench!r}",))
    lines = ["| quantity | value | unit | source | verdict |", "|---|---|---|---|---|"]
    lines += [
        f"| {c.quantity} | {c.recomputed} | {c.unit} | `{c.source}` | {c.verdict} |" for c in rows
    ]
    return "\n".join(lines)


def render(template: str, claims: Sequence[Claim]) -> str:
    """Replace every placeholder of ``template`` with values recomputed from raw rows.

    Parameters
    ----------
    template : str
        Markdown with ``{{claim:BENCH|quantity}}`` and ``{{table:BENCH}}`` placeholders.
    claims : Sequence[Claim]
        Output of :func:`archlux.bench.reconcile.reconcile`.

    Returns
    -------
    str
        The rendered Markdown.

    Raises
    ------
    InvariantViolation
        A placeholder is malformed, names an unknown claim or bench, or quotes a claim
        without raw rows.
    """
    by_key = {(c.bench, c.quantity): c for c in claims}

    def fill(match: re.Match[str]) -> str:
        kind, _, spec = match.group(1).partition(":")
        if kind == "claim":
            return _claim(spec, by_key)
        if kind == "table":
            return _table(spec, claims)
        raise InvariantViolation((f"unknown placeholder {match.group(0)!r}",))

    return _PLACEHOLDER.sub(fill, template)


def hand_typed_numbers(template: str) -> list[str]:
    """Decimals, percentages and counts ``k/n`` printed outside placeholders and code spans.

    Parameters
    ----------
    template : str
        Markdown template.

    Returns
    -------
    list of str
        Each offending number, in order (empty when the template types none). Heading
        numbers, section references and code spans are skipped.
    """
    prose = _HEADING.sub("", _CODE.sub("", _PLACEHOLDER.sub("", template)))
    return _HAND_TYPED.findall(prose)
