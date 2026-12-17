"""Radiance validation v3: value ranking and realised optimisation gain, not local gradients.

v1/v2 showed finite-difference gradients of Radiance are not resolvable at this scale
(the scene is also snapped to ``snap_m`` = 0.15 m, so 0.10–0.25 m steps partly vanish).
v3 asks the two questions an optimiser needs answered:

A. ranking -- on 200 varied plans (4 families x 50), does each model order the plans as
   Radiance does? Spearman rho with a bootstrap CI, against Radiance's mean illuminance
   (intensive) and total flux = mean x floor area (extensive, the oracle's form).
B. optimisation -- on 48 plans (3 seeds x 16, the j4_reliability protocol), Frank-Wolfe
   with each model as objective; Radiance measures before and after: is the gain real?

Usage:
  python ranking_optimisation.py prepare OUT    # models + plans, no Radiance   (Claude runs it)
  python ranking_optimisation.py measure OUT    # Radiance runs, resumable      (needs binaries)
  python ranking_optimisation.py analyze OUT    # tables                        (no Radiance)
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

GEOMETRIES = ("split2", "t2", "t3_load_bearing", "generated")
N_RANK = 50
FW_SEEDS = (17, 18, 19)
WORKERS = 8  # 16 logical cores; 16 concurrent oconv/rtrace made oconv fail silently
SETTINGS = dict(sky="-c", ambient_accuracy=0.05)
SPLIT2_OUTLINE = ((0.0, 0.0), (12.0, 0.0), (12.0, 4.5), (0.0, 4.5))


def area(x) -> float:
    r = np.asarray(x, float).reshape(-1, 4)
    return float((r[:, 2] * r[:, 3]).sum())


def prepare(out: Path) -> None:
    import fw_bench
    import gradient_v1 as v1
    from gradient_doe import base_plan, sample_plan

    import archlux as ax
    from archlux.light.tokens import plan_to_vector

    plans = []
    # A. ranking
    for geo in GEOMETRIES:
        models = v1.train_models(geo)
        base = base_plan(geo)
        rng = np.random.default_rng([GEOMETRIES.index(geo), 31337])
        for k in range(N_RANK):
            x = sample_plan(base, rng)
            deg = float(rng.uniform(0, 360))
            ori = ax.Orientation(deg=deg)
            pred = {n: float(m.evaluate(x, ori)) for n, m in models.items()}
            plans.append(
                dict(
                    id=f"A-{geo}-{k}",
                    part="A",
                    geometry=geo,
                    x=x.tolist(),
                    deg=deg,
                    outline=v1.outline_of(base),
                    pred=pred,
                )
            )
    # B. optimisation
    for seed in FW_SEEDS:
        (tx, to), (sx, so) = fw_bench.setup(seed)
        objs = {n: fw_bench.build(n, tx, to, seed) for n in ("oracle", "analytic", "old", "new")}
        for k in range(16):
            x, deg = sx[k], so[k].deg // 45 * 45
            rooms = tuple(
                ax.Room(id=f"r{i}", type="bedroom", x=x[4 * i], y=0.0, w=x[4 * i + 2], h=4.5)
                for i in (0, 1)
            )
            plan, ori = ax.Plan(rooms, (), (), SPLIT2_OUTLINE), ax.Orientation(deg)
            ctx = ax.Context(
                structure=ax.Structure(()),
                orientation=ori,
                outline=SPLIT2_OUTLINE,
                regulation=ax.Regulation((), 1.0),
            )
            before = plan_to_vector(ax.legalize(plan, ctx))
            plans.append(
                dict(
                    id=f"B-{seed}-{k}-before",
                    part="B",
                    seed=seed,
                    k=k,
                    model="before",
                    x=np.asarray(before).tolist(),
                    deg=float(deg),
                    outline=SPLIT2_OUTLINE,
                )
            )
            for n, obj in objs.items():
                after = plan_to_vector(ax.legalize(plan, ctx, objective=obj))
                plans.append(
                    dict(
                        id=f"B-{seed}-{k}-{n}",
                        part="B",
                        seed=seed,
                        k=k,
                        model=n,
                        x=np.asarray(after).tolist(),
                        deg=float(deg),
                        outline=SPLIT2_OUTLINE,
                        oracle_gain=float(
                            fw_bench.ORACLE.evaluate(after, ori)
                            - fw_bench.ORACLE.evaluate(before, ori)
                        ),
                    )
                )
    (out / "plans.json").write_text(json.dumps(plans) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(plans)} plans written")


def measure_one(plan: dict):
    from archlux.light.radiance import RadianceReference, RadianceSettings
    from archlux.light.reference import ReferenceUnavailable
    from archlux.light.three_states import facade_glazing
    from archlux.types import Orientation

    ref = RadianceReference(settings=RadianceSettings(**SETTINGS))
    glazing = facade_glazing(tuple(tuple(p) for p in plan["outline"]))
    err = ""
    for attempt in range(3):
        try:
            m = ref.measure(np.array(plan["x"]), Orientation(deg=plan["deg"]), glazing=glazing)
            return plan["id"], float(m.value), ""
        except ReferenceUnavailable as exc:
            err = str(exc)
            time.sleep(1.0 + attempt)
    return plan["id"], None, err


def measure(out: Path) -> None:
    plans = json.loads((out / "plans.json").read_text(encoding="utf-8"))
    cache = out / "runs.jsonl"
    done = set()
    if cache.exists():
        done = {
            r["id"]
            for r in map(json.loads, cache.read_text(encoding="utf-8").splitlines())
            if r["lux"] is not None
        }
    todo = [p for p in plans if p["id"] not in done]
    # identical geometry (e.g. an optimiser that did not move) is traced once
    print(f"{len(todo)} runs to do ({len(done)} cached)", flush=True)
    with ProcessPoolExecutor(WORKERS) as pool, cache.open("a", encoding="utf-8", newline="\n") as f:
        futs = [pool.submit(measure_one, p) for p in todo]
        for k, fut in enumerate(as_completed(futs), 1):
            pid, lux, err = fut.result()
            f.write(json.dumps({"id": pid, "lux": lux, "error": err}) + "\n")
            f.flush()
            if k % 20 == 0 or k == len(todo):
                print(f"  {k}/{len(todo)}", flush=True)
    analyze(out)


def boot_ci(stat, n_items: int, rng, n=4000) -> tuple[float, float]:
    vals = [stat(rng.integers(0, n_items, n_items)) for _ in range(n)]
    return float(np.nanquantile(vals, 0.025)), float(np.nanquantile(vals, 0.975))


def analyze(out: Path) -> None:
    import pandas as pd
    from scipy.stats import spearmanr, wilcoxon

    plans = {p["id"]: p for p in json.loads((out / "plans.json").read_text(encoding="utf-8"))}
    lux = {}
    for r in map(json.loads, (out / "runs.jsonl").read_text(encoding="utf-8").splitlines()):
        if r["lux"] is not None:
            lux[r["id"]] = r["lux"]
    rng = np.random.default_rng(0)
    lines = [
        "# Radiance validation v3",
        "",
        f"Radiance: CIE overcast sky, -aa {SETTINGS['ambient_accuracy']}; "
        f"{len(lux)} of {len(plans)} plans measured.",
        "",
    ]

    # A. ranking, within family (families differ in size, which would inflate rho)
    rows = []
    for pid, p in plans.items():
        if p["part"] == "A" and pid in lux:
            rows.append(
                dict(
                    geometry=p["geometry"],
                    mean=lux[pid],
                    total=lux[pid] * area(p["x"]),
                    **{f"pred_{n}": v for n, v in p["pred"].items()},
                )
            )
    a = pd.DataFrame(rows)
    models = [c[5:] for c in a.columns if c.startswith("pred_")]
    lines += [
        "## A. Ranking (Spearman rho within family, averaged; bootstrap 95 % CI)",
        "",
        f"n = {len(a)} plans",
        "",
        "| model | rho vs mean lux | 95 % CI | rho vs total flux | 95 % CI |",
        "|---|---|---|---|---|",
    ]
    groups = [g.reset_index(drop=True) for _, g in a.groupby("geometry")]

    def rho(col, target, idx_per_group=None):
        vals = []
        for gi, g in enumerate(groups):
            d = g if idx_per_group is None else g.iloc[idx_per_group[gi]]
            vals.append(spearmanr(d[col], d[target]).statistic)
        return float(np.nanmean(vals))

    for m in models:
        cells = []
        for target in ("mean", "total"):
            est = rho(f"pred_{m}", target)
            boots = [
                rho(f"pred_{m}", target, [rng.integers(0, len(g), len(g)) for g in groups])
                for _ in range(2000)
            ]
            lo, hi = np.nanquantile(boots, [0.025, 0.975])
            cells += [f"{est:.2f}", f"[{lo:.2f}, {hi:.2f}]"]
        lines.append(f"| {m} | " + " | ".join(cells) + " |")
    by_geo = a.groupby("geometry").apply(
        lambda g: pd.Series({m: spearmanr(g[f"pred_{m}"], g["total"]).statistic for m in models})
    )
    lines += ["", "rho vs total flux, by family:", "", by_geo.round(2).to_markdown(), ""]

    # B. optimisation
    rows = []
    for pid, p in plans.items():
        if p["part"] == "B" and p["model"] != "before":
            bid = f"B-{p['seed']}-{p['k']}-before"
            if pid in lux and bid in lux:
                b, af = plans[bid], p
                rows.append(
                    dict(
                        model=p["model"],
                        seed=p["seed"],
                        k=p["k"],
                        gain_mean=100 * (lux[pid] - lux[bid]) / lux[bid],
                        gain_total=100
                        * (lux[pid] * area(af["x"]) - lux[bid] * area(b["x"]))
                        / (lux[bid] * area(b["x"])),
                        oracle_gain=p["oracle_gain"],
                        moved=float(np.abs(np.subtract(af["x"], b["x"])).sum()) > 1e-6,
                    )
                )
    b = pd.DataFrame(rows)
    lines += [
        "## B. Frank-Wolfe: gain measured by Radiance (mean over plans; bootstrap 95 % CI; "
        "Wilcoxon vs 0)",
        "",
        f"n = {len(b)} optimisations",
        "",
        "| objective | plans moved | gain mean lux % | 95 % CI | p "
        "| gain total flux % | 95 % CI | p |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for m, d in b.groupby("model") if len(b) else []:
        cells = [f"{int(d.moved.sum())}/{len(d)}"]
        for col in ("gain_mean", "gain_total"):
            v = d[col].to_numpy()
            lo, hi = boot_ci(lambda i, v=v: v[i].mean(), len(v), rng)
            nz = v[np.abs(v) > 1e-9]
            p = wilcoxon(nz).pvalue if nz.size >= 6 else float("nan")
            cells += [f"{v.mean():+.2f}", f"[{lo:+.2f}, {hi:+.2f}]", f"{p:.3g}"]
        lines.append(f"| {m} | " + " | ".join(cells) + " |")
    if len(b):
        agree = spearmanr(b.oracle_gain, b.gain_total).statistic
        lines += [
            "",
            f"Spearman(oracle-predicted gain, Radiance total-flux gain) over all "
            f"optimisations: {agree:.2f}",
        ]
    a.to_csv(out / "ranking.csv", index=False, lineterminator="\n")
    b.to_csv(out / "optimisation.csv", index=False, lineterminator="\n")
    text = "\n".join(lines) + "\n"
    (out / "report.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    cmd, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    {"prepare": prepare, "measure": measure, "analyze": analyze}[cmd](out)
