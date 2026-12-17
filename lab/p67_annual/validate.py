"""Old oracle, facade-aware oracle and per-room learned surrogate against annual Radiance.

Inputs: ``labels.csv`` and ``geometry.pkl`` of ``label.py``. Unit of prediction: one
rectangle of the decision vector (what the optimizer moves), for one climate and one
azimuth. Predictors:

- ``split_flux``: ``SplitFluxOracle.evaluate_rooms / area`` (window band on the "south
  facade" of every room, glazing ignored);
- ``facade``: ``FacadeFluxOracle.daylight_factors``, default facing weights;
- ``facade_cal``: the same with its three facing weights fitted per climate (least
  squares on the training templates, target the mean illuminance);
- ``learned``: ``RoomEnsemble`` on ``room_features`` (17 columns), per climate;
- ``hybrid``: the same ensemble with the three facade basis terms as extra columns.

Validation is **leave-one-template-out**: the houses of one template are the test set,
those of the next template calibrate the conformal step, the others train. Metrics on
the test template: mean within-plan Spearman (rooms of one plan x azimuth ranked
against each other: B7 puts 92.3 % of the variance inside the dwelling), pooled
Spearman, MAE of sDA for the models that predict it, split-conformal coverage and
half-width at 90 % for ``learned`` / ``hybrid``.

Usage: python lab/p67_annual/validate.py LABEL_DIR OUT_DIR
"""

from __future__ import annotations

import csv
import gzip
import json
import math
import pickle
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

from archlux.light.facade_flux import FacadeFluxOracle
from archlux.light.room_features import assign_openings, room_features
from archlux.light.room_model import PerceptronConfig, fit_room_ensemble
from archlux.light.split_flux import SplitFluxOracle
from archlux.types import Orientation

ALPHA = 0.10
CONFIG = PerceptronConfig(hidden=32, epochs=120)
MODELS: dict = {}
"""Hybrid ensemble and facade weights of each fold, keyed by ``(climate, test template)``."""
_SOUTH = -math.pi / 2


def basis(x: np.ndarray, orientation: Orientation, glazing) -> np.ndarray:
    """Per rectangle: ``gain / S × Σ A_k (1, cos δ_k, cos 2δ_k)``, the facade DF is linear in it."""
    rows = x.reshape(-1, 4)
    out = np.zeros((rows.shape[0], 3))
    for a in assign_openings(x, glazing):
        delta = a.facing + math.radians(orientation.deg) - _SOUTH
        area = a.width * a.height
        out[a.room] += area * np.array([1.0, math.cos(delta), math.cos(2 * delta)])
    w, h = rows[:, 2], rows[:, 3]
    surface = 2 * w * h + 2 * (w + h) * 2.70
    return out * (0.70 * 65.0 / 0.75) / surface[:, None]


def table(label_dir: Path) -> dict[str, np.ndarray]:
    """Join labels and per-rectangle predictors into flat columns."""
    geometry = {
        (g["house"], g["variant"]): g
        for g in pickle.loads((label_dir / "geometry.pkl").read_bytes())
    }
    old, facade = SplitFluxOracle(), FacadeFluxOracle()
    cache: dict[tuple, tuple] = {}
    cols: dict[str, list] = defaultdict(list)
    plain = label_dir / "labels.csv"
    source = plain if plain.exists() else label_dir / "labels.csv.gz"
    with gzip.open(source, "rt") if source.suffix == ".gz" else source.open() as f:
        for r in csv.DictReader(f):
            key = (r["house"], int(r["variant"]), int(r["azimuth"]))
            if key not in cache:
                g = geometry[key[:2]]
                x, o = g["x"], Orientation(float(key[2]))
                area = x[2::4] * x[3::4]
                cache[key] = (
                    old.evaluate_rooms(x, o) / area,
                    facade.daylight_factors(x, o, glazing=g["glazing"]),
                    room_features(x, o, g["glazing"]),
                    basis(x, o, g["glazing"]),
                )
            i = int(r["rect"])
            s, d, feat, b = cache[key]
            cols["split_flux"].append(s[i])
            cols["facade"].append(d[i])
            cols["features"].append(feat[i])
            cols["basis"].append(b[i])
            for name in ("house", "template", "climate", "room"):
                cols[name].append(r[name])
            cols["plan"].append(f"{key[0]}/{key[1]}/{key[2]}")
            for name in ("sda", "udi", "mean_lux"):
                cols[name].append(float(r[name]))
    return {k: np.asarray(v) for k, v in cols.items()}


def within_plan(plan: np.ndarray, y: np.ndarray, p: np.ndarray) -> float:
    """Mean Spearman over plans with at least 3 rooms and non-constant labels and predictions."""
    values = []
    for key in np.unique(plan):
        m = plan == key
        if m.sum() >= 3 and np.ptp(y[m]) > 0 and np.ptp(p[m]) > 0:
            values.append(spearmanr(y[m], p[m]).statistic)
    return float(np.mean(values)) if values else float("nan")


def conformal(cal_res: np.ndarray, test_res: np.ndarray) -> tuple[float, float]:
    """Split-conformal coverage and half-width at level ``1 - ALPHA``."""
    n = cal_res.size
    q = np.quantile(cal_res, min(1.0, math.ceil((n + 1) * (1 - ALPHA)) / n), method="higher")
    return float(np.mean(test_res <= q)), float(q)


def fold(t: dict, climate: str, test: str, cal: str, seed: int) -> dict:
    """Every predictor on one test template of one climate."""
    c = t["climate"] == climate
    te, ca = c & (t["template"] == test), c & (t["template"] == cal)
    tr = c & ~te & ~ca
    y, lux = t["sda"], t["mean_lux"]
    preds = {"split_flux": t["split_flux"], "facade": t["facade"]}
    coef, *_ = np.linalg.lstsq(t["basis"][tr], lux[tr], rcond=None)
    preds["facade_cal"] = t["basis"] @ coef
    out = {
        "climate": climate,
        "test": test,
        "n_test": int(te.sum()),
        "weights": (coef / coef[0]).tolist(),
    }
    hybrid = np.hstack([t["features"], t["basis"]])
    for name, feats in (("learned", t["features"]), ("hybrid", hybrid)):
        model = fit_room_ensemble(
            feats[tr], y[tr], t["house"][tr], seed=seed, n_members=3, config=CONFIG
        )
        p = model.predict(feats)
        preds[name] = p
        if name == "hybrid":
            MODELS[(climate, test)] = {"hybrid": model, "facade_weights": coef / coef[0]}
        cov, half = conformal(np.abs(y[ca] - p[ca]), np.abs(y[te] - p[te]))
        out[f"{name}_mae"] = float(np.mean(np.abs(y[te] - p[te])))
        out[f"{name}_coverage"], out[f"{name}_halfwidth"] = cov, half
    for name, p in preds.items():
        out[f"{name}_within_sda"] = within_plan(t["plan"][te], y[te], p[te])
        out[f"{name}_within_lux"] = within_plan(t["plan"][te], lux[te], p[te])
        out[f"{name}_pooled_sda"] = float(spearmanr(y[te], p[te]).statistic)
    return out


def main(label_dir: str, out_dir: str) -> None:
    """Run every fold, write ``folds.csv`` and ``summary.json``."""
    t = table(Path(label_dir))
    templates = sorted(set(t["template"]))
    rows = []
    for climate in sorted(set(t["climate"])):
        for k, test in enumerate(templates):
            cal = templates[(k + 1) % len(templates)]
            rows.append(fold(t, climate, test, cal, seed=k))
            print(
                json.dumps(
                    {k: (round(v, 3) if isinstance(v, float) else v) for k, v in rows[-1].items()}
                ),
                flush=True,
            )
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "models.pkl").write_bytes(pickle.dumps(MODELS))
    keys = [k for k in rows[0] if k != "weights"]
    with (out / "folds.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    summary = {}
    for climate in sorted(set(t["climate"])):
        sub = [r for r in rows if r["climate"] == climate]
        summary[climate] = {
            k: float(np.nanmean([r[k] for r in sub]))
            for k in keys
            if k not in ("climate", "test", "n_test")
        }
        summary[climate]["weights"] = np.mean([r["weights"] for r in sub], axis=0).tolist()
    summary["n_rows"] = int(t["sda"].size)
    summary["n_houses"] = len(set(t["house"]))
    summary["templates"] = templates
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
