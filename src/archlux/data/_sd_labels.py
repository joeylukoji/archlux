"""Swiss Dwellings simulation labels and the split by site.

Split from :mod:`archlux.data.loaders` (tech-debt D1); import from there.
"""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, TypeVar

import numpy as np

from archlux._deprecation import renamed_parameters
from archlux.data._msd_geometry import _identifier
from archlux.data._msd_model import DEFAULT_SUN_COLUMN, MSDApartment
from archlux.errors import InvariantViolation

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence


class _Sited(Protocol):
    """Anything with a ``site_id``: an MSD or a Swiss Dwellings apartment."""

    @property
    def site_id(self) -> str:
        """Splitting unit.

        Returns
        -------
        str
            The site identifier.
        """
        ...


_S = TypeVar("_S", bound=_Sited)


def _flux_simulations(path: Path) -> Iterator[dict[str, str]]:
    """Read ``simulations.csv``, from the Zenodo zip or from the bare CSV.

    Parameters
    ----------
    path
        Zenodo zip or bare ``simulations.csv``.
    """
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            names = [
                name for name in archive.namelist() if name.lower().endswith("simulations.csv")
            ]
            if not names:
                raise InvariantViolation((f"no simulations.csv in {path}",))
            with archive.open(names[0]) as raw:
                envelope = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
                yield from csv.DictReader(envelope)
        return
    with path.open(encoding="utf-8", errors="replace", newline="") as file:
        yield from csv.DictReader(file)


@renamed_parameters({"chemin": "path", "colonne": "column"})
def load_sd_labels(
    path: Path | str, *, column: str = DEFAULT_SUN_COLUMN
) -> dict[tuple[str, str], tuple[float, float]]:
    """Read the Swiss Dwellings simulations, indexed by ``(apartment, room)``.

    Parameters
    ----------
    path : Path or str
        ``swiss-dwellings-v3.0.0.zip`` as downloaded from Zenodo, or the
        extracted ``simulations.csv``.
    column : str, optional
        Irradiance column to keep. See :data:`DEFAULT_SUN_COLUMN` — and its
        warning: **this is not an sDA**.

    Returns
    -------
    dict
        ``(apartment_id, area_id) -> (value, area)``. The area comes from
        ``layout_area`` and is used to weight the per-apartment aggregation.

    Raises
    ------
    InvariantViolation
        File missing, archive without ``simulations.csv``, or unknown column.

    Notes
    -----
    The ``area_id`` values are normalized: MSD writes them as a float, Swiss
    Dwellings as an integer. Without this normalization the join yields 0%.
    """
    path = Path(path)
    if not path.is_file():
        raise InvariantViolation((f"simulations not found: {path}",))
    table: dict[tuple[str, str], tuple[float, float]] = {}
    known = False
    for row in _flux_simulations(path):
        if not known:
            if column not in row:
                raise InvariantViolation((f"column {column!r} missing from the simulations",))
            known = True
        try:
            value = float(row[column])
            surface = float(row.get("layout_area") or 0.0)
        except (TypeError, ValueError):
            continue
        table[(row["apartment_id"], _identifier(row["area_id"]))] = (
            value,
            surface,
        )
    if not table:
        raise InvariantViolation((f"no simulation read from {path}",))
    return table


@renamed_parameters(
    {"appartement": "apartment", "etiquettes": "labels", "couverture_min": "min_coverage"}
)
def label(
    apartment: MSDApartment,
    labels: dict[tuple[str, str], tuple[float, float]],
    *,
    min_coverage: float = 1.0,
) -> float | None:
    """Aggregate the irradiance of an apartment's rooms, weighted by area.

    Parameters
    ----------
    apartment : MSDApartment
        Must carry ``source_areas`` — the ``area_id`` values from before
        decomposition.
    labels : dict
        Table returned by :func:`load_sd_labels`.
    min_coverage : float, optional
        Minimum share of rooms that must be matched. Default ``1.0``: **all**
        of them. A partially simulated apartment gives an average over a
        subset chosen by data availability, not by chance — accepting it
        would introduce a silent bias into the target.

    Returns
    -------
    float or None
        Weighted average, or ``None`` if coverage is insufficient or if the
        matched areas are all zero.

    Notes
    -----
    Technical spaces — shafts, elevator cages — have **no** simulation: there
    is no light to simulate there. They are already excluded upstream by
    :data:`EXCLUDED_TYPES`, so coverage bears only on habitable rooms, matched
    at 98-99.5% depending on type.
    """
    if not apartment.source_areas:
        return None
    found = [
        labels[(apartment.id, area)]
        for area in apartment.source_areas
        if (apartment.id, area) in labels
    ]
    coverage = len(found) / len(apartment.source_areas)
    if coverage < min_coverage or not found:
        return None
    weights = np.array([surface for _, surface in found], dtype=float)
    values = np.array([value for value, _ in found], dtype=float)
    if float(weights.sum()) <= 0.0:
        return None
    return float(np.average(values, weights=weights))


@renamed_parameters({"appartements": "apartments"})
def split_by_site(
    apartments: Sequence[_S],
    *,
    seed: int,
    parts: tuple[float, float, float] = (0.6, 0.2, 0.2),
) -> tuple[list[_S], list[_S], list[_S]]:
    """Split into train / calibration / test **by site**, never by plan.

    Two apartments on the same site share urban mask, climate and orientation.
    Assigning them at random would leak this information between train and
    calibration: the announced conformal coverage would then be too
    optimistic, and **nothing would signal it** — the silent error that
    `ARCHITECTURE.md` §10 declares fatal. The split therefore operates on
    ``site_id``.

    Parameters
    ----------
    apartments : sequence of MSDApartment or SDApartment
        Corpus to split (any object with a ``site_id``). Those without ``site_id``
        are rejected rather than placed in a shared dummy site, which would be the
        very leak this avoids.
    seed : int
        Seed, **mandatory and with no default** (`ARCHITECTURE.md` §7).
    parts : tuple of float, optional
        Targeted proportions, in **sites**. The apartment count deviates from
        them, since sites do not all have the same size.

    Returns
    -------
    tuple
        ``(train, calibration, test)``.

    Raises
    ------
    InvariantViolation
        Missing ``site_id``, non-positive proportions, or fewer than three
        sites.
    """
    _check_split_inputs(apartments, parts)
    sites = sorted({a.site_id for a in apartments})
    if len(sites) < 3:
        raise InvariantViolation((f"{len(sites)} site(s): three-way split impossible",))
    attribution = _assign_sites(sites, parts, seed)
    batches: tuple[list[_S], list[_S], list[_S]] = (
        [],
        [],
        [],
    )
    for apartment in apartments:
        batches[attribution[apartment.site_id]].append(apartment)
    return batches


def _check_split_inputs(apartments: Sequence[_Sited], parts: tuple[float, float, float]) -> None:
    """Refuse an empty corpus, a missing site, or parts that are not a partition of 1.

    Parameters
    ----------
    apartments
        Apartments to split.
    parts
        Train, calibration and test shares.

    Raises
    ------
    InvariantViolation
        The corpus cannot be split as asked.
    """
    if not apartments:
        raise InvariantViolation(("empty corpus: nothing to split",))
    if any(not a.site_id for a in apartments):
        raise InvariantViolation(("missing site_id: split impossible",))
    if any(p <= 0.0 for p in parts) or abs(sum(parts) - 1.0) > 1e-9:
        raise InvariantViolation((f"invalid parts: {parts}",))


def _assign_sites(sites: list[str], parts: tuple[float, float, float], seed: int) -> dict[str, int]:
    """Shuffle the sites and give each one a split: 0 train, 1 calibration, 2 test.

    Parameters
    ----------
    sites
        Distinct site identifiers, sorted (at least three).
    parts
        Train, calibration and test shares.
    seed
        Seed of the shuffle.

    Returns
    -------
    dict of str to int
        Site -> split index; every split gets at least one site.
    """
    rng = np.random.default_rng(seed)
    shuffled = [sites[int(i)] for i in rng.permutation(len(sites))]
    n_train = max(1, round(parts[0] * len(shuffled)))
    n_cal = max(1, round(parts[1] * len(shuffled)))
    n_cal = min(n_cal, len(shuffled) - n_train - 1)
    test_start = n_train + n_cal
    attribution = dict.fromkeys(shuffled[:n_train], 0)
    attribution.update(dict.fromkeys(shuffled[n_train:test_start], 1))
    attribution.update(dict.fromkeys(shuffled[test_start:], 2))
    return attribution
