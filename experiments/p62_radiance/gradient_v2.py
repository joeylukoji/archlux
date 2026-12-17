"""Gradient validation against Radiance, v2: a differentiable physical reference.

v1 (gradient_v1.py) showed Radiance's own finite-difference gradient was not
reproducible between two plans 3 % apart (cosine -0.78 .. 0.90), so no model could be
judged against it. Three discontinuities were the cause, each removed here:

1. sensor count: ``sensor_grid`` uses ``int(w // 0.5)`` cells, so a 10 cm move adds or
   drops a sensor row. Here the per-room counts are frozen at the unperturbed plan.
2. sun patch: the clear sky with sun (``+s``) at one instant moves a sharp patch across
   the work plane. Here a CIE overcast sky (``-c``): the daylight-factor regime that sDA
   proxies, smooth in the geometry.
3. step: 0.10 m is within the ambient-cache noise; here 0.25 m, and the centre run is
   kept to estimate the noise floor (second difference) per coordinate.

Usage: python gradient_v2.py OUT_DIR   (resumable cache)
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
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gradient_v1 as v1  # noqa: E402
import numpy as np  # noqa: E402

STEP = 0.25
WORKERS = 4  # the machine ran out of memory with 8 workers + the session
GRID = 0.5


def frozen_counts(x: np.ndarray) -> list[tuple[int, int]]:
    r = x.reshape(-1, 4)
    return [(max(int(w // GRID), 1), max(int(h // GRID), 1)) for _, _, w, h in r]


def measure(task):
    from gradient_doe import base_plan

    import archlux.light.radiance as rad
    from archlux.light.reference import ReferenceUnavailable
    from archlux.light.three_states import facade_glazing
    from archlux.types import Orientation

    geo, az, p, i, sgn = task
    x0 = v1.test_points(geo)[p]
    counts = frozen_counts(x0)

    def sensor_grid(x, orientation, settings):
        rows, owner = [], []
        for k, (rx, ry, w, h) in enumerate(rad._rooms(x)):
            nx, ny = counts[k]
            for px in rx + (np.arange(nx) + 0.5) * (w / nx):
                for py in ry + (np.arange(ny) + 0.5) * (h / ny):
                    rows.append((px, py, settings.work_plane, 0.0, 0.0, 1.0))
                    owner.append(k)
        pts = rad._rotate(np.array(rows, float).reshape(-1, 6), orientation)
        return pts, np.array(owner, int)

    rad.sensor_grid = sensor_grid
    x = x0.copy()
    if i >= 0:
        x[i] += sgn * STEP
    ref = rad.RadianceReference(settings=rad.RadianceSettings(sky="-c"))
    glazing = facade_glazing(v1.outline_of(base_plan(geo)))
    err = ""
    for attempt in range(3):
        try:
            return task, float(ref.measure(x, Orientation(deg=az), glazing=glazing).value), ""
        except ReferenceUnavailable as exc:
            err = str(exc)
            time.sleep(1.0 + attempt)
    return task, None, err


def tasks():
    out = []
    for geo in v1.GEOMETRIES:
        dim = len(v1.test_points(geo)[0])
        for az, p in itertools.product(v1.AZIMUTHS, range(v1.POINTS_PER_CELL)):
            out.append((geo, az, p, -1, 0))
            for i in range(dim):
                out += [(geo, az, p, i, +1), (geo, az, p, i, -1)]
    return out


def run_radiance(out: Path):
    cache = out / "runs.jsonl"
    done = {}
    if cache.exists():
        for line in cache.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["lux"] is not None:
                done[tuple(r["task"])] = r["lux"]
    todo = [t for t in tasks() if t not in done]
    print(f"{len(todo)} runs to do ({len(done)} cached)", flush=True)
    with (
        ProcessPoolExecutor(WORKERS, max_tasks_per_child=20) as pool,
        cache.open("a", encoding="utf-8") as f,
    ):
        futs = [pool.submit(measure, t) for t in todo]
        for k, fut in enumerate(as_completed(futs), 1):
            task, lux, err = fut.result()
            if lux is not None:
                done[task] = lux
            f.write(json.dumps({"task": list(task), "lux": lux, "error": err}) + "\n")
            f.flush()
            if k % 25 == 0 or k == len(todo):
                print(f"  {k}/{len(todo)}", flush=True)
    return done


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    run_radiance(out)
    import gradient_analyze as analyze_radiance

    analyze_radiance.main(out / "runs.jsonl", STEP, out)
