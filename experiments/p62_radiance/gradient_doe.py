"""Factorial experiment on the gradient checkpoint (MILESTONE-4 §7).

Factors: geometry family x n training samples x epochs x lr, SEEDS replicates per cell.
Within a cell only the seed changes, so cells are directly comparable.

Usage: python gradient_doe.py OUT.jsonl [SEEDS]
"""

from __future__ import annotations

import itertools
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

REPO = Path(r"C:\Users\Joy\Desktop\archlux")
GEOMETRIES = ("split2", "t2", "t3_load_bearing", "generated")
NS = (36, 100, 400)
EPOCHS = (40, 150, 300)
LRS = (0.03, 0.1, 0.2)
N_TEST_POINTS = 6
JITTER = 0.08  # relative perturbation of each room field around the base plan


def base_plan(geometry: str):
    import numpy as np

    if geometry == "split2":  # the original checkpoint geometry, c = 6
        return np.array([0.0, 0.0, 6.0, 4.5, 6.0, 0.0, 6.0, 4.5])
    data = json.loads((REPO / "examples" / f"{geometry}.json").read_text(encoding="utf-8"))
    return np.array([v for r in data["rooms"] for v in (r["x"], r["y"], r["w"], r["h"])], float)


def sample_plan(base, rng):
    """Perturb positions and sizes; sizes stay strictly positive."""
    import numpy as np

    scale = np.maximum(np.abs(base), 1.0)
    x = base + rng.normal(0.0, JITTER, base.size) * scale
    x[2::4] = np.maximum(x[2::4], 0.5)
    x[3::4] = np.maximum(x[3::4], 0.5)
    return x


def run_cell(geometry: str, n: int, epochs: int, lr: float, seed: int) -> dict:
    import numpy as np

    from archlux.light.base import DenseSurrogate
    from archlux.light.split_flux import SplitFluxOracle
    from archlux.light.validation import validate_gradient
    from archlux.types import Orientation

    rng = np.random.default_rng([seed, n, epochs, int(lr * 1000), GEOMETRIES.index(geometry)])
    base = base_plan(geometry)
    sim = SplitFluxOracle()
    t0 = time.perf_counter()
    xs, oris = [], []
    for _ in range(n):
        xs.append(sample_plan(base, rng))
        oris.append(Orientation(deg=float(rng.uniform(0.0, 360.0))))
    ys = np.array([sim.evaluate(x, o) for x, o in zip(xs, oris, strict=False)])
    dense = DenseSurrogate()
    dense.fit(tuple(xs), ys, tuple(oris), seed=seed, epochs=epochs, lr=lr)
    ori = Orientation(deg=float(rng.uniform(0.0, 360.0)))
    pts = np.stack([sample_plan(base, rng) for _ in range(N_TEST_POINTS)])
    rep = validate_gradient(dense, pts, ori, seed=seed, reference=sim, sign_threshold=0.0)
    return {
        "geometry": geometry,
        "dim": int(base.size),
        "n": n,
        "epochs": epochs,
        "lr": lr,
        "seed": seed,
        "sign_agreement": float(rep.sign_agreement),
        "mean_cosine": float(rep.mean_cosine),
        "passed": float(rep.sign_agreement) > 0.80,
        "seconds": time.perf_counter() - t0,
    }


def main() -> None:
    out = Path(sys.argv[1])
    seeds = int(sys.argv[2]) if len(sys.argv) > 2 else 30
    done = set()
    if out.exists():  # resumable: skip cells already written
        for line in out.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if "error" not in r:
                done.add((r["geometry"], r["n"], r["epochs"], r["lr"], r["seed"]))
    jobs = [
        j for j in itertools.product(GEOMETRIES, NS, EPOCHS, LRS, range(seeds)) if j not in done
    ]
    print(
        f"{len(jobs)} tasks to run ({len(done)} already done), {os.cpu_count()} workers", flush=True
    )
    t0, errors = time.time(), 0
    with ProcessPoolExecutor(os.cpu_count()) as pool, out.open("a", encoding="utf-8") as f:
        futs = {pool.submit(run_cell, *j): j for j in jobs}
        for i, fut in enumerate(as_completed(futs), 1):
            try:
                rec = fut.result()
            except Exception as exc:
                g, n, e, lr, s = futs[fut]
                rec = {"geometry": g, "n": n, "epochs": e, "lr": lr, "seed": s, "error": repr(exc)}
                errors += 1
            f.write(json.dumps(rec) + "\n")
            if i % 100 == 0 or i == len(jobs):
                f.flush()
                print(f"{i}/{len(jobs)}  {time.time() - t0:.0f}s  errors={errors}", flush=True)


if __name__ == "__main__":
    main()
