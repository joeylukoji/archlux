"""Frank-Wolfe on a scalarised objective never leaves the valid plans (PLAN.md 6.1).

The scalarisation changes the direction, never the domain: whatever the scalarisation,
the azimuth and the plan, the result is certified valid, every room keeps the regulatory
minimum width, and the objective never decreases along the iterates.
"""

from __future__ import annotations

from dataclasses import replace
from itertools import pairwise

from hypothesis import given, settings, strategies as st

import archlux as ax
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.objective import Daylight
from archlux.light.scalarisation import Scalarisation
from archlux.light.split_flux import SplitFluxOracle
from archlux.types import Orientation, Plan
from tests.properties.strategies import DEFAULT_CONTEXT, DEFAULT_MIN_WIDTH, valid_plans

_SPECS = st.sampled_from(
    (
        Scalarisation("area_mean"),
        Scalarisation("soft_min", 0.05),
        Scalarisation("soft_min", 1.0),
        Scalarisation("share_above", 0.1, threshold=1.0),
    )
)


@settings(max_examples=25, deadline=None, derandomize=True)
@given(
    plan=valid_plans(depth=2),
    spec=_SPECS,
    oracle=st.sampled_from((AnalyticSurrogate(), SplitFluxOracle())),
    azimuth=st.sampled_from((0.0, 90.0, 180.0, 270.0)),
)
def test_a_scalarised_run_stays_valid(
    plan: Plan, spec: Scalarisation, oracle: AnalyticSurrogate, azimuth: float
) -> None:
    ctx = replace(DEFAULT_CONTEXT, orientation=Orientation(deg=azimuth))
    objective = Daylight(oracle, q_hat=0.0, pessimistic=False, scalarisation=spec)
    out, trace = ax.legalize_trace(plan, ctx, objective=objective, budget=2.0)
    assert out.certificate is not None
    assert out.certificate.geometry.valid
    assert min(min(r.w, r.h) for r in out.rooms) >= DEFAULT_MIN_WIDTH - 1e-6
    assert trace is not None
    for before, after in pairwise(trace.objectives):
        assert after >= before - 1e-9
