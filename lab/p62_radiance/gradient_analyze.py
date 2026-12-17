"""Analysis of a Radiance finite-difference run: reference reliability first, models second.

Reliability: (a) cosine between the Radiance gradients of the two nearby points of a
cell; (b) per coordinate, the second difference |f+ + f- - 2 f0| (curvature + noise)
against the first |f+ - f-|. A coordinate is *resolved* when |f+ - f-| exceeds twice its
second difference; only resolved coordinates enter the sign count. Model scores carry a
cell-bootstrap 95 % interval and are set against the chance level (sign 0.5, cosine 0).
"""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import gradient_v1 as v1
import numpy as np


def load(path: Path) -> dict:
    runs = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["lux"] is not None:
            runs[tuple(r["task"])] = r["lux"]
    return runs


def boot(v: np.ndarray, rng, n=4000) -> tuple[float, float]:
    v = v[~np.isnan(v)]
    if v.size < 2:
        return (np.nan, np.nan)
    m = rng.choice(v, (n, v.size)).mean(1)
    return float(np.quantile(m, 0.025)), float(np.quantile(m, 0.975))


def main(path: Path, step: float, out: Path) -> None:
    import pandas as pd

    from archlux.light.validation import _finite_differences
    from archlux.types import Orientation

    runs = load(Path(path))
    rows, rel = [], []
    for geo in v1.GEOMETRIES:
        pts = v1.test_points(geo)
        dim = len(pts[0])
        models = None
        grads = {}
        for az, p in itertools.product(v1.AZIMUTHS, range(v1.POINTS_PER_CELL)):
            plus = [runs.get((geo, az, p, i, 1)) for i in range(dim)]
            minus = [runs.get((geo, az, p, i, -1)) for i in range(dim)]
            if any(v is None for v in plus + minus):
                continue
            plus, minus = np.array(plus), np.array(minus)
            g_rad = (plus - minus) / (2 * step)
            grads[(az, p)] = g_rad
            f0 = runs.get((geo, az, p, -1, 0))
            if f0 is not None:
                second = np.abs(plus + minus - 2 * f0)
                resolved = np.abs(plus - minus) > 2 * second
            else:
                resolved = np.abs(g_rad) > 0.02 * np.linalg.norm(g_rad)
            if models is None:
                models = v1.train_models(geo)
            x, ori = pts[p], Orientation(deg=az)
            for name, m in models.items():
                g = (
                    _finite_differences(m, x, ori, step)
                    if name == "oracle_split_flux"
                    else np.asarray(m.gradient(x, ori), float)
                )
                sign = (
                    float(np.mean(np.sign(g[resolved]) == np.sign(g_rad[resolved])))
                    if resolved.any()
                    else np.nan
                )
                cos = float(g @ g_rad / (np.linalg.norm(g) * np.linalg.norm(g_rad) + 1e-12))
                rows.append(
                    dict(
                        geometry=geo,
                        azimuth=az,
                        point=p,
                        model=name,
                        sign=sign,
                        cosine=cos,
                        resolved=int(resolved.sum()),
                        dim=dim,
                    )
                )
        for az in v1.AZIMUTHS:
            if (az, 0) in grads and (az, 1) in grads:
                a, b = grads[(az, 0)], grads[(az, 1)]
                rel.append(
                    dict(
                        geometry=geo,
                        azimuth=az,
                        cos_p0_p1=float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b))),
                    )
                )
    df, rel = pd.DataFrame(rows), pd.DataFrame(rel)
    df.to_csv(out / "models.csv", index=False)
    rel.to_csv(out / "reliability.csv", index=False)
    rng = np.random.default_rng(0)
    lines = [
        "# Gradient vs Radiance",
        "",
        f"step {step} m; cells with a complete Radiance gradient: "
        f"{df[['geometry', 'azimuth', 'point']].drop_duplicates().shape[0]}",
        "",
        "## Reference reliability",
        "",
        f"cosine between the Radiance gradients of the two nearby points: median "
        f"{rel.cos_p0_p1.median():.2f}, min {rel.cos_p0_p1.min():.2f} (n={len(rel)})",
        f"resolved coordinates: {df.resolved.sum() // df.model.nunique()} of "
        f"{df.dim.sum() // df.model.nunique()}",
        "",
        "## Models (cell-bootstrap 95 % CI; chance = sign 0.5, cosine 0)",
        "",
        "| model | sign | 95 % CI | cosine | 95 % CI |",
        "|---|---|---|---|---|",
    ]
    for name, d in df.groupby("model"):
        s, c = d.sign.to_numpy(), d.cosine.to_numpy()
        ls, hs = boot(s, rng)
        lc, hc = boot(c, rng)
        lines.append(
            f"| {name} | {np.nanmean(s):.3f} | [{ls:.3f}, {hs:.3f}] | "
            f"{c.mean():.3f} | [{lc:.3f}, {hc:.3f}] |"
        )
    lines += [
        "",
        "## Cosine by family",
        "",
        df.pivot_table(index="geometry", columns="model", values="cosine").round(3).to_markdown(),
    ]
    text = "\n".join(lines) + "\n"
    (out / "report.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main(Path(sys.argv[1]), float(sys.argv[2]), Path(sys.argv[3]))
