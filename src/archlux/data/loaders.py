"""Real corpus loaders: WKT -> :class:`~archlux.types.Plan`.

The MSD corpus (van Engelenburg *et al.*, ECCV 2024, CC BY-SA 4.0) delivers each
floor as WKT polygons, **in the site's own frame**: no apartment is aligned on
the axes. Yet ``geom`` works on axis-aligned rectangles.

The conversion holds in four steps, in this order:

1. **Straighten.** The dominant direction of the walls, of period 90 degrees and
   weighted by length (:func:`~archlux.orient.circular.dominant_direction`),
   gives the angle of the local frame. This angle **is** the ``Orientation`` of
   the plan: it is not discarded, it becomes the input of the daylight
   surrogate.
2. **Snap.** After rotation, the edges sit within a few millimetres of an axis
   (measured median: 0 mm). Exact alignment is forced under ``snap_tolerance``,
   without which ``geom.rectilinear`` refuses the polygon for a "diagonal
   edge".
3. **Decompose.** Few real rooms are rectangles (0.1% of apartments); almost
   all are rectilinear. Each room becomes a
   :class:`~archlux.geom.rectilinear.RectilinearRoom`, and its bonding
   equalities are passed to ``legalize(..., merges=)``.
4. **Attach openings.** A window is projected onto the nearest wall and stored
   as ``(wall_id, s, relative_width)`` — **never** in absolute coordinates
   (`ARCHITECTURE.md` §10).

What MSD does not give
-----------------------
**No load-bearing wall annotation.** The only separator subtypes are ``WALL``
and ``COLUMN``. ``Structure.load_bearing_walls`` is therefore empty and only
the columns are populated: inventing load-bearing status would produce
arbitrary ``A_eq`` equalities, and a ``structure_kept`` that means nothing.

No daylight simulation either: see ``docs/data/ground-truth.md``.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from shapely import affinity, wkt
from shapely.errors import ShapelyError
from shapely.geometry import Polygon

from archlux._deprecation import Alias, lazy_aliases, renamed_parameters
from archlux._log import event
from archlux.data.imputation import impute_openings as _impute_openings
from archlux.errors import InvariantViolation
from archlux.geom.rectilinear import RectilinearRoom, decompose
from archlux.orient.circular import dominant_direction
from archlux.types import (
    Context,
    Orientation,
    Plan,
    Regulation,
    Room,
    Structure,
)

if TYPE_CHECKING:
    from collections.abc import Iterator
from archlux.data._msd_geometry import (  # split, re-exported
    _angles_and_lengths as _angles_and_lengths,
    _distinct_vertices as _distinct_vertices,
    _fits_on_wall as _fits_on_wall,
    _grid as _grid,
    _identifier as _identifier,
    _opening_from_window as _opening_from_window,
    _simple_outline as _simple_outline,
    _snap as _snap,
    _stitch as _stitch,
    _wall_segment as _wall_segment,
    _walls_from_polygons as _walls_from_polygons,
    _window_length as _window_length,
)
from archlux.data._msd_model import (  # split, re-exported
    _EPS as _EPS,
    _MAX_WALL_WIDTH as _MAX_WALL_WIDTH,
    DEFAULT_SUN_COLUMN as DEFAULT_SUN_COLUMN,
    EXCLUDED_TYPES as EXCLUDED_TYPES,
    MSDApartment as MSDApartment,
)
from archlux.data._sd_labels import (  # split, re-exported
    _assign_sites as _assign_sites,
    _check_split_inputs as _check_split_inputs,
    _flux_simulations as _flux_simulations,
    label as label,
    load_sd_labels as load_sd_labels,
    split_by_site as split_by_site,
)

__all__ = [
    "DEFAULT_SUN_COLUMN",
    "EXCLUDED_TYPES",
    "LoadStatistics",
    "MSDApartment",
    "label",
    "load_msd",
    "load_sd_labels",
    "split_by_site",
]


@dataclass(slots=True)
class LoadStatistics:
    """Count of apartments read, kept, and the reasons for rejection.

    A real corpus is partly rejected; publishing the retention rate **and**
    its breakdown is what makes a paper's sample verifiable.
    """

    read: int = 0
    kept: int = 0
    rejections: Counter[str] = field(default_factory=Counter)

    @property
    def retention_rate(self) -> float:
        """Share of read apartments actually converted, in ``[0, 1]``.

        Returns
        -------
        float
            ``kept / read``, zero when nothing was read.
        """
        return self.kept / self.read if self.read else 0.0

    def summary(self) -> str:
        """Render a readable summary, reasons sorted by decreasing frequency.

        Returns
        -------
        str
            One line of totals, then one line per rejection reason.
        """
        rows = [f"lus {self.read}, retenus {self.kept} ({100.0 * self.retention_rate:.1f} %)"]
        rows.extend(f"  rejet {reason} : {n}" for reason, n in self.rejections.most_common())
        return "\n".join(rows)


def _read_groups(
    path: Path, excluded_types: frozenset[str]
) -> dict[str, list[tuple[str, str, str, str, str]]]:
    """Group the CSV by apartment, keeping only the useful entities.

    Each entity is ``(kind, subtype, wkt, area_id, site_id)``. The last two
    are not used for the geometry: they carry the join to the Swiss Dwellings
    simulations and the splitting unit.

    Parameters
    ----------
    path
        MSD CSV file.
    excluded_types
        Room subtypes left out.

    Returns
    -------
    dict of str to list of tuple
        Entities ``(kind, subtype, wkt, area_id, site_id)`` grouped by apartment.
    """
    kept_kinds = {("separator", "WALL"), ("separator", "COLUMN"), ("opening", "WINDOW")}
    groups: dict[str, list[tuple[str, str, str, str, str]]] = defaultdict(list)
    with path.open(encoding="utf-8", errors="replace", newline="") as flux:
        for row in csv.DictReader(flux):
            kind = row["entity_type"]
            subtype = row["entity_subtype"]
            if kind == "area":
                if subtype in excluded_types:
                    continue
            elif (kind, subtype) not in kept_kinds:
                continue
            groups[row["apartment_id"]].append(
                (
                    kind,
                    subtype,
                    row["geom"],
                    _identifier(row.get("area_id", "")),
                    _identifier(row.get("site_id", "")),
                )
            )
    return groups


@renamed_parameters(
    {
        "chemin": "path",
        "referentiel": "regulation",
        "max_pieces": "max_rooms",
        "types_exclus": "excluded_types",
        "statistiques": "stats",
        "limite": "limit",
        "tolerance_calage": "snap_tolerance",
        "tolerance_recollage": "stitch_tolerance",
    }
)
def load_msd(
    path: Path | str,
    *,
    regulation: Regulation | None = None,
    max_rooms: int = 15,
    max_rectangles: int = 8,
    snap_tolerance: float = 0.05,
    stitch_tolerance: float = 0.20,
    excluded_types: frozenset[str] = EXCLUDED_TYPES,
    stats: LoadStatistics | None = None,
    limit: int | None = None,
    impute_openings: bool = False,
) -> Iterator[MSDApartment]:
    """Convert the MSD CSV into apartments usable by ``archlux``.

    Parameters
    ----------
    path : Path or str
        MSD CSV (``mds_V2_*.csv``), columns ``apartment_id``, ``entity_type``,
        ``entity_subtype``, ``geom`` (WKT, metres).
    regulation : Regulation or None, optional
        Regulatory thresholds attached to the context. ``None`` = ``min_areas=()``
        **and** ``min_width=0``, the neutral case: MSD carries no regulation.

        Not neutralizing ``min_width`` is a costly trap. Its default value
        (1.80 m) applies to **every sub-rectangle**, including those produced
        by decomposing an L-shaped room — yet a sub-rectangle is a decomposition
        artefact, not a room: a 1.2 m strip is perfectly normal there. The real
        plan then falls outside its own polytope, ``legalize`` widens the
        strips to meet the threshold, the tiling tears, and ``certify.proof``
        rejects for a "gap". Measured: 87% failures on MSD with the default,
        0% without.
    max_rooms : int, optional
        Cap on **sub-rectangles** per apartment, after decomposition. Default
        15, the reference of the `ARCHITECTURE.md` §9 budgets.
    max_rectangles : int, optional
        Cap per room, passed to
        :func:`~archlux.geom.rectilinear.decompose`.
    snap_tolerance : float, optional
        Maximum gap, in metres, under which an edge is snapped onto an axis.
    stitch_tolerance : float, optional
        Maximum gap, in metres, under which two edges of neighbouring rooms
        are merged into one (see :func:`_recoller`). Default 0.20 m: this is
        the value that maximises retention on MSD (22%), the measured median
        gap between neighbouring rooms being 0.067 m and the median partition
        thickness 0.209 m.
    excluded_types : frozenset of str, optional
        ``area`` subtypes discarded. See :data:`EXCLUDED_TYPES`.
    stats : LoadStatistics or None, optional
        Accumulator updated as iteration proceeds: number read, number kept,
        and breakdown of rejection reasons.
    limit : int or None, optional
        Stop after this many **kept** apartments.
    impute_openings : bool, optional
        Give every wall without an opening a centred opening, via
        :func:`archlux.data.imputation.impute_openings`. Off by default: the
        loaded plans are then exactly the MSD geometry, and the calibration effect
        of the imputation is measured separately (see ``docs/data/imputation.md``).

    Yields
    ------
    MSDApartment
        Straightened plan, context, merges to pass to ``legalize``.

    Raises
    ------
    InvariantViolation
        File missing, or missing the expected columns.

    Notes
    -----
    The returned geometry is **exact in the corpus's sense**, not legalized: it
    may perfectly well violate ``verify_exactly``. This is precisely what a
    benchmark must measure before correction.
    """
    path = Path(path)
    if not path.is_file():
        raise InvariantViolation((f"MSD corpus not found: {path}",))
    stats = stats if stats is not None else LoadStatistics()
    active_regulation = (
        regulation if regulation is not None else Regulation(min_areas=(), min_width=0.0)
    )
    groups = _read_groups(path, excluded_types)

    for id, entities in groups.items():
        stats.read += 1
        if limit is not None and stats.kept >= limit:
            return
        result = _convert(
            id,
            entities,
            active_regulation=active_regulation,
            max_rooms=max_rooms,
            max_rectangles=max_rectangles,
            snap_tolerance=snap_tolerance,
            stitch_tolerance=stitch_tolerance,
        )
        if isinstance(result, str):
            stats.rejections[result] += 1
            event("archlux.data", "load.rejected", apartment=id, reason=result)
            continue
        if impute_openings:
            result = replace(result, plan=_impute_openings(result.plan))
        stats.kept += 1
        yield result


def _decomposition_rejection(failure: InvariantViolation) -> str:
    """The loading-statistics reason for a room :func:`decompose` refused.

    Matches the messages ``decompose`` raises today. The match used to look for the
    French messages of before the English rename, so every refusal fell through to
    "room not decomposable".

    Parameters
    ----------
    failure : InvariantViolation
        The refusal raised by :func:`archlux.geom.rectilinear.decompose`.

    Returns
    -------
    str
        ``"room not axis-aligned"``, ``"room over-fragmented"`` or
        ``"room not decomposable"``.
    """
    reason = str(failure.violations[0])
    if "diagonal edge" in reason:
        return "room not axis-aligned"
    if "too many rectangles" in reason:
        return "room over-fragmented"
    return "room not decomposable"


class _Parsed(NamedTuple):
    """Shapes of one apartment, bucketed by role (rooms keep their subtype and area id)."""

    rooms: list[tuple[str, Polygon]]
    source_areas: list[str]
    walls: list[Polygon]
    columns: list[Polygon]
    windows: list[Polygon]


def _parse_entities(entities: list[tuple[str, str, str, str, str]]) -> _Parsed | str:
    """Read the WKT of every entity; a rejection reason if one is unreadable.

    Extracted from :func:`_convert` (PLAN.md phase 4, block 14, item 42).

    Parameters
    ----------
    entities
        Entities ``(kind, subtype, wkt, area_id, site_id)`` of one apartment.

    Returns
    -------
    _Parsed or str
        The shapes bucketed by role, or the rejection reason.
    """
    parsed = _Parsed([], [], [], [], [])
    for kind, subtype, text, area_id, _site in entities:
        try:
            shape = wkt.loads(text)
        except (ShapelyError, TypeError):  # unreadable third-party WKT: a rejection, not a bug
            return "unreadable wkt"
        if not isinstance(shape, Polygon) or shape.is_empty:
            continue
        if kind == "area":
            parsed.rooms.append((subtype, shape))
            parsed.source_areas.append(area_id)
        elif subtype == "WALL":
            parsed.walls.append(shape)
        elif subtype == "COLUMN":
            parsed.columns.append(shape)
        else:
            parsed.windows.append(shape)
    return parsed


def _dominant_angle(parsed: _Parsed) -> float | str:
    """Dominant wall direction in degrees, or a rejection reason.

    Extracted from :func:`_convert` (PLAN.md phase 4, block 14, item 42).

    Parameters
    ----------
    parsed
        Shapes of the apartment.

    Returns
    -------
    float or str
        The dominant direction in degrees, or the rejection reason.
    """
    angles, lengths = _angles_and_lengths(  # lang-ok: kept private identifier
        parsed.walls or [shape for _, shape in parsed.rooms]
    )
    if not angles:
        return "no usable edge"
    try:
        return dominant_direction(angles, lengths, period=90.0)
    except InvariantViolation:
        return "no dominant direction"


def _stitched_rooms(
    rooms: list[tuple[str, Polygon]],
    theta: float,
    snap_tolerance: float,
    stitch_tolerance: float,
) -> list[Polygon] | str:
    """Straighten, snap and re-stitch the rooms, or a rejection reason.

    Snapping back together happens **before** decomposing: decomposition assumes exact
    edges, and it is the snapping step that makes neighbouring rooms contiguous.

    Extracted from :func:`_convert` (PLAN.md phase 4, block 14, item 42).

    Parameters
    ----------
    rooms
        Room subtypes and raw polygons.
    theta
        Straightening angle, in degrees.
    snap_tolerance
        Largest gap, in metres, snapped onto an axis.
    stitch_tolerance
        Largest gap, in metres, merged into one edge.

    Returns
    -------
    list of Polygon or str
        The straightened, stitched rooms, or the rejection reason.
    """
    straightened = [
        _snap(affinity.rotate(shape, -theta, origin=(0.0, 0.0)), snap_tolerance)
        for _, shape in rooms
    ]
    if any(not d.is_valid or d.area <= _EPS for d in straightened):
        return "room degenerate after snapping to axes"
    room_polygons = _stitch(straightened, stitch_tolerance)
    if not room_polygons:
        return "degenerate re-snapping"
    if any(not d.is_valid or d.area <= _EPS for d in room_polygons):
        return "room degenerate after re-snapping"
    return room_polygons


def _decompose_rooms(
    raw_rooms: list[tuple[str, Polygon]],
    room_polygons: list[Polygon],
    max_rooms: int,
    max_rectangles: int,
) -> tuple[list[Room], list[RectilinearRoom]] | str:
    """Split each room into axis rectangles; the fragments needing a merge, or a reason.

    Extracted from :func:`_convert` (PLAN.md phase 4, block 14, item 42).

    Parameters
    ----------
    raw_rooms
        Room subtypes and raw polygons, in reading order.
    room_polygons
        Stitched room polygons, same order.
    max_rooms
        Cap on sub-rectangles for the apartment.
    max_rectangles
        Cap on rectangles per room.

    Returns
    -------
    tuple of list of Room and list of RectilinearRoom, or str
        The rectangles and the fused rooms, or the rejection reason.
    """
    rooms: list[Room] = []
    merges: list[RectilinearRoom] = []
    for rank, ((subtype, _), straight) in enumerate(zip(raw_rooms, room_polygons, strict=True)):
        try:
            fragment = decompose(
                straight,
                id=f"p{rank:03d}",
                room_type=subtype.lower(),
                max_rectangles=max_rectangles,
            )
        except InvariantViolation as failure:
            return _decomposition_rejection(failure)
        rooms.extend(fragment.rectangles)
        if len(fragment.rectangles) > 1:
            merges.append(fragment)
    if len(rooms) > max_rooms:
        return "too many sub-rectangles after decomposition"
    return rooms, merges


def _assemble(
    *,
    id: str,
    site: str,
    parsed: _Parsed,
    rooms: list[Room],
    merges: list[RectilinearRoom],
    outline: tuple[tuple[float, float], ...],
    theta: float,
    snap_tolerance: float,
    active_regulation: Regulation,
) -> MSDApartment:
    """Walls, openings, columns and the plan/context of an accepted apartment.

    Extracted from :func:`_convert` (PLAN.md phase 4, block 14, item 42).

    Parameters
    ----------
    id
        Apartment identifier.
    site
        Swiss Dwellings site identifier.
    parsed
        Shapes of the apartment.
    rooms
        Rectangles of the plan.
    merges
        Fused rooms.
    outline
        Outline of the plan.
    theta
        Straightening angle, in degrees.
    snap_tolerance
        Largest gap, in metres, snapped onto an axis.
    active_regulation
        Regulation attached to the context.

    Returns
    -------
    MSDApartment
        The converted apartment, its plan and its context.
    """

    def straighten(shape: Polygon) -> Polygon:
        return _snap(affinity.rotate(shape, -theta, origin=(0.0, 0.0)), snap_tolerance)

    walls = _walls_from_polygons(
        [straighten(m) for m in parsed.walls],
        [float(m.minimum_rotated_rectangle.length / 4.0) for m in parsed.walls],
    )
    openings = tuple(
        opening
        for opening in (
            _opening_from_window(straighten(b), walls, rank)
            for rank, b in enumerate(parsed.windows)
        )
        if opening is not None
    )
    columns = tuple(
        (float(straighten(p).centroid.x), float(straighten(p).centroid.y)) for p in parsed.columns
    )
    plan = Plan(rooms=tuple(rooms), walls=walls, openings=openings, outline=outline)
    context = Context(
        # MSD does not annotate load-bearing status: no wall is declared load-bearing.
        structure=Structure(load_bearing_walls=(), columns=columns),
        orientation=Orientation(deg=theta),
        outline=outline,
        regulation=active_regulation,
        program=tuple(sorted({subtype.lower() for subtype, _ in parsed.rooms})),
    )
    return MSDApartment(
        id=id,
        plan=plan,
        context=context,
        site_id=site,
        source_areas=tuple(parsed.source_areas),
        merges=tuple(merges),
        straightening_angle=theta,
    )


def _convert(
    id: str,
    entities: list[tuple[str, str, str, str, str]],
    *,
    active_regulation: Regulation,
    max_rooms: int,
    max_rectangles: int,
    snap_tolerance: float,
    stitch_tolerance: float,
) -> MSDApartment | str:
    """Convert an apartment, or return the **rejection reason** in plain text.

    The stages are the helpers above, in order: `_parse_entities` → `_dominant_angle`
    → `_stitched_rooms` → `_decompose_rooms` → `_assemble`; each returns either its
    result or the reason the apartment is rejected.

    Parameters
    ----------
    id
        Apartment identifier.
    entities
        Entities ``(kind, subtype, wkt, area_id, site_id)`` of the apartment.
    active_regulation
        Regulation attached to the context.
    max_rooms
        Cap on rooms before and sub-rectangles after decomposition.
    max_rectangles
        Cap on rectangles per room.
    snap_tolerance
        Largest gap, in metres, snapped onto an axis.
    stitch_tolerance
        Largest gap, in metres, merged into one edge.

    Returns
    -------
    MSDApartment or str
        The converted apartment, or the rejection reason in plain text.
    """
    site = next((s for _, _, _, _, s in entities if s), "")
    parsed = _parse_entities(entities)
    if isinstance(parsed, str):
        return parsed
    if not parsed.rooms:
        return "no habitable room"
    if len(parsed.rooms) > max_rooms:
        return "too many rooms before decomposition"
    theta = _dominant_angle(parsed)
    if isinstance(theta, str):
        return theta
    stitched = _stitched_rooms(parsed.rooms, theta, snap_tolerance, stitch_tolerance)
    if isinstance(stitched, str):
        return stitched
    decomposed = _decompose_rooms(parsed.rooms, stitched, max_rooms, max_rectangles)
    if isinstance(decomposed, str):
        return decomposed
    rooms, merges = decomposed
    outline = _simple_outline(stitched)
    if outline is None:
        return "outline not simple"

    return _assemble(
        id=id,
        site=site,
        parsed=parsed,
        rooms=rooms,
        merges=merges,
        outline=outline,
        theta=theta,
        snap_tolerance=snap_tolerance,
        active_regulation=active_regulation,
    )


# ======================================================================================
# Swiss Dwellings labels
# ======================================================================================


__getattr__ = lazy_aliases(
    __name__,
    {
        "AppartementMSD": Alias(MSDApartment, "archlux.data.loaders.MSDApartment"),
        "StatistiquesChargement": Alias(LoadStatistics, "archlux.data.loaders.LoadStatistics"),
        "charger_msd": Alias(load_msd, "archlux.data.loaders.load_msd"),
        "charger_etiquettes_sd": Alias(load_sd_labels, "archlux.data.loaders.load_sd_labels"),
        "etiqueter": Alias(label, "archlux.data.loaders.label"),
        "decouper_par_site": Alias(split_by_site, "archlux.data.loaders.split_by_site"),
        "COLONNE_SOLEIL_DEFAUT": Alias(
            DEFAULT_SUN_COLUMN, "archlux.data.loaders.DEFAULT_SUN_COLUMN"
        ),
        "TYPES_EXCLUS": Alias(EXCLUDED_TYPES, "archlux.data.loaders.EXCLUDED_TYPES"),
    },
)
