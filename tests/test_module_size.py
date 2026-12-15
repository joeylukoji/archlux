"""No module of ``src/archlux`` grows past 400 lines of code (PLAN.md phase 4 exit gate).

``docs/plans/tech-debt.md`` (D1) left one question open before any split: does the
400-line rule count docstrings? It does not. The rule is about how much logic a reader
must hold in one file; the numpydoc ``Parameters``/``Returns`` sections that the
documentation convention (``ARCHITECTURE.md`` §7) asks for would otherwise push every
well-documented module over the limit and reward terse docs. So a *code line* here is a
non-blank line that is neither a comment nor part of a docstring (module, class,
function or attribute docstring).

A ratchet, like ``test_complexity.py``: ``MAX_OVER`` only ever shrinks.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "archlux"

LIMIT = 400
"""Code lines allowed per module."""

MAX_OVER = 0
"""Six modules were above ``LIMIT`` on 2026-12-15 (``certify/validation.py``,
``bench/reconcile.py``, ``data/loaders.py``, ``solve/frank_wolfe.py``, ``api.py``,
``io/json_io.py``); all six were split the same day. Zero is the gate: never raise it."""


def _is_string_statement(node: ast.stmt) -> bool:
    """Whether ``node`` is a bare string literal (a docstring)."""
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _docstring_lines(tree: ast.Module) -> set[int]:
    """Line numbers covered by docstrings, attribute docstrings included."""
    lines: set[int] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(body, list):
            continue
        for statement in body:
            if isinstance(statement, ast.stmt) and _is_string_statement(statement):
                end = statement.end_lineno or statement.lineno
                lines.update(range(statement.lineno, end + 1))
    return lines


def code_lines(source: str) -> int:
    """Count the non-blank, non-comment, non-docstring lines of ``source``.

    Parameters
    ----------
    source
        Python source code.

    Returns
    -------
    int
        Number of code lines.
    """
    docstrings = _docstring_lines(ast.parse(source))
    count = 0
    for number, line in enumerate(source.splitlines(), start=1):
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and number not in docstrings:
            count += 1
    return count


def test_code_lines_ignores_docstrings_and_comments() -> None:
    source = '"""Module."""\n\n# comment\ndef f():\n    """Doc\n    more."""\n    return 1\n'
    assert code_lines(source) == 2


def test_no_new_module_over_the_limit() -> None:
    over = sorted(
        (path.relative_to(SRC).as_posix(), n)
        for path in SRC.rglob("*.py")
        if (n := code_lines(path.read_text(encoding="utf-8"))) > LIMIT
    )
    assert len(over) <= MAX_OVER, f"{len(over)} modules over {LIMIT} code lines: {over}"
    assert len(over) == MAX_OVER, f"module size improved: lower MAX_OVER to {len(over)}"
