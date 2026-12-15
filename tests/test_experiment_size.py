"""No experiment script grows past 50 lines (``ARCHITECTURE.md`` §11, tech-debt D3).

A script in ``experiments/`` longer than 50 lines signals a function missing from the
library. The count is raw lines (``wc -l``), docstring included, as the rule was
written. A ratchet: the scripts still over the limit are named in ``KNOWN_OVER``, which
only ever shrinks. A new script over the limit fails; a known one brought under it must
leave the list.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 50

KNOWN_OVER = frozenset(
    {
        "j7_msd_idempotence.py",
        "j7_msd_repair.py",
        "j7_msd_summary.py",
        "j7_sd_labels.py",
        "j7_sd_per_room.py",
        "j8_summary.py",
        "j8_visuals.py",
        "j9_inputs.py",
        "j9_orientation.py",
        "j9_review.py",
    }
)
"""Scripts over the limit on 2026-12-15. They read a corpus that is not redistributed
(MSD, Swiss Dwellings, generated plans) or rebuild tables from its raw rows: their move
into the library must be checked byte for byte against that data (tech-debt D3)."""


def _over() -> set[str]:
    scripts = (ROOT / "experiments").glob("*.py")
    return {p.name for p in scripts if len(p.read_text(encoding="utf-8").splitlines()) > LIMIT}


def test_no_new_experiment_script_exceeds_the_limit() -> None:
    new = sorted(_over() - KNOWN_OVER)
    assert not new, f"experiment scripts over {LIMIT} lines: {new} (move code into archlux)"


def test_the_known_list_only_shrinks() -> None:
    fixed = sorted(KNOWN_OVER - _over())
    assert not fixed, f"now within {LIMIT} lines, remove from KNOWN_OVER: {fixed}"
