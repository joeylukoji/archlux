"""Check line and branch coverage separately (PLAN.md phase 4 exit gate).

``fail_under`` in ``pyproject.toml`` measures the combined line+branch figure only; the
gate asks for lines >= 95 % and branches >= 90 %, each on its own. Run after
``pytest --cov``: ``python scripts/check_coverage.py``. Exits 1 when either is short.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

LINES = 95.0
"""Minimum share of lines executed, in percent."""

BRANCHES = 90.0
"""Minimum share of branch outcomes taken, in percent."""


def main() -> int:
    """Read the coverage data of the last run and compare it with the two gates.

    Returns
    -------
    int
        0 when both gates are met, 1 otherwise.
    """
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "coverage.json"
        subprocess.run([sys.executable, "-m", "coverage", "json", "-q", "-o", str(out)], check=True)
        totals = json.loads(out.read_text(encoding="utf-8"))["totals"]
    lines = 100.0 * totals["covered_lines"] / totals["num_statements"]
    branches = 100.0 * totals["covered_branches"] / max(totals["num_branches"], 1)
    print(f"lines {lines:.2f} % (gate {LINES}), branches {branches:.2f} % (gate {BRANCHES})")
    return 0 if lines >= LINES and branches >= BRANCHES else 1


if __name__ == "__main__":
    sys.exit(main())
