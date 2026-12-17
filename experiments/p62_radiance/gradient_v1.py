"""Gradient validation against Radiance (physical reference, work-plane illuminance).

For each plan family x azimuth x perturbed plan, the Radiance gradient is taken by
centred finite differences (step STEP m on every room coordinate, one window centred on
every outline edge, fixed during the perturbation). Compared with it: the split-flux
oracle (closed form, the CI reference), the analytic surrogate, and DenseSurrogate before
and after the 2026-11 fix, both trained on oracle labels as the repository does.

Usage: python gradient_v1.py OUT_DIR   (resumable: Radiance runs cached in OUT_DIR)
Needs oconv, rtrace, gensky on PATH (and RAYPATH set to Radiance's lib directory).
"""

from __future__ import annotations

import itertools
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

GEOMETRIES = ("split2", "t2", "t3_load_bearing", "generated")
AZIMUTHS = (0.0, 90.0, 180.0, 270.0)
POINTS_PER_CELL = 2
STEP = 0.10


def outline_of(base: np.ndarray) -> tuple[tuple[float, float], ...]:
    r = base.reshape(-1, 4)
    x0, y0 = float(r[:, 0].min()), float(r[:, 1].min())
    x1, y1 = float((r[:, 0] + r[:, 2]).max()), float((r[:, 1] + r[:, 3]).max())
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def test_points(geo: str) -> list[np.ndarray]:
    from gradient_doe import base_plan

    base = base_plan(geo)
    rng = np.random.default_rng([GEOMETRIES.index(geo), 4242])
    pts = []
    for _ in range(POINTS_PER_CELL):  # mild jitter: rooms stay against the facades
        x = base + rng.normal(0.0, 0.03, base.size) * np.maximum(np.abs(base), 1.0)
        x[2::4] = np.maximum(x[2::4], 0.5)
        x[3::4] = np.maximum(x[3::4], 0.5)
        pts.append(x)
    return pts


def tasks() -> list[tuple[str, float, int, int, int]]:
    """(geometry, azimuth, point, coordinate, sign); coordinate -1 = the point itself."""
    out = []
    for geo in GEOMETRIES:
        dim = len(test_points(geo)[0])
        for az, p in itertools.product(AZIMUTHS, range(POINTS_PER_CELL)):
            for i in range(dim):
                out += [(geo, az, p, i, +1), (geo, az, p, i, -1)]
    return out


def measure(task: tuple[str, float, int, int, int]) -> tuple[tuple, float | None, str]:
    from gradient_doe import base_plan

    from archlux.light.radiance import RadianceReference
    from archlux.light.reference import ReferenceUnavailable
    from archlux.light.three_states import facade_glazing
    from archlux.types import Orientation

    geo, az, p, i, sgn = task
    x = test_points(geo)[p].copy()
    if i >= 0:
        x[i] += sgn * STEP
    glazing = facade_glazing(outline_of(base_plan(geo)))
    try:
        m = RadianceReference().measure(x, Orientation(deg=az), glazing=glazing)
        return task, float(m.value), ""
    except ReferenceUnavailable as exc:
        return task, None, str(exc)


def run_radiance(out: Path) -> dict[tuple, float | None]:
    cache_file = out / "radiance_runs.jsonl"
    done: dict[tuple, float | None] = {}
    if cache_file.exists():
        for line in cache_file.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["lux"] is not None:  # failed runs are retried, not cached
                done[tuple(r["task"])] = r["lux"]
    todo = [t for t in tasks() if t not in done]
    print(f"{len(todo)} Radiance runs to do ({len(done)} cached)", flush=True)
    with ProcessPoolExecutor(os.cpu_count()) as pool, cache_file.open("a", encoding="utf-8") as f:
        futs = [pool.submit(measure, t) for t in todo]
        for k, fut in enumerate(as_completed(futs), 1):
            task, lux, err = fut.result()
            done[task] = lux
            f.write(json.dumps({"task": list(task), "lux": lux, "error": err}) + "\n")
            f.flush()
            if k % 25 == 0 or k == len(todo):
                print(f"  {k}/{len(todo)}", flush=True)
    return done


def train_models(geo: str):
    from candidates import TunedDense  # TunedDense() reproduces the pre-fix fit
    from gradient_doe import base_plan, sample_plan

    from archlux.light.analytic import AnalyticSurrogate
    from archlux.light.base import DenseSurrogate
    from archlux.light.split_flux import SplitFluxOracle
    from archlux.types import Orientation

    sim, base = SplitFluxOracle(), base_plan(geo)
    rng = np.random.default_rng([GEOMETRIES.index(geo), 7])
    xs = [sample_plan(base, rng) for _ in range(400)]
    oris = [Orientation(deg=float(rng.uniform(0, 360))) for _ in xs]
    ys = np.array([sim.evaluate(x, o) for x, o in zip(xs, oris, strict=False)])
    models = {"oracle_split_flux": sim, "analytic": AnalyticSurrogate()}
    for name, m in (("dense_before", TunedDense()), ("dense_after", DenseSurrogate())):
        m.fit(tuple(xs), ys, tuple(oris), seed=7, epochs=150, lr=0.03)
        models[name] = m
    return models


def compare(runs: dict[tuple, float | None], out: Path) -> None:
    import pandas as pd

    from archlux.types import Orientation

    rows = []
    for geo in GEOMETRIES:
        models = train_models(geo)
        pts = test_points(geo)
        for az, p in itertools.product(AZIMUTHS, range(POINTS_PER_CELL)):
            x, ori = pts[p], Orientation(deg=az)
            dim = len(x)
            plus = [runs.get((geo, az, p, i, +1)) for i in range(dim)]
            minus = [runs.get((geo, az, p, i, -1)) for i in range(dim)]
            if any(v is None for v in plus + minus):
                continue
            g_rad = (np.array(plus) - np.array(minus)) / (2 * STEP)
            scale = float(np.linalg.norm(g_rad))
            for name, m in models.items():
                if name == "oracle_split_flux":
                    from archlux.light.validation import _finite_differences

                    g = _finite_differences(m, x, ori, STEP)
                else:
                    g = np.asarray(m.gradient(x, ori), float)
                # Components where Radiance's own slope is below 2 % of the norm are
                # dominated by sampling noise: excluded from the sign count.
                keep = np.abs(g_rad) > 0.02 * scale
                sign = (
                    float(np.mean(np.sign(g[keep]) == np.sign(g_rad[keep])))
                    if keep.any()
                    else np.nan
                )
                cos = float(g @ g_rad / (np.linalg.norm(g) * scale + 1e-12))
                rows.append(
                    dict(
                        geometry=geo,
                        azimuth=az,
                        point=p,
                        model=name,
                        sign_agreement=sign,
                        cosine=cos,
                        n_coords=int(keep.sum()),
                    )
                )
    df = pd.DataFrame(rows)
    df.to_csv(out / "radiance_gradient.csv", index=False)
    summary = (
        df.groupby("model")
        .agg(
            sign_agreement=("sign_agreement", "mean"),
            cosine=("cosine", "mean"),
            cells=("cosine", "size"),
        )
        .round(3)
    )
    by_geo = df.pivot_table(index="geometry", columns="model", values="sign_agreement").round(3)
    text = (
        "# Gradient vs Radiance\n\n"
        + summary.to_markdown()
        + "\n\n## Sign agreement by family\n\n"
        + by_geo.to_markdown()
        + "\n"
    )
    (out / "radiance_gradient.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    compare(run_radiance(out), out)
