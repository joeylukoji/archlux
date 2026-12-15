"""One active-learning campaign on two-room plans (``experiments/j6_active.py``).

Milestone 6 review. A campaign draws its pool, independent calibration set, hold-out
set and optimizer reference from named sub-seeds of its own seed (no stream shared
between campaigns, AUDIT.md Q-M5), starts a :class:`~archlux.light.base.DenseSurrogate`
from the same six labelled plans whatever the strategy, then spends a fixed budget of
simulations. Its measure is the final conformal interval width: narrower is better.
"""

from __future__ import annotations

import numpy as np

from archlux.active import Loop
from archlux.active.selection import AcquisitionStrategy
from archlux.data.synthetic import two_room_vectors
from archlux.errors import InvariantViolation
from archlux.light.base import DenseSurrogate
from archlux.light.protocol import Surrogate
from archlux.seeds import derive

__all__ = ["campaign_width"]

_CENTRE = np.array([0, 0, 6, 4.5, 6, 0, 6, 4.5])
"""Two equal rooms side by side: the plans the optimizer reference scatters around."""


def campaign_width(acquire: AcquisitionStrategy, oracle: Surrogate, seed: int) -> float:
    """Final interval width of one campaign of 24 simulations, in batches of 4.

    Parameters
    ----------
    acquire : AcquisitionStrategy
        The strategy under test (for example :class:`archlux.active.RandomStrategy`).
    oracle : Surrogate
        The simulator that labels the acquired plans.
    seed : int
        Seed of the campaign; every draw uses a named sub-seed of it, so two strategies
        run with the same seed see the same pool, sets and starting network.

    Returns
    -------
    float
        ``ActiveReport.final_interval_width``, with an independent calibration set.
    """
    pool, pool_o = two_room_vectors(48, seed=derive(seed, "pool"))
    calib, calib_o = two_room_vectors(16, seed=derive(seed, "calibration"))
    hold, hold_o = two_room_vectors(30, seed=derive(seed, "holdout"))
    rng = np.random.default_rng(derive(seed, "reference"))
    reference = [_CENTRE + rng.normal(0, 0.05, 8) for _ in range(10)]
    net = DenseSurrogate()  # same six starting labels for both strategies
    ys = np.array([oracle.evaluate(x, o) for x, o in zip(pool[:6], pool_o[:6], strict=True)])
    net.fit(pool[:6], ys, pool_o[:6], seed=derive(seed, "init"), epochs=25, lr=0.12)
    loop = Loop(net, oracle, acquire, budget=24, batch=4, seed=seed)
    report = loop.run(
        list(pool),
        list(pool_o),
        optimizer_reference=reference,
        holdout=list(hold),
        holdout_orientations=list(hold_o),
        calibration=list(calib),
        calibration_orientations=list(calib_o),
    )
    if not report.independent_calibration:  # a protocol check, kept under python -O
        raise InvariantViolation(("the calibration set is not independent",))
    return report.final_interval_width
