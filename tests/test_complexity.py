"""Cyclomatic complexity never regresses (PLAN.md phase 4, block 0).

A ratchet, the same shape as ``test_identifiers.py``'s ``MIGRATED`` list: ``MAX_VIOLATIONS``
records how many radon blocks (functions, methods and classes; today 32
functions/methods plus the class ``Loop``) exceed complexity 10 (radon rank D or worse starts at
21; rank C, used here, starts at 11 — PLAN.md's own threshold), and it only ever shrinks,
one block's commit at a time, until it reaches zero (phase 4's exit gate: ``radon cc src
-n C`` silent). It never grows: a new block above CC 10 fails this test immediately,
long before the whole phase is done.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

_radon_cc = pytest.importorskip("radon.complexity")
cc_rank = _radon_cc.cc_rank
cc_visit = _radon_cc.cc_visit

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "archlux"

MAX_VIOLATIONS = 0
"""33 at the start of phase 4 (2026-09-27); block 3 brought `deduce_grid`,
`deduce_order`, `freeze_contacts`, `_coupe_verticale` and `_coupe_horizontale` under
CC 10; block 4 brought `solve` and `_solve_with_area_cuts` under CC 10; block 5 brought
`frank_wolfe` under CC 10; block 9 brought `verify_infeasibility`, `rational_tiling`
and `verify_exactly` under CC 10; block 12 brought `Loop.run` under CC 10; block 13
brought `_ecrire_spf_minimal` and `pathologie.diagnose` under CC 10; block 14 brought
`_convert` under CC 10; the last 17 (`_consolidate`, `_repair_partition`,
`validate_gradient`, `diagnose`, `split_by_site`, `_opening_from_window`, `_stitch`,
`tiling_constraints`, `measure_coverage`, `overlap_constraints`, `extend_merges`,
`_cut_up`, `_detect_merges`, `minimum_area_shares`, `_interiors`, `_areas`,
`_compatible_sides`) were split on 2026-12-15, closing tech-debt D2. Zero is the gate:
never raise it."""


def _blocks() -> list[Any]:
    """Every function, method and class of ``src/archlux``.

    ``cc_visit`` already flattens methods to top-level entries alongside their class
    (the class itself gets its own aggregate complexity): do not also walk
    ``Class.methods``, or every method is counted twice.
    """
    found: list[Any] = []
    for path in SRC.rglob("*.py"):
        found.extend(cc_visit(path.read_text(encoding="utf-8")))
    return found


def test_no_new_function_above_complexity_ten() -> None:
    violations = [b for b in _blocks() if cc_rank(b.complexity) > "B"]
    assert len(violations) <= MAX_VIOLATIONS, (
        f"{len(violations)} blocks above CC 10, expected at most {MAX_VIOLATIONS}: "
        + ", ".join(sorted(f"{v.name} ({v.complexity})" for v in violations))
    )
    assert len(violations) == MAX_VIOLATIONS, (
        f"complexity improved: lower MAX_VIOLATIONS to {len(violations)}"
    )
