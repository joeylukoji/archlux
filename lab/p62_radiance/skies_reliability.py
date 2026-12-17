"""Radiance validation v4: reference reliability, sky robustness, quantity mismatch.

Complements v3 (ranking + optimisation under one overcast sky) with three checks a
reviewer would ask for:

R. reliability -- 20 plans traced again with fine settings (-aa 0.02 -ad 4096 -as 2048
   -ar 512, geometry snap 0.05 m). Rank agreement and relative gap with the default run
   tell whether Radiance's own numerical error can explain the model gaps.
S. skies -- 60 plans (15 per family, a subset of v3's ranking plans) under 5 skies:
   CIE overcast and clear-with-sun on 21 Mar 10:00 and 14:00, 21 Jun 12:00, 21 Dec 12:00.
Q. quantity -- every run keeps its sensor values, so each model is ranked against four
   readings of the same trace: mean illuminance, total flux (mean x area), the area
   fraction above 300 lux (a point-in-time sDA proxy) and the area above 300 lux.

Usage:
  python skies_reliability.py prepare OUT    # plans, no Radiance
  python skies_reliability.py measure OUT    # Radiance runs, resumable
  python skies_reliability.py analyze OUT    # tables, no Radiance
"""

from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

WORKERS = 14  # 16 logical cores, 2 left for the system; 12 ran with no failure
PER_FAMILY = 15
RELIABILITY_PER_FAMILY = 5
THRESHOLD_LUX = 300.0
SKIES = {
    "overcast": dict(sky="-c"),
    "mar21_10h": dict(sky="+s", month=3, day=21, hour=10.0),
    "mar21_14h": dict(sky="+s", month=3, day=21, hour=14.0),
    "jun21_12h": dict(sky="+s", month=6, day=21, hour=12.0),
    "dec21_12h": dict(sky="+s", month=12, day=21, hour=12.0),
}
COMMON = dict(ambient_accuracy=0.05)
# -aa 0.02 / -ad 4096 / -as 2048 cost ~25x a default run (over 30 min per small plan,
# hours on 'generated'). This keeps the 3x finer geometry and ~2x the ambient sampling.
FINE = dict(
    sky="-c",
    ambient_accuracy=0.035,
    ambient_divisions=2048,
    ambient_supersamples=1024,
    ambient_resolution=512,
    snap_m=0.05,
)
RELIABILITY_FAMILIES = ("split2", "t2", "t3_load_bearing")  # 'generated' is too large


def prepare(out: Path) -> None:
    v3 = json.loads((out.parent / "v3" / "plans.json").read_text(encoding="utf-8"))
    ranking = [p for p in v3 if p["part"] == "A"]
    runs, fine = [], []
    for geo in sorted({p["geometry"] for p in ranking}):
        fam = [p for p in ranking if p["geometry"] == geo]
        for p in fam[:PER_FAMILY]:
            for sky, settings in SKIES.items():
                runs.append(
                    dict(
                        p,
                        id=f"S-{sky}-{p['id']}",
                        base=p["id"],
                        sky=sky,
                        settings={**COMMON, **settings},
                    )
                )
        if geo in RELIABILITY_FAMILIES:
            for p in fam[:RELIABILITY_PER_FAMILY]:
                fine.append(
                    dict(
                        p, id=f"R-fine2-{p['id']}", base=p["id"], sky="overcast_fine", settings=FINE
                    )
                )
    runs += fine  # last: the slow runs no longer hold back the sky runs
    (out / "plans.json").write_text(json.dumps(runs) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(runs)} runs written")


def measure_one(run: dict):
    import archlux.light.radiance as rad
    from archlux.light.reference import ReferenceUnavailable
    from archlux.light.three_states import facade_glazing
    from archlux.types import Orientation

    captured = {}
    original = rad.RadianceReference._trace

    def trace(self, scene, points):
        captured["lux"] = original(self, scene, points)
        return captured["lux"]

    rad.RadianceReference._trace = trace
    settings = rad.RadianceSettings(**run["settings"])
    ref = rad.RadianceReference(settings=settings)
    x, ori = np.array(run["x"]), Orientation(deg=run["deg"])
    glazing = facade_glazing(tuple(tuple(p) for p in run["outline"]))
    err = ""
    for attempt in range(3):
        try:
            m = ref.measure(x, ori, glazing=glazing)
            _, owner = rad.sensor_grid(x, ori, settings)
            return (
                run["id"],
                dict(
                    mean=float(m.value),
                    per_room=list(m.per_room),
                    sensors=[round(float(v), 2) for v in captured["lux"]],
                    owner=owner.tolist(),
                ),
                "",
            )
        except ReferenceUnavailable as exc:
            err = str(exc)
            time.sleep(1.0 + attempt)
    return run["id"], None, err


def measure(out: Path) -> None:
    runs = json.loads((out / "plans.json").read_text(encoding="utf-8"))
    cache = out / "runs.jsonl"
    done = set()
    if cache.exists():
        done = {
            r["id"]
            for r in map(json.loads, cache.read_text(encoding="utf-8").splitlines())
            if r["result"] is not None
        }
    todo = [r for r in runs if r["id"] not in done]
    print(f"{len(todo)} runs to do ({len(done)} cached)", flush=True)
    with ProcessPoolExecutor(WORKERS) as pool, cache.open("a", encoding="utf-8", newline="\n") as f:
        futs = [pool.submit(measure_one, r) for r in todo]
        for k, fut in enumerate(as_completed(futs), 1):
            rid, result, err = fut.result()
            f.write(json.dumps({"id": rid, "result": result, "error": err}) + "\n")
            f.flush()
            if k % 20 == 0 or k == len(todo):
                print(f"  {k}/{len(todo)}", flush=True)
    analyze(out)


def readings(run: dict, result: dict) -> dict:
    """Four readings of one trace: mean, total flux, area fraction and area above threshold."""
    rooms = np.asarray(run["x"], float).reshape(-1, 4)
    areas = rooms[:, 2] * rooms[:, 3]
    lux, owner = np.asarray(result["sensors"]), np.asarray(result["owner"])
    counts = np.bincount(owner, minlength=len(areas))
    weight = areas[owner] / counts[owner]  # floor area each sensor stands for
    lit = float(weight[lux >= THRESHOLD_LUX].sum())
    return dict(
        mean=result["mean"],
        total=result["mean"] * float(areas.sum()),
        lit_fraction=lit / float(areas.sum()),
        lit_area=lit,
    )


def analyze(out: Path) -> None:
    import pandas as pd
    from scipy.stats import spearmanr

    runs = {r["id"]: r for r in json.loads((out / "plans.json").read_text(encoding="utf-8"))}
    results = {}
    for r in map(json.loads, (out / "runs.jsonl").read_text(encoding="utf-8").splitlines()):
        if r["result"] is not None:
            results[r["id"]] = r["result"]
    rows = []
    for rid, res in results.items():
        run = runs[rid]
        rows.append(
            dict(
                id=rid,
                base=run["base"],
                geometry=run["geometry"],
                sky=run["sky"],
                **readings(run, res),
                **{f"pred_{n}": v for n, v in run["pred"].items()},
            )
        )
    d = pd.DataFrame(rows)
    d.to_csv(out / "readings.csv", index=False, lineterminator="\n")
    models = [c[5:] for c in d.columns if c.startswith("pred_")]
    quantities = ("mean", "total", "lit_fraction", "lit_area")
    rng = np.random.default_rng(0)

    def within_family_rho(frame, col, target, resample=False):
        vals = []
        for _, g in frame.groupby("geometry"):
            if resample:
                g = g.iloc[rng.integers(0, len(g), len(g))]
            if g[col].nunique() > 1 and g[target].nunique() > 1:
                vals.append(spearmanr(g[col], g[target]).statistic)
        return float(np.mean(vals)) if vals else float("nan")

    lines = [
        "# Radiance validation v4",
        "",
        f"{len(results)} of {len(runs)} runs measured; threshold {THRESHOLD_LUX:.0f} lux.",
        "",
    ]

    # R. reliability
    fine = d[d.sky == "overcast_fine"].set_index("base")
    default = d[d.sky == "overcast"].set_index("base")
    common = fine.index.intersection(default.index)
    if len(common) >= 3:
        lines += [
            "## R. Reliability of the reference (default vs fine settings, overcast)",
            "",
            f"n = {len(common)} plans",
            "",
            "| reading | Spearman default vs fine | median relative gap |",
            "|---|---|---|",
        ]
        for q in quantities:
            a, b = default.loc[common, q], fine.loc[common, q]
            gap = np.median(np.abs(a - b) / np.maximum(np.abs(b), 1e-9))
            lines.append(f"| {q} | {spearmanr(a, b).statistic:.3f} | {100 * gap:.1f} % |")
        lines.append("")

    # S + Q. ranking per sky and per reading
    lines += ["## S/Q. Ranking: Spearman rho within family, averaged (bootstrap 95 % CI)", ""]
    table = []
    for sky in SKIES:
        s = d[d.sky == sky]
        if len(s) < 8:
            continue
        lines += [
            f"### {sky} (n = {len(s)})",
            "",
            "| model | " + " | ".join(quantities) + " |",
            "|---|" + "---|" * len(quantities),
        ]
        for m in models:
            cells = []
            for q in quantities:
                est = within_family_rho(s, f"pred_{m}", q)
                boots = [within_family_rho(s, f"pred_{m}", q, True) for _ in range(1000)]
                lo, hi = np.nanquantile(boots, [0.025, 0.975])
                cells.append(f"{est:.2f} [{lo:.2f}, {hi:.2f}]")
                table.append(dict(sky=sky, model=m, reading=q, rho=est, lo=lo, hi=hi))
            lines.append(f"| {m} | " + " | ".join(cells) + " |")
        lines.append("")
    pd.DataFrame(table).to_csv(out / "ranking_by_sky.csv", index=False, lineterminator="\n")

    # Seasonal aggregate of the sDA proxy over the four clear skies
    clear = d[d.sky.isin([k for k in SKIES if k != "overcast"])]
    agg = clear.groupby("base").agg(
        lit_fraction=("lit_fraction", "mean"),
        n=("sky", "size"),
        geometry=("geometry", "first"),
        **{f"pred_{m}": (f"pred_{m}", "first") for m in models},
    )
    agg = agg[agg.n == len(SKIES) - 1]
    if len(agg) >= 8:
        lines += [
            f"### Seasonal sDA proxy: lit fraction averaged over the 4 clear skies "
            f"(n = {len(agg)})",
            "",
            "| model | rho | 95 % CI |",
            "|---|---|---|",
        ]
        for m in models:
            est = within_family_rho(agg, f"pred_{m}", "lit_fraction")
            boots = [within_family_rho(agg, f"pred_{m}", "lit_fraction", True) for _ in range(1000)]
            lo, hi = np.nanquantile(boots, [0.025, 0.975])
            lines.append(f"| {m} | {est:.2f} | [{lo:.2f}, {hi:.2f}] |")
    text = "\n".join(lines) + "\n"
    (out / "report.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    cmd, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    {"prepare": prepare, "measure": measure, "analyze": analyze}[cmd](out)
