"""Cross-run checks of the 6.2 Radiance validation, from the raw files only (no Radiance).

Reads ``v3/`` and ``v4/`` written by ``ranking_optimisation.py`` and ``skies_reliability.py``
and writes ``summary.md`` next to them:

1. repeatability -- the 60 plans of v4's overcast sky were already traced in v3 with the
   same settings. ``rtrace`` without ``-u`` draws the same sample sequence, so this checks
   the pipeline is deterministic; the convergence error is v4's part R, not this;
2. paired objectives -- on the 48 Frank-Wolfe plans, each pair of objectives compared on
   the same plan (Wilcoxon signed-rank on the Radiance gain, total flux);
3. per seed -- the same gains split by the seed of the surrogate's training draw;
4. floor area -- within-family Spearman of each sky's mean illuminance and of the oracle's
   prediction with the plan's floor area;
5. orientation -- per sky and family, the azimuth at which a first harmonic
   ``a + b cos(deg) + c sin(deg)`` fitted to the normalised reading peaks, and its relative
   amplitude ``hypot(b, c) / a``, for Radiance and for the oracle.

Usage: python summary.py RESULTS_DIR   (RESULTS_DIR holds v3/ and v4/)
"""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import numpy as np

OBJECTIVES = ("oracle", "old", "new", "analytic")


def floor_area(x) -> float:
    """Sum of the rooms' w x h, ``x`` being the flat (x, y, w, h) vector of a plan."""
    rooms = np.asarray(x, float).reshape(-1, 4)
    return float((rooms[:, 2] * rooms[:, 3]).sum())


def relative_gap(a, b) -> np.ndarray:
    """|a - b| / |b| elementwise, ``b`` floored at 1e-9."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    return np.abs(a - b) / np.maximum(np.abs(b), 1e-9)


def within_family_spearman(frame, col: str, target: str) -> float:
    """Spearman rho of ``col`` with ``target`` inside each geometry, averaged."""
    from scipy.stats import spearmanr

    vals = [
        spearmanr(g[col], g[target]).statistic
        for _, g in frame.groupby("geometry")
        if g[col].nunique() > 1 and g[target].nunique() > 1
    ]
    return float(np.mean(vals)) if vals else float("nan")


def test_retest(root: Path) -> list[str]:
    from scipy.stats import spearmanr

    v3 = {
        r["id"]: r["lux"]
        for r in map(
            json.loads, (root / "v3" / "runs.jsonl").read_text(encoding="utf-8").splitlines()
        )
    }
    v4 = _readings(root)
    o = v4[v4.sky == "overcast"]
    first = np.array([v3[b] for b in o.base])
    second = o["mean"].to_numpy()
    gap = relative_gap(second, first)
    return [
        "## 1. Repeatability (same plan, same settings, traced twice)",
        "",
        f"n = {len(o)} plans (v3 part A vs v4 overcast); CIE overcast, -aa 0.05",
        "",
        "| Spearman | median relative gap | 90th percentile gap |",
        "|---|---|---|",
        f"| {spearmanr(first, second).statistic:.3f} | {100 * np.median(gap):.1f} % "
        f"| {100 * np.quantile(gap, 0.9):.1f} % |",
        "",
        "`rtrace` is deterministic for identical inputs: this rules out a pipeline fault, "
        "it does not measure convergence (see v4, part R).",
        "",
    ]


def paired_objectives(root: Path) -> list[str]:
    import pandas as pd
    from scipy.stats import wilcoxon

    b = pd.read_csv(root / "v3" / "optimisation.csv")
    wide = b.pivot_table(index=["seed", "k"], columns="model", values="gain_total")
    lines = [
        "## 2. Paired comparison of objectives (Radiance gain, total flux, %)",
        "",
        f"n = {len(wide)} plans, each optimised by every objective",
        "",
        "| A - B | mean difference | A better on | Wilcoxon p |",
        "|---|---|---|---|",
    ]
    for a, c in itertools.combinations(OBJECTIVES, 2):
        d = (wide[a] - wide[c]).to_numpy()
        nz = d[np.abs(d) > 1e-9]
        p = wilcoxon(nz).pvalue if nz.size >= 6 else float("nan")
        lines.append(f"| {a} - {c} | {d.mean():+.2f} | {int((d > 0).sum())}/{len(d)} | {p:.3g} |")
    lines += [
        "",
        "## 3. Radiance gain per training seed (total flux, %; degraded plans)",
        "",
        "| objective | " + " | ".join(f"seed {s}" for s in sorted(b.seed.unique())) + " |",
        "|---|" + "---|" * b.seed.nunique(),
    ]
    for m in OBJECTIVES:
        cells = [
            f"{g.gain_total.mean():+.2f} ({int((g.gain_total < 0).sum())}/{len(g)})"
            for _, g in b[b.model == m].groupby("seed")
        ]
        lines.append(f"| {m} | " + " | ".join(cells) + " |")
    return [*lines, ""]


def area_confounder(root: Path) -> list[str]:
    v4 = _readings(root)
    lines = [
        "## 4. Floor area as confounder (within-family Spearman with floor area)",
        "",
        "| sky | Radiance mean lux | Radiance lit fraction | oracle prediction |",
        "|---|---|---|---|",
    ]
    for sky, s in v4[v4.sky != "overcast_fine"].groupby("sky", sort=False):
        lines.append(
            f"| {sky} | {within_family_spearman(s, 'area', 'mean'):+.2f} "
            f"| {within_family_spearman(s, 'area', 'lit_fraction'):+.2f} "
            f"| {within_family_spearman(s, 'area', 'pred_oracle_split_flux'):+.2f} |"
        )
    return [*lines, ""]


def harmonic_peak(values, deg) -> tuple[float, float]:
    """Peak azimuth (degrees) and relative amplitude of a first harmonic fitted to ``values``."""
    theta = np.radians(np.asarray(deg, float))
    design = np.c_[np.ones_like(theta), np.cos(theta), np.sin(theta)]
    a, b, c = np.linalg.lstsq(design, np.asarray(values, float), rcond=None)[0]
    return float(np.degrees(np.arctan2(c, b)) % 360.0), float(np.hypot(b, c) / abs(a))


def orientation(root: Path) -> list[str]:
    v4 = _readings(root)
    plans = {
        p["id"]: p for p in json.loads((root / "v4" / "plans.json").read_text(encoding="utf-8"))
    }
    v4["deg"] = [plans[i]["deg"] for i in v4.id]
    families = sorted(v4.geometry.unique())
    lines = [
        "## 5. Orientation: azimuth of the fitted peak (relative amplitude)",
        "",
        "| sky | reading | " + " | ".join(families) + " |",
        "|---|---|" + "---|" * len(families),
    ]
    for sky, s in v4[v4.sky != "overcast_fine"].groupby("sky", sort=False):
        for label, col in (("Radiance", "mean"), ("oracle", "pred_oracle_split_flux")):
            cells = []
            for geo in families:
                g = s[s.geometry == geo]
                peak, amp = harmonic_peak(g[col] / g[col].mean(), g.deg)
                cells.append(f"{peak:.0f}° ({amp:.2f})")
            lines.append(f"| {sky} | {label} | " + " | ".join(cells) + " |")
    return [*lines, ""]


def _readings(root: Path):
    import pandas as pd

    d = pd.read_csv(root / "v4" / "readings.csv")
    d["area"] = d["total"] / d["mean"]
    return d


def main(root: Path) -> str:
    lines = [
        "# 6.2 Radiance validation: cross-run checks",
        "",
        "Generated by `experiments/p62_radiance/summary.py` from the raw files of `v3/` and `v4/`.",
        "",
    ]
    lines += test_retest(root) + paired_objectives(root) + area_confounder(root)
    lines += orientation(root)
    text = "\n".join(lines)
    (root / "summary.md").write_text(text, encoding="utf-8", newline="\n")
    return text


if __name__ == "__main__":
    print(main(Path(sys.argv[1])))
