"""Annual Radiance labels of the corpus: every house, a few legal variants, 4 climates x 8 azimuths.

For each house of ``corpus.py``: the certified plan (variant 0) and ``V`` legal variants
drawn inside its Frank-Wolfe domain (frozen contacts, inner area chords, a 1.5 m
displacement budget), each a convex mix ``x0 + t (s - x0)`` of the plan and a vertex
``s`` reached by maximising a random linear objective. Variants change the room
dimensions and keep the windows, which sit on the fixed exterior walls.

One daylight-coefficient matrix per geometry, then one sky matrix per (climate,
azimuth): a plan turned counterclockwise by ``phi`` sees the sky turned by ``-phi``
(checked: correlation 0.9995 between a rotated scene and a counter-rotated sky).

Output (``OUT_DIR``): ``labels.csv``, one row per rectangle x variant x climate x
azimuth, and ``geometry.pkl``, the decision vector, room ids and glazing per variant.

Usage: python lab/p67_annual/label.py CORPUS.pkl OUT_DIR [VARIANTS]
"""

from __future__ import annotations

import csv
import pickle
import sys
import time
import warnings
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import annual as an
from domain import build as domain_build

from archlux.geom.polytope import (
    devectorize,
)
from archlux.solve.frank_wolfe import frank_wolfe

AZIMUTHS = tuple(range(0, 360, 45))
BUDGET_M = 1.5


class _Linear:
    """Linear objective ``c . x``: its Frank-Wolfe vertex is a random legal corner."""

    indicator = "sDA"

    def __init__(self, c: np.ndarray) -> None:
        self.c = c

    def evaluate(self, x, orientation, *, glazing=None) -> float:
        return float(self.c @ np.asarray(x, dtype=float))

    def gradient(self, x, orientation, *, glazing=None) -> np.ndarray:
        return self.c

    def uncertainty(self, x, orientation, *, glazing=None) -> float:
        return 0.0


def variants(item: dict, count: int, seed: int) -> list[np.ndarray]:
    """The certified plan and ``count`` legal variants, as room rows ``(x, y, w, h)``."""
    plan, ctx = item["plan"], item["ctx"]
    out = [_rows(plan)]
    try:
        _, _, base, x0, domain, _ = domain_build(item)
    except Exception as error:  # no variant for this house, the certified plan only
        print(item["name"], "no domain:", type(error).__name__, flush=True)
        return out
    rng = np.random.default_rng(seed)
    for _ in range(count):
        c = np.zeros_like(x0)
        c[2::4] = rng.normal(size=c[2::4].size)
        c[3::4] = rng.normal(size=c[3::4].size)
        try:
            s = frank_wolfe(domain, _Linear(c), ctx.orientation, x0, max_iter=5, budget=BUDGET_M).x
        except Exception as error:  # a degenerate domain is reported, not fatal
            print(item["name"], "variant skipped:", type(error).__name__, flush=True)
            continue
        x = x0 + rng.uniform(0.4, 1.0) * (s - x0)
        out.append(_rows(replace(devectorize(x, plan, base.index), outline=ctx.outline)))
    return out


def _rows(plan) -> np.ndarray:
    return np.array([v for r in plan.rooms for v in (r.x, r.y, r.w, r.h)], dtype=float)


def label_house(args: tuple[int, dict, int, dict]) -> tuple[list[dict], list[dict]]:
    """All rows of one house: geometry records and per-rectangle annual labels."""
    k, item, count, skies = args
    warnings.filterwarnings("ignore")
    ids = [r.id for r in item["plan"].rooms]
    rows, geometry = [], []
    for v, x in enumerate(variants(item, count, seed=1000 + k)):
        try:
            dc, owner = an.daylight_coefficients(x, item["glazing"])
        except (ValueError, RuntimeError) as error:
            print(item["name"], v, "no DC:", error, flush=True)
            continue
        geometry.append(
            {"house": item["name"], "variant": v, "x": x, "ids": ids, "glazing": item["glazing"]}
        )
        for (climate, azimuth), sky in skies.items():
            lux = an.illuminance(dc, sky)
            for i, rid in enumerate(ids):
                e = lux[owner == i]
                if e.size == 0:
                    continue
                rows.append(
                    {
                        "house": item["name"],
                        "template": item["name"].rsplit("_", 2)[0],
                        "variant": v,
                        "climate": climate,
                        "azimuth": azimuth,
                        "rect": i,
                        "room": rid.split("__")[0],
                        "w": x[4 * i + 2],
                        "h": x[4 * i + 3],
                        "sda": float(np.mean((e >= 300.0).mean(axis=1) >= 0.5)),
                        "udi": float(((e >= 100.0) & (e <= 2000.0)).mean()),
                        "mean_lux": float(e.mean()),
                    }
                )
    print(item["name"], len(geometry), "geometries", flush=True)
    return rows, geometry


def main(corpus_path: str, out_dir: str, count: int) -> None:
    """Label the corpus and write ``labels.csv`` and ``geometry.pkl``."""
    corpus = [c for c in pickle.loads(Path(corpus_path).read_bytes()) if c["certified"]]
    start = time.time()
    skies = {(c, a): an.sky_matrix(c, -float(a)) for c in an.CLIMATES for a in AZIMUTHS}
    print(len(skies), "sky matrices", round(time.time() - start, 1), "s", flush=True)
    with Pool(4) as pool:
        results = pool.map(label_house, [(k, c, count, skies) for k, c in enumerate(corpus)])
    rows = [r for part, _ in results for r in part]
    geometry = [g for _, part in results for g in part]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "labels.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (out / "geometry.pkl").write_bytes(pickle.dumps(geometry))
    print(len(rows), "rows", len(geometry), "geometries", round(time.time() - start), "s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 3)
