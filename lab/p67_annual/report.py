"""Summary tables of the P67 study, from the validation and optimisation outputs.

Usage: python lab/p67_annual/report.py RESULTS_DIR
"""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

NAMES = ("split_flux", "facade", "facade_cal", "learned", "hybrid")


def validation_table(root: Path) -> list[str]:
    """Ranking and calibration of every predictor, per climate."""
    s = json.loads((root / "validation" / "summary.json").read_text())
    lit = json.loads((root / "validation" / "lit_only.json").read_text())
    lines = [
        "| Climate | " + " | ".join(NAMES) + " | facade, lit rooms | split_flux, lit rooms |"
        " learned MAE | conformal coverage (90 %) | half-width |",
        "|---" * (len(NAMES) + 6) + "|",
    ]
    for c in ("Chicago", "Miami", "Phoenix", "San Francisco"):
        d = s[c]
        cells = [f"{d[n + '_within_sda']:.3f}" for n in NAMES]
        cells += [f"{lit[c]['facade']:.3f}", f"{lit[c]['split_flux']:.3f}"]
        cells += [
            f"{d['hybrid_mae']:.3f}",
            f"{d['hybrid_coverage']:.3f}",
            f"{d['hybrid_halfwidth']:.3f}",
        ]
        lines.append(f"| {c} | " + " | ".join(cells) + " |")
    return lines


def optimisation_table(root: Path) -> list[str]:
    """Annual-Radiance effect of each objective, mean over houses, azimuths and climates."""
    runs = list(csv.DictReader((root / "optimisation" / "runs.csv").open()))
    by = defaultdict(list)
    for r in runs:
        by[r["objective"]].append(r)
    lines = [
        "| Objective | runs | Δ mean sDA | Δ sDA lit rooms | Δ worst lit room |"
        " rooms up / down | at min area (before → after) | < 0.90 m (before → after) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name in sorted(by):
        rs = by[name]

        def mean(key: str, rows: list[dict] = rs) -> float:
            return float(np.mean([float(r[key]) for r in rows]))

        def delta(key: str, rows: list[dict] = rs) -> str:
            d = np.array([float(r[key + "_after"]) - float(r[key + "_before"]) for r in rows])
            half = 1.96 * d.std(ddof=1) / np.sqrt(d.size)
            return f"{d.mean():+.3f} ± {half:.3f}"

        lines.append(
            f"| {name} | {len(rs)} | {delta('mean_sda')} | {delta('lit_area_sda')} |"
            f" {delta('worst_lit')} | {mean('rooms_up'):.2f} / {mean('rooms_down'):.2f} |"
            f" {mean('at_min_area_before'):.2f} → {mean('at_min_area_after'):.2f} |"
            f" {mean('narrow_before'):.2f} → {mean('narrow_after'):.2f} |"
        )
    return lines


def main(root: str) -> None:
    """Print both tables as Markdown."""
    path = Path(root)
    print("\n".join(validation_table(path)))
    print()
    print("\n".join(optimisation_table(path)))


if __name__ == "__main__":
    main(sys.argv[1])
