"""Regenerate the figures of the French manuscript.

Each ``figNN_*.py`` script runs in its own process, so that no matplotlib state leaks
from one figure to the next. The PNG files are written to ``out/``.

Usage::

    python paper/figures/make_all.py              # every figure
    python paper/figures/make_all.py fig08 fig12  # only these ones

``fig13`` renders plans with Chromium and Node.js (see ``README.md``); skip it with an
explicit list when they are not installed.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def scripts(selected: list[str]) -> list[Path]:
    """The figure scripts to run, in figure order.

    Parameters
    ----------
    selected : list of str
        Prefixes of script names (``fig07``); empty for every script.

    Returns
    -------
    list of Path
        The matching scripts.
    """
    every = sorted(HERE.glob("fig[0-9][0-9]_*.py"))
    if not selected:
        return every
    return [path for path in every if any(path.stem.startswith(name) for name in selected)]


def main(argv: list[str]) -> int:
    """Run the selected scripts and report the failures.

    Parameters
    ----------
    argv : list of str
        Prefixes of the scripts to run; empty for every script.

    Returns
    -------
    int
        0 when every script succeeded, 1 otherwise.
    """
    failed = []
    for path in scripts(argv):
        start = time.perf_counter()
        result = subprocess.run([sys.executable, path.name], cwd=HERE, check=False)
        status = "ok" if result.returncode == 0 else f"FAILED ({result.returncode})"
        print(f"{path.stem:<32} {status:<12} {time.perf_counter() - start:6.1f} s")
        if result.returncode != 0:
            failed.append(path.stem)
    if failed:
        print("failed:", ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
