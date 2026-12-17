"""Compare candidate fixes for the DenseSurrogate gradient on sign agreement AND held-out RMSE.

Candidates (all generic, none encodes knowledge of the oracle):
  baseline  : current DenseSurrogate
  base_only : rescaled analytic, no residual network (reference point)
  l2        : weight decay on the residual network
  ens5      : bagged ensemble of 5 networks (averaging cuts gradient variance)
  shrink    : residual scaled by alpha in [0,1] chosen on a held-out split
  ens5_l2   : ensemble + weight decay
  jitter    : input-noise training (Gaussian noise on normalized features = Tikhonov smoothing)
"""

from __future__ import annotations

import itertools
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("OMP_NUM_THREADS", "1")
SCRATCH = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRATCH)

import numpy as np  # noqa: E402

from archlux.light.base import DenseSurrogate, _huber_derivative, descriptors  # noqa: E402


class TunedDense(DenseSurrogate):
    """DenseSurrogate with weight decay, input jitter and residual shrinkage."""

    def __init__(self, decay: float = 0.0, jitter: float = 0.0, shrink: bool = False):
        self.decay, self.jitter, self.shrink, self.alpha = decay, jitter, shrink, 1.0

    def evaluate(self, x, orientation, *, glazing=None):
        if self.alpha == 1.0 or self.W1 is None:
            return super().evaluate(x, orientation, glazing=glazing)
        base = DenseSurrogate.evaluate(_BaseView(self), x, orientation, glazing=glazing)
        full = super().evaluate(x, orientation, glazing=glazing)
        return base + self.alpha * (full - base)

    def fit(self, xs, ys, orientations, *, seed, epochs=120, lr=0.08, glazing=None):
        if self.shrink:  # pick alpha on a 25 % hold-out, then refit on everything
            rng = np.random.default_rng(seed + 10_000)
            idx = rng.permutation(len(xs))
            cut = max(1, len(xs) // 4)
            ho, tr = idx[:cut], idx[cut:]
            probe = TunedDense(self.decay, self.jitter, shrink=False)
            probe.fit(
                tuple(xs[i] for i in tr),
                np.asarray(ys)[tr],
                tuple(orientations[i] for i in tr),
                seed=seed,
                epochs=epochs,
                lr=lr,
            )
            bv = _BaseView(probe)
            b = np.array([DenseSurrogate.evaluate(bv, xs[i], orientations[i]) for i in ho])
            f = np.array([DenseSurrogate.evaluate(probe, xs[i], orientations[i]) for i in ho])
            y = np.asarray(ys)[ho]
            r, d = y - b, f - b
            alpha = float(np.clip(r @ d / max(d @ d, 1e-12), 0.0, 1.0))
            self._fit(xs, ys, orientations, seed=seed, epochs=epochs, lr=lr)
            self.alpha = alpha
            return
        self._fit(xs, ys, orientations, seed=seed, epochs=epochs, lr=lr)

    def _fit(self, xs, ys, orientations, *, seed, epochs, lr):
        # Same as DenseSurrogate.fit, plus decay and jitter in the SGD loop.
        from archlux.light.base import _EPS, _analytic

        analytic = _analytic(self.target_indicator)
        raw = np.array(
            [float(analytic.evaluate(x, o)) for x, o in zip(xs, orientations, strict=False)]
        )
        tgt = np.asarray(ys, dtype=float).ravel()
        if float(np.var(raw)) > _EPS:
            s, c = np.polyfit(raw, tgt, 1)
            self.base_scale, self.base_offset = float(s), float(c)
        else:
            self.base_scale, self.base_offset = 0.0, float(np.mean(tgt))
        res = tgt - (self.base_scale * raw + self.base_offset)
        feats = np.stack([descriptors(x, o, None) for x, o in zip(xs, orientations, strict=False)])
        self.mu, self.sigma = feats.mean(0), feats.std(0)
        self.sigma[self.sigma < _EPS] = 1.0
        feats = (feats - self.mu) / self.sigma
        self.mu_y, self.sigma_y = float(np.mean(res)), max(float(np.std(res)), _EPS)
        targets = (res - self.mu_y) / self.sigma_y
        rng = np.random.default_rng(seed)
        dim, k = feats.shape[1], self.width
        self.W1 = rng.normal(0, 1 / math.sqrt(dim), (dim, k))
        self.b1 = np.zeros(k)
        self.W2 = rng.normal(0, 1 / math.sqrt(k), (k, k))
        self.b2 = np.zeros(k)
        self.W3 = rng.normal(0, 1 / math.sqrt(k), k)
        self.b3 = 0.0
        keep = 1.0 - lr * self.decay
        for _ in range(epochs):
            for i in rng.permutation(feats.shape[0]):
                feat = feats[i] + (rng.normal(0, self.jitter, dim) if self.jitter else 0.0)
                y_hat, h1, h2 = self._forward(feat)
                d_y = _huber_derivative(y_hat - float(targets[i]))
                d_h2 = d_y * self.W3 * (1 - h2 * h2)
                d_h1 = (d_h2 @ self.W2.T) * (1 - h1 * h1)
                if self.decay:
                    self.W1 *= keep
                    self.W2 *= keep
                    self.W3 *= keep
                self.W3 -= lr * d_y * h2
                self.b3 -= lr * d_y
                self.W2 -= lr * np.outer(h1, d_h2)
                self.b2 -= lr * d_h2
                self.W1 -= lr * np.outer(feat, d_h1)
                self.b1 -= lr * d_h1


class _BaseView(DenseSurrogate):
    """The rescaled analytic base of a fitted model, without its network."""

    def __init__(self, m):
        self.base_scale, self.base_offset = m.base_scale, m.base_offset


class Ensemble:
    target_indicator = "sDA"
    indicator = "sDA"

    def __init__(self, k: int, make):
        self.k, self.make, self.members = k, make, []

    def fit(self, xs, ys, orientations, *, seed, epochs, lr):
        rng = np.random.default_rng(seed + 777)
        ys = np.asarray(ys)
        for j in range(self.k):
            idx = rng.integers(0, len(xs), len(xs))  # bootstrap
            m = self.make()
            m.fit(
                tuple(xs[i] for i in idx),
                ys[idx],
                tuple(orientations[i] for i in idx),
                seed=seed * 31 + j,
                epochs=epochs,
                lr=lr,
            )
            self.members.append(m)

    def evaluate(self, x, orientation, *, glazing=None):
        return float(np.mean([m.evaluate(x, orientation) for m in self.members]))

    def gradient(self, x, orientation, *, glazing=None):
        return np.mean([m.gradient(x, orientation) for m in self.members], axis=0)

    def uncertainty(self, x, orientation, *, glazing=None):
        return 0.0


CANDIDATES = {
    "baseline": lambda: DenseSurrogate(),
    "base_only": None,
    "l2": lambda: TunedDense(decay=1e-2),
    "jitter": lambda: TunedDense(jitter=0.3),
    "shrink": lambda: TunedDense(shrink=True),
    "ens5": lambda: Ensemble(5, DenseSurrogate),
    "ens5_l2": lambda: Ensemble(5, lambda: TunedDense(decay=1e-2)),
    "ens5_shrink": lambda: Ensemble(5, lambda: TunedDense(shrink=True)),
}


def run(args):
    name, geo, n, lr, seed = args
    from gradient_doe import base_plan, sample_plan

    from archlux.light.split_flux import SplitFluxOracle
    from archlux.light.validation import validate_gradient
    from archlux.types import Orientation

    rng = np.random.default_rng([seed, n, int(lr * 1000), hash(geo) % 997])
    b, sim = base_plan(geo), SplitFluxOracle()
    xs = [sample_plan(b, rng) for _ in range(n)]
    oris = [Orientation(deg=float(rng.uniform(0, 360))) for _ in xs]
    ys = np.array([sim.evaluate(x, o) for x, o in zip(xs, oris, strict=False)])
    tx = [sample_plan(b, rng) for _ in range(200)]
    to = [Orientation(deg=float(rng.uniform(0, 360))) for _ in tx]
    ty = np.array([sim.evaluate(x, o) for x, o in zip(tx, to, strict=False)])
    if name == "base_only":
        ref = DenseSurrogate()
        ref.fit(tuple(xs), ys, tuple(oris), seed=seed, epochs=0, lr=lr)
        model = _BaseView(ref)
    else:
        model = CANDIDATES[name]()
        model.fit(tuple(xs), ys, tuple(oris), seed=seed, epochs=150, lr=lr)
    ori = Orientation(deg=float(rng.uniform(0, 360)))
    pts = np.stack([sample_plan(b, rng) for _ in range(6)])
    rep = validate_gradient(model, pts, ori, seed=seed, reference=sim, sign_threshold=0.0)
    rmse = float(
        np.sqrt(
            np.mean(
                (np.array([model.evaluate(x, o) for x, o in zip(tx, to, strict=False)]) - ty) ** 2
            )
        )
    )
    return {
        "cand": name,
        "geometry": geo,
        "n": n,
        "lr": lr,
        "seed": seed,
        "sign": rep.sign_agreement,
        "cos": rep.mean_cosine,
        "rmse": rmse,
        "passed": rep.sign_agreement > 0.80,
    }


def main():
    names = sys.argv[2].split(",") if len(sys.argv) > 2 else list(CANDIDATES)
    seeds = int(sys.argv[3]) if len(sys.argv) > 3 else 10
    jobs = list(
        itertools.product(
            names,
            ("split2", "t2", "t3_load_bearing", "generated"),
            (36, 400),
            (0.03, 0.2),
            range(seeds),
        )
    )
    with ProcessPoolExecutor(os.cpu_count()) as pool, open(sys.argv[1], "w") as f:
        for r in pool.map(run, jobs, chunksize=2):
            f.write(json.dumps(r) + "\n")
    import pandas as pd

    df = pd.read_json(sys.argv[1], lines=True)
    print(
        df.groupby("cand")
        .agg(
            pass_rate=("passed", "mean"),
            sign_mean=("sign", "mean"),
            sign_min=("sign", "min"),
            cos=("cos", "mean"),
            rmse=("rmse", "median"),
        )
        .sort_values("pass_rate")
        .to_string()
    )


if __name__ == "__main__":
    main()
