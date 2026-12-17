"""Room-level Frank-Wolfe, judged by annual Radiance, with the minimum dimensions watched.

For each certified house and azimuth, from the certified plan, four objectives within
the same legal domain (frozen contacts, inner area chords, 1.5 m budget):

- ``A_old_sum``: ``SplitFluxOracle``, plan sum (the objective of the article);
- ``B_facade_sum``: ``FacadeFluxOracle`` with the climate's calibrated facing weights,
  plan sum (``Σ DF_i a_i``);
- ``C_facade_softmin``: smooth minimum ``-τ log Σ exp(-DF_i / τ)`` over the **lit**
  rectangles (those with a window): the worst-lit room drives the step;
- ``D_softmin_guarded``: ``C`` plus a smooth guard that keeps every rectangle away from
  its floors, ``-μ Σ κ softplus((m - s) / κ)`` for its area (``m`` = 1.15 × its minimum
  share) and its short side (``m`` = 0.90 m, a usable corridor).

Each result is simulated (daylight coefficients, the climate's TMY3 sky, the azimuth)
and compared with the start: area-weighted mean sDA, sDA of the worst lit room, rooms
that gain or lose, rectangles saturated at their minimum area, rectangles narrower than
0.90 m, displacement.

Usage: python lab/p67_annual/optimise.py CORPUS.pkl VALIDATION_DIR OUT_DIR [N_HOUSES]
"""

from __future__ import annotations

import csv
import math
import pickle
import sys
import warnings
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import annual as an
from domain import build as domain_build
from validate import basis

from archlux.geom.polytope import (
    devectorize,
)
from archlux.light.facade_flux import FacadeFluxOracle
from archlux.light.room_features import assign_openings, room_features
from archlux.light.split_flux import SplitFluxOracle
from archlux.solve.frank_wolfe import frank_wolfe
from archlux.types import Orientation

AZIMUTHS = (0, 180)
BUDGET_M = 1.5
TAU = 0.25  # DF points
MU, KAPPA = 2.0, 0.05
CORRIDOR_M = 0.90


def guard(x, floors):
    """``-μ Σ κ softplus((m - s) / κ)`` on the short side (m = 0.90 m) and area (m = floor)."""
    rows = np.asarray(x, dtype=float).reshape(-1, 4)
    w, h = rows[:, 2], rows[:, 3]
    value, grad = 0.0, np.zeros_like(rows)
    for side, partner, col in ((w, h, 2), (h, w, 3)):
        u = (CORRIDOR_M - np.minimum(w, h)) / KAPPA
        short = side <= partner
        value -= MU * KAPPA * np.sum(np.logaddexp(0, u) * short) / 2
        grad[:, col] += MU / (1 + np.exp(-u)) * short / 2
        a = (floors - w * h) / (KAPPA * floors)
        value -= MU * KAPPA * np.sum(np.logaddexp(0, a)) / 2
        grad[:, col] += MU / (1 + np.exp(-a)) * partner / floors
    return value, grad.ravel()


class LearnedSoftMin:
    """Smooth minimum of the learned annual sDA over lit rectangles, guarded.

    The model is the hybrid ensemble of ``validate.py`` trained without the house's
    template; its gradient is a central finite difference (step 1 mm).
    """

    indicator = "sDA"

    def __init__(self, model, lit: np.ndarray, floors: np.ndarray, tau: float = 0.05):
        self.model, self.lit, self.floors, self.tau = model, lit, floors, tau

    def evaluate(self, x, orientation, *, glazing=None) -> float:
        x = np.asarray(x, dtype=float)
        feats = np.hstack([room_features(x, orientation, glazing), basis(x, orientation, glazing)])
        z = -self.model.predict(feats)[self.lit] / self.tau
        top = z.max()
        soft = -self.tau * (top + math.log(np.exp(z - top).sum()))
        return soft + guard(x, self.floors)[0]

    def gradient(self, x, orientation, *, glazing=None) -> np.ndarray:
        x = np.asarray(x, dtype=float)
        grad = np.zeros_like(x)
        for k in range(x.size):
            e = np.zeros_like(x)
            e[k] = 1e-3
            up = self.evaluate(x + e, orientation, glazing=glazing)
            down = self.evaluate(x - e, orientation, glazing=glazing)
            grad[k] = (up - down) / 2e-3
        return grad

    def uncertainty(self, x, orientation, *, glazing=None) -> float:
        return 0.0


class SoftMinLit:
    """Smooth minimum of the facade DF over lit rectangles, optionally guarded."""

    indicator = "sDA"

    def __init__(self, oracle: FacadeFluxOracle, lit: np.ndarray, floors: np.ndarray | None):
        self.oracle, self.lit, self.floors = oracle, lit, floors

    def _parts(self, x, orientation, glazing):
        df = self.oracle.daylight_factors(x, orientation, glazing=glazing)[self.lit]
        z = -df / TAU
        top = z.max()
        weights = np.exp(z - top)
        value = -TAU * (top + math.log(weights.sum()))
        return value, weights / weights.sum()

    def _guard(self, x):
        return guard(x, self.floors)

    def evaluate(self, x, orientation, *, glazing=None) -> float:
        value = self._parts(x, orientation, glazing)[0]
        return value + (self._guard(x)[0] if self.floors is not None else 0.0)

    def gradient(self, x, orientation, *, glazing=None) -> np.ndarray:
        _, p = self._parts(x, orientation, glazing)
        jac = self.oracle.gradient_rooms(x, orientation, glazing=glazing)
        rows = np.asarray(x, dtype=float).reshape(-1, 4)
        area = rows[:, 2] * rows[:, 3]
        # d DF_i = (d c_i - DF_i d a_i) / a_i, c_i = DF_i a_i
        df = self.oracle.daylight_factors(x, orientation, glazing=glazing)
        grad = np.zeros(rows.size)
        for weight, i in zip(p, np.flatnonzero(self.lit), strict=True):
            d = jac[i].copy()
            d[4 * i + 2] -= df[i] * rows[i, 3]
            d[4 * i + 3] -= df[i] * rows[i, 2]
            grad += weight * d / area[i]
        return grad + (self._guard(x)[1] if self.floors is not None else 0.0)

    def uncertainty(self, x, orientation, *, glazing=None) -> float:
        return 0.0


def setup(item: dict):
    """Legal domain of the house (facades pinned), start point, minimum-area shares."""
    return domain_build(item)


def rows_of(plan) -> np.ndarray:
    return np.array([v for r in plan.rooms for v in (r.x, r.y, r.w, r.h)], dtype=float)


def judge(x: np.ndarray, glazing, ids, climate: str, azimuth: int, floors: np.ndarray) -> dict:
    """Annual sDA of every rectangle and the saturation counts of a geometry."""
    dc, owner = an.daylight_coefficients(x, glazing)
    lux = an.illuminance(dc, an.sky_matrix(climate, -float(azimuth)))
    sda = np.array(
        [
            np.mean((lux[owner == i] >= 300).mean(axis=1) >= 0.5) if np.any(owner == i) else 0.0
            for i in range(len(ids))
        ]
    )
    rows = x.reshape(-1, 4)
    area = rows[:, 2] * rows[:, 3]
    return {
        "sda": sda,
        "area": area,
        "at_min_area": int(np.sum(area <= 1.02 * floors)),
        "narrow": int(np.sum(np.minimum(rows[:, 2], rows[:, 3]) < CORRIDOR_M - 1e-6)),
    }


def run_house(args) -> list[dict]:
    item, by_climate = args
    warnings.filterwarnings("ignore")
    try:
        plan, ctx, base, x0, domain, shares = setup(item)
    except Exception as error:
        print(item["name"], "no domain:", type(error).__name__, flush=True)
        return []
    ids = [r.id for r in plan.rooms]
    order = {rid: k for k, rid in enumerate(ids)}
    glazing = item["glazing"]
    floors = np.array([shares.get(rid, 0.0) for rid in ids]) + 1e-6
    out = []
    for azimuth in AZIMUTHS:
        o = Orientation(float(azimuth))
        start_rows = rows_of(plan)
        lit = np.zeros(len(ids), bool)
        for a in assign_openings(start_rows, glazing):
            lit[a.room] = True
        for climate, fold in by_climate.items():
            facade = FacadeFluxOracle(facing_weights=tuple(fold["facade_weights"]))
            objectives = {
                "A_old_sum": SplitFluxOracle(),
                "B_facade_sum": facade,
                "C_facade_softmin": SoftMinLit(facade, lit, None),
                "D_softmin_guarded": SoftMinLit(facade, lit, floors * 1.15),
                "E_learned_guarded": LearnedSoftMin(fold["hybrid"], lit, floors * 1.15),
            }
            ref = judge(start_rows, glazing, ids, climate, azimuth, floors)
            for name, objective in objectives.items():
                try:
                    result = frank_wolfe(
                        domain, objective, o, x0, glazing=glazing, budget=BUDGET_M, max_iter=40
                    )
                except Exception as error:
                    print(item["name"], name, "FW failed:", type(error).__name__, flush=True)
                    continue
                new = replace(devectorize(result.x, plan, base.index), outline=ctx.outline)
                x = rows_of(new)
                assert [r.id for r in new.rooms] == ids and order
                res = judge(x, glazing, ids, climate, azimuth, floors)
                out.append(
                    summarise(item["name"], azimuth, climate, name, ref, res, lit, x - start_rows)
                )
    print(item["name"], len(out), "runs", flush=True)
    return out


def summarise(house, azimuth, climate, name, ref, res, lit, dx) -> dict:
    def mean_sda(r):
        return float(np.sum(r["sda"] * r["area"]) / np.sum(r["area"]))

    def worst(r):
        return float(r["sda"][lit].min()) if lit.any() else float("nan")

    return {
        "house": house,
        "azimuth": azimuth,
        "climate": climate,
        "objective": name,
        "mean_sda_before": mean_sda(ref),
        "mean_sda_after": mean_sda(res),
        "worst_lit_before": worst(ref),
        "worst_lit_after": worst(res),
        "lit_area_sda_before": float(
            np.sum((ref["sda"] * ref["area"])[lit]) / np.sum(ref["area"][lit])
        ),
        "lit_area_sda_after": float(
            np.sum((res["sda"] * res["area"])[lit]) / np.sum(res["area"][lit])
        ),
        "rooms_up": int(np.sum(res["sda"][lit] > ref["sda"][lit] + 0.02)),
        "rooms_down": int(np.sum(res["sda"][lit] < ref["sda"][lit] - 0.02)),
        "at_min_area_before": ref["at_min_area"],
        "at_min_area_after": res["at_min_area"],
        "narrow_before": ref["narrow"],
        "narrow_after": res["narrow"],
        "displacement_m": float(np.abs(dx).sum()),
    }


def positive(w) -> list[float]:
    """Facing weights scaled to ``a0 = 1``, clipped so that every weight stays positive."""
    a0, a1, a2 = 1.0, float(w[1]) / float(w[0]), float(w[2]) / float(w[0])
    room = 0.95 / max(abs(a1) + abs(a2), 0.95)
    return [a0, a1 * room, a2 * room]


def main(corpus_path: str, validation_dir: str, out_dir: str, n: int) -> None:
    """Run every house; the models of a house are those trained without its template."""
    corpus = [c for c in pickle.loads(Path(corpus_path).read_bytes()) if c["certified"]][:n]
    models = pickle.loads((Path(validation_dir) / "models.pkl").read_bytes())
    jobs = []
    for item in corpus:
        template = item["name"].rsplit("_", 2)[0]
        by_climate = {
            c: {
                **models[(c, template)],
                "facade_weights": positive(models[(c, template)]["facade_weights"]),
            }
            for c in an.CLIMATES
        }
        jobs.append((item, by_climate))
    with Pool(4) as pool:
        results = pool.map(run_house, jobs)
    rows = [r for part in results for r in part]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "runs.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), "runs")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 10**6)
