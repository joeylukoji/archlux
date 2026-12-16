"""The scalarisation is checked at the door of ``legalize`` (PLAN.md 6.1).

Every refusal is an :class:`~archlux.errors.InvalidInput` that names the field and says
how to fix it, before any solving.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pytest

import archlux as ax
from archlux.errors import InvalidInput
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.objective import Daylight
from archlux.light.scalarisation import Scalarisation
from archlux.types import Orientation, Plan, Room
from tests.properties.strategies import DEFAULT_CONTEXT

PLAN = Plan(
    rooms=(
        Room(id="a", type="living_room", x=0.0, y=0.0, w=6.0, h=9.0),
        Room(id="b", type="bedroom", x=6.0, y=0.0, w=6.0, h=9.0),
    ),
    outline=DEFAULT_CONTEXT.outline,
)


@dataclass(frozen=True)
class _PlanOnly:
    """A surrogate with no per-room values."""

    indicator: str = "sDA"

    def evaluate(self, x: np.ndarray, orientation: Orientation, *, glazing: object = None) -> float:
        del orientation, glazing
        return float(np.sum(x))

    def gradient(
        self, x: np.ndarray, orientation: Orientation, *, glazing: object = None
    ) -> np.ndarray:
        del orientation, glazing
        return np.ones_like(x)

    def uncertainty(
        self, x: np.ndarray, orientation: Orientation, *, glazing: object = None
    ) -> float:
        del x, orientation, glazing
        return 0.1


def _refusal(objective: object) -> InvalidInput:
    with pytest.raises(InvalidInput) as caught:
        ax.legalize(PLAN, DEFAULT_CONTEXT, objective=objective, budget=1.0)  # type: ignore[arg-type]
    assert caught.value.field == "scalarisation"
    return caught.value


def _daylight(scalarisation: object, **kwargs: object) -> Daylight:
    options: dict[str, object] = {"q_hat": 0.0, "pessimistic": False} | kwargs
    return Daylight(AnalyticSurrogate(), scalarisation=scalarisation, **options)  # type: ignore[arg-type]


def test_an_unknown_name_is_refused_with_the_known_names() -> None:
    error = _refusal(_daylight("mean"))
    assert "'area_mean'" in str(error)
    assert "soft_min" in str(error)


def test_a_share_without_threshold_is_refused() -> None:
    error = _refusal(_daylight("share_above"))
    assert "threshold" in str(error)


@pytest.mark.parametrize("temperature", [0.0, -1.0, float("nan"), float("inf")])
def test_a_temperature_must_be_positive_and_finite(temperature: float) -> None:
    error = _refusal(_daylight(Scalarisation("soft_min", temperature)))
    assert "temperature" in str(error)


def test_a_threshold_must_be_finite() -> None:
    _refusal(_daylight(Scalarisation("share_above", threshold=float("nan"))))


def test_a_surrogate_without_room_values_is_refused() -> None:
    error = _refusal(Daylight(_PlanOnly(), q_hat=0.0, scalarisation="soft_min"))  # type: ignore[arg-type]
    assert "evaluate_rooms" in str(error)


def test_a_conformal_margin_cannot_be_mixed_with_a_scalarisation() -> None:
    error = _refusal(_daylight("soft_min", q_hat=1.0, pessimistic=True))
    assert "pessimistic=False" in str(error)


@pytest.mark.parametrize(
    "scalarisation",
    ["area_mean", "soft_min", Scalarisation("share_above", 0.1, threshold=1.0)],
    ids=str,
)
def test_an_accepted_scalarisation_gives_a_certified_plan(scalarisation: object) -> None:
    out = ax.legalize(PLAN, DEFAULT_CONTEXT, objective=_daylight(scalarisation), budget=1.0)
    assert out.certificate is not None
    assert out.certificate.geometry.valid
