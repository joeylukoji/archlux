"""j4_reliability's Frank-Wolfe before/after, for several objectives on the same 16 plans.
Realised gain is measured by the oracle. Usage: fw_bench.py [models...]"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from candidates import TunedDense

import archlux as ax
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.base import DenseSurrogate
from archlux.light.split_flux import SplitFluxOracle
from archlux.light.tokens import plan_to_vector

ORACLE = SplitFluxOracle()
OUTLINE = ((0.0, 0.0), (12.0, 0.0), (12.0, 4.5), (0.0, 4.5))


def setup(seed=17):
    rng = np.random.default_rng(seed)

    def draw(n):
        xs = [np.array([0.0, 0.0, c, 4.5, c, 0.0, 12.0 - c, 4.5]) for c in rng.uniform(4, 8, n)]
        return xs, [ax.Orientation(float(d)) for d in rng.uniform(0.0, 360.0, n)]

    return draw(36), draw(80)


def build(name, tx, to, seed=17):
    ty = np.array([ORACLE.evaluate(x, o) for x, o in zip(tx, to, strict=False)])
    if name == "oracle":
        return ORACLE
    if name == "analytic":
        return AnalyticSurrogate()
    m = (
        {"old": TunedDense(), "new": DenseSurrogate()}[name]
        if name in ("old", "new")
        else MODELS[name]()
    )
    m.fit(tuple(tx), ty, tuple(to), seed=seed, epochs=40, lr=0.12)
    return m


MODELS = {}


def run(obj, test_x, test_o, k_max=16):
    gains, moves = [], []
    for k in range(k_max):
        x, deg = test_x[k], test_o[k].deg // 45 * 45
        rooms = tuple(
            ax.Room(id=f"r{i}", type="bedroom", x=x[4 * i], y=0.0, w=x[4 * i + 2], h=4.5)
            for i in (0, 1)
        )
        plan, ori = ax.Plan(rooms, (), (), OUTLINE), ax.Orientation(deg)
        ctx = ax.Context(
            structure=ax.Structure(()),
            orientation=ori,
            outline=OUTLINE,
            regulation=ax.Regulation((), 1.0),
        )
        before = plan_to_vector(ax.legalize(plan, ctx))
        after = plan_to_vector(ax.legalize(plan, ctx, objective=obj))
        b, a = ORACLE.evaluate(before, ori), ORACLE.evaluate(after, ori)
        gains.append(100 * (a - b) / abs(b))
        moves.append(float(np.abs(after - before).sum()))
    return np.array(gains), np.array(moves)


if __name__ == "__main__":
    (tx, to), (sx, so) = setup()
    for name in sys.argv[1:] or ["oracle", "analytic", "old", "new"]:
        g, mv = run(build(name, tx, to), sx, so)
        print(
            f"{name:12s} realised gain mean={g.mean():6.2f}% median={np.median(g):6.2f}% "
            f"neg={int((g < 0).sum()):2d}  move={mv.mean():5.1f} m"
        )
