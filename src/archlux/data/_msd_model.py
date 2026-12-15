"""The converted MSD apartment and the corpus constants.

Split from :mod:`archlux.data.loaders` (tech-debt D1); import from there.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from archlux.geom.rectilinear import RectilinearRoom
from archlux.types import (
    Context,
    Plan,
)

if TYPE_CHECKING:
    pass

EXCLUDED_TYPES = frozenset({"SHAFT", "ELEVATOR", "STAIRCASE", "VOID", "BALCONY", "TERRACE"})
"""``area`` subtypes discarded: they are not part of the habitable unit.

Shafts and elevator cages create **holes** in the union of rooms; balconies and
terraces stick out of it. In both cases the outline stops being a simple ring,
which :class:`~archlux.types.Plan` cannot represent.
"""


DEFAULT_SUN_COLUMN = "sun_201803211200_mean"
"""Irradiance column used by default: March 21 at noon, averaged per room.

`simulations.csv` offers **126** of them: 18 instants x 7 aggregations (``max``,
``mean``, ``median``, ``min``, ``p20``, ``p80``, ``stddev``). The choice above is
the equinox at noon, the least atypical of the eighteen instants; it has
nothing canonical about it and must be **cited as such** in any publication.

!!! danger "This is not an sDA"
    These columns are irradiance aggregates at fixed instants, not the share of
    floor above 300 lux during 50% of occupied hours. Calibrating on them
    bounds **these columns**, never an LM-83 sDA. The ``indicator`` label of
    ``archlux`` must then be read as the name of the learned target, not as the
    IES metric.
"""


_EPS = 1e-9


_MAX_WALL_WIDTH = 1.0
"""Beyond this, the "wall" is a solid mass, not a partition: its long axis has no meaning."""


@dataclass(frozen=True, slots=True)
class MSDApartment:
    """A converted MSD apartment, ready for :func:`~archlux.api.legalize`.

    Attributes
    ----------
    merges : tuple of RectilinearRoom
        To be passed as is to ``legalize(..., merges=...)``. Empty if all
        rooms were already rectangles.
    straightening_angle : float
        Rotation applied, in degrees. The returned geometry is **already**
        straightened; this angle is carried over into ``context.orientation``.
    site_id : str
        Originating Swiss Dwellings site. **This is the splitting unit**,
        never the apartment: two units on the same site share urban mask,
        climate and orientation. See :func:`split_by_site`.
    source_areas : tuple of str
        Swiss Dwellings ``area_id`` of the rooms **before decomposition**, in
        the order they were read. Join key to the simulations.
    """

    id: str
    plan: Plan
    context: Context
    merges: tuple[RectilinearRoom, ...]
    straightening_angle: float
    site_id: str = ""
    source_areas: tuple[str, ...] = ()
