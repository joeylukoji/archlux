"""Coverage under selection (B4b) with the facade-aware oracle as reference.

Same protocol as ``experiments/p64_selection.py``; the reference and the model change: the
two-room plans get fixed windows on their long facades, and the truth is
:class:`FacadeFluxOracle` on those windows instead of :class:`SplitFluxOracle`, and the model
is the same oracle with misspecified facing weights.
Usage: python lab/p68_followup/selection_facade.py OUT_DIR [N_SOURCES] [DRAWS]
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import archlux as ax
from archlux.bench import repro, selection as sel, selection_adjusted as p64
from archlux.data.synthetic import TWO_ROOM_OUTLINE, two_room_plan
from archlux.light.facade_flux import FacadeFluxOracle
from archlux.light.protocol import Glazing
from archlux.seeds import derive
from archlux.types import Indicator, Opening, Orientation, Wall

# 12 m x 4.5 m outline: two windows on the south facade, two on the north facade.
SEGMENTS = (
    ((1.0, 0.0), (5.0, 0.0)),
    ((7.0, 0.0), (11.0, 0.0)),
    ((2.0, 4.5), (4.0, 4.5)),
    ((8.0, 4.5), (10.0, 4.5)),
)

MISSPECIFIED = (1.0, 0.15, 0.10)
"""Facing weights of the surrogate: window-aware, with a weaker and distorted
orientation term than the reference ``(0.725, 0.275, 0)``. The old analytic surrogate
ranks plans against this reference (negative affine slope), as B13 found against
Radiance, so it cannot serve as the model; an orientation-blind one gives every
optimized plan the same prediction, which leaves the keep rule without a scale."""


def two_room_glazing() -> Glazing:
    """Fixed windows of the two-room family, one opening filling each wall segment."""
    walls = tuple(Wall(id=f"w{k}", a=a, b=b) for k, (a, b) in enumerate(SEGMENTS))
    openings = tuple(
        Opening(id=f"o{k}", wall_id=f"w{k}", s=0.5, relative_width=1.0)
        for k in range(len(SEGMENTS))
    )
    return Glazing(walls=walls, openings=openings)


@dataclass(frozen=True, slots=True)
class BoundFacadeOracle:
    """:class:`FacadeFluxOracle` bound to one glazing, exposed as a plain surrogate."""

    glazing: Glazing = field(default_factory=two_room_glazing)
    inner: FacadeFluxOracle = field(default_factory=FacadeFluxOracle)

    @property
    def indicator(self) -> Indicator:
        """Name of the target label."""
        return self.inner.indicator

    def evaluate(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> float:
        """Plan value on the bound glazing (``glazing`` is ignored)."""
        return self.inner.evaluate(x, orientation, glazing=self.glazing)

    def gradient(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> np.ndarray:
        """Gradient on the bound glazing (``glazing`` is ignored)."""
        return self.inner.gradient(x, orientation, glazing=self.glazing)

    def uncertainty(
        self, x: np.ndarray, orientation: Orientation, *, glazing: Glazing | None = None
    ) -> float:
        """Constant nominal uncertainty (``glazing`` is ignored)."""
        return self.inner.uncertainty(x, orientation)


def main() -> None:
    """Run the protocol and write the raw rows, the report and the manifest."""
    out = Path(sys.argv[1])
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 400
    n_draws = int(sys.argv[3]) if len(sys.argv) > 3 else 24
    seed, alpha = 17, 0.10
    out.mkdir(parents=True, exist_ok=True)
    policy = sel.legalize_policy(
        ax.legalize, two_room_plan, TWO_ROOM_OUTLINE, ax.Regulation((), 1.0)
    )
    rows, records = p64.run_protocol(
        sel.two_room_variants(n, seed=derive(seed, "6.4/sources")),
        base=BoundFacadeOracle(inner=FacadeFluxOracle(facing_weights=MISSPECIFIED)),
        oracle=BoundFacadeOracle(),
        make_policy=policy,
        seed=seed,
        repetitions=n_draws,
        alpha=alpha,
    )
    raw, md = out / "selection_facade_raw.csv", out / "selection_facade.md"
    sel.write_rows(raw, rows)
    head = f"# Coverage under selection, facade-aware oracle\n\n{n} source plans x 4 "
    head += f"azimuths, {n_draws} draws, alpha = {alpha}, seed {seed}, oracle "
    head += "FacadeFluxOracle on four fixed windows (two south, two north).\n\n"
    md.write_text(head + p64.to_markdown(rows, records), encoding="utf-8")
    command = f"python lab/p68_followup/selection_facade.py {out} {n} {n_draws}"
    params = {"n_sources": n, "draws": n_draws, "alpha": alpha, "oracle": "facade"}
    run = repro.record(seed=seed, command=command, parameters=params, outputs=[raw, md])
    repro.write_record(out / "selection_facade_manifest.json", {**run, "runs": records})


if __name__ == "__main__":
    main()
