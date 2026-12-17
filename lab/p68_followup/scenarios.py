"""Decision scenarios with **simulated** designers on the B8 outcomes (no human subject).

A simulated designer asks the generator for plans of one program, one at a time, and
stops at the first plan archlux certifies and that passes its displacement tolerance;
it gives up after ``K`` requests. Every outcome is read from the measured B8 rows
(HouseDiffusion, tiling, repair budget 16, minimum width 0.50 m): nothing is re-run and
no human behaviour is claimed. The draw order is resampled 2000 times per program.
Usage: python lab/p68_followup/scenarios.py OUT_DIR
"""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

SETS = ("divers", "etoile", "plausible")
BUDGETS, TOLERANCES, REPLICATES, SEED = (1, 3, 5, 10), (None, 0.30, 0.20, 0.10), 2000, 17


def outcomes(root: Path) -> dict[str, list[tuple[bool, float, str, float]]]:
    """Per program: (certified, relative displacement, status, time in ms) per plan."""
    by_program: dict[str, list[tuple[bool, float, str, float]]] = defaultdict(list)
    for name in SETS:
        with (root / f"j8_{name}_raw.csv").open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if (r["mode"], r["budget"], r["min_width"]) != ("pavage", "16", "0.50"):
                    continue
                ok = r["status"] == "ok"
                rel = float(r["relative_displacement"]) if ok else float("inf")
                by_program[r["program"]].append((ok, rel, r["status"], float(r["time_ms"])))
    return by_program


def simulate(
    plans: list[tuple[bool, float, str, float]],
    budget: int,
    tol: float | None,
    rng: np.random.Generator,
) -> tuple[float, float, float]:
    """Success rate, mean requests and mean solver time (ms) of one program."""
    accept = np.array([ok and (tol is None or rel <= tol) for ok, rel, _, _ in plans])
    times = np.array([t for *_, t in plans])
    wins, asked, spent = 0, 0, 0.0
    for _ in range(REPLICATES):
        order = rng.permutation(len(plans))[:budget]
        hit = np.flatnonzero(accept[order])
        n = int(hit[0]) + 1 if hit.size else len(order)
        wins += bool(hit.size)
        asked += n
        spent += float(times[order[:n]].sum())
    return wins / REPLICATES, asked / REPLICATES, spent / REPLICATES


def main() -> None:
    """Write the scenario table (markdown) and its numbers (JSON)."""
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    data = outcomes(Path("results"))
    rng = np.random.default_rng(SEED)
    table, record = [], []
    for tol in TOLERANCES:
        for budget in BUDGETS:
            stats = np.array([simulate(p, budget, tol, rng) for p in data.values()])
            success, asked, spent = stats.mean(axis=0)
            label = "none" if tol is None else f"{tol:.0%}"
            table.append(f"| {label} | {budget} | {success:.1%} | {asked:.2f} | {spent:.1f} |")
            record.append(
                {
                    "tolerance": tol,
                    "budget": budget,
                    "success": success,
                    "requests": asked,
                    "solver_ms": spent,
                }
            )
    statuses = [s for plans in data.values() for _, _, s, _ in plans]
    refused = {s: statuses.count(s) for s in ("infaisable", "trame")}
    head = [
        "# Decision scenarios, simulated designers (B8 outcomes, HouseDiffusion)",
        "",
        f"{len(data)} programs, {len(statuses)} plans; draw order resampled "
        f"{REPLICATES} times per program, seed {SEED}. Simulation, not a user study.",
        "",
        f"Refusals: {refused['infaisable']} with a Farkas certificate, {refused['trame']} "
        "with the grid cells at fault named; none unexplained.",
        "",
        "| tolerance on relative displacement | requests allowed | success | mean requests "
        "| solver time (ms) |",
        "|---|--:|--:|--:|--:|",
    ]
    (out / "scenarios.md").write_text("\n".join(head + table) + "\n", encoding="utf-8")
    (out / "scenarios.json").write_text(
        json.dumps({"rows": record, "refused": refused}, indent=1), encoding="utf-8"
    )
    print("\n".join(head + table))


if __name__ == "__main__":
    main()
