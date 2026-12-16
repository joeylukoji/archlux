"""Data model. No dependency: everyone depends on this module.

Absolute rules (`ARCHITECTURE.md` §6), checked by the property tests:

- every type is ``frozen=True, slots=True``: never any in-place mutation;
- the **absolute** position of an opening is never stored, always derived;
- a legalized plan **always** carries its certificate;
- :class:`GeometricProof` has **no** probability field;
- :class:`PerformanceBound` **always** carries ``coverage`` and ``n_calibration``.

Units: metres, square metres, azimuth in degrees. Origin at the bottom-left corner of the
outline, ``y`` axis towards geographic north.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from numbers import Real
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, Literal, Protocol, runtime_checkable

from archlux._deprecation import Alias, lazy_aliases
from archlux.errors import InvalidInput, InvariantViolation

if TYPE_CHECKING:
    from archlux.arrays import FloatVector
    from archlux.export import ExportReport

__all__ = [
    "FIELDS_VECTOR",
    "INDICATOR_SENSE",
    "SCALARISATIONS",
    "Certificate",
    "Context",
    "Fingerprintable",
    "GeometricProof",
    "Indicator",
    "Manifest",
    "ModelTrace",
    "Opening",
    "OptimizationStatus",
    "Orientation",
    "PerformanceBound",
    "Plan",
    "Point",
    "Regulation",
    "Room",
    "ScalarisationKind",
    "Structure",
    "ValidationSummary",
    "Wall",
    "indicator_sign",
    "vectorize",
]

Point = tuple[float, float]

Indicator = Literal["sDA", "ASE", "UDI", "vue"]
"""Daylight indicator modelled by a surrogate and bounded by a certificate. Written once:
``PerformanceBound``, the ``Surrogate`` protocol, the surrogates and the calibration all
share it."""

ScalarisationKind = Literal["area_mean", "soft_min", "share_above"]
"""How Frank-Wolfe turns per-room daylight values into one scalar (PLAN.md 6.1).
Formulas: ``docs/formulas/scalarisation.md``. Written once: the light objective and the
door checks of :mod:`archlux.validation` share it."""

SCALARISATIONS: Final[tuple[ScalarisationKind, ...]] = ("area_mean", "soft_min", "share_above")
"""Every :data:`ScalarisationKind`, in documentation order."""

INDICATOR_SENSE: Final[MappingProxyType[Indicator, Literal["<=", ">="]]] = MappingProxyType(
    {"sDA": ">=", "ASE": "<=", "UDI": ">=", "vue": ">="}
)
"""Comparison direction of each indicator: ``\"<=\"`` where lower is better (ASE, glare),
``\">=\"`` otherwise. Single source for the sign flip and the report/calibration
formatting that used to each spell out ``indicator == "ASE"`` (PLAN.md phase 4, block 6)."""


def indicator_sign(indicator: Indicator) -> float:
    """``-1.0`` where lower is better (ASE), ``1.0`` otherwise: the surrogates' sign flip.

    Parameters
    ----------
    indicator
        Daylight indicator.

    Returns
    -------
    float
        ``-1.0`` for ASE, ``1.0`` otherwise.
    """
    return -1.0 if INDICATOR_SENSE[indicator] == "<=" else 1.0


@runtime_checkable
class Fingerprintable(Protocol):
    """A model that can name its own weights fingerprint.

    :func:`archlux.uq.registry._model_fingerprint` reads this attribute first, before
    falling back to guessing at hardcoded attribute names (``W1``, ``b1``, ...): a
    model implementing this protocol survives an internal rename that the guessing
    would silently miss. Third-party models (e.g. a raw ``torch`` module) are not
    expected to implement it; the guessing fallback stays for them.
    """

    @property
    def weights_fingerprint(self) -> str:
        """SHA-256 of the trained weights, stable for identical weights."""
        ...


# ======================================================================================
# Geometry
# ======================================================================================


@dataclass(frozen=True, slots=True, kw_only=True)
class Room:
    """Rectangular room, in metres, bottom-left corner at ``(x, y)``.

    Attributes
    ----------
    id : str
        Stable identifier, unique within a plan. It is a sort key: the iteration order
        is always explicit, never that of a ``set``.
    type : str
        Program category (``"living_room"``, ``"bathroom"``, ...). Determines the regulatory
        thresholds through :class:`Regulation`.
    x, y, w, h : float
        Position and dimensions, in metres.
    """

    id: str
    type: str
    x: float
    y: float
    w: float
    h: float

    @property
    def area(self) -> float:
        """Area, in square metres.

        Returns
        -------
        float
            ``w * h``, in square metres.
        """
        return self.w * self.h

    @property
    def center(self) -> Point:
        """Geometric center, used by ``geom.graph.deduce_order``.

        Returns
        -------
        Point
            ``(x + w / 2, y + h / 2)``.
        """
        return (self.x + self.w / 2.0, self.y + self.h / 2.0)


@dataclass(frozen=True, slots=True, kw_only=True)
class Wall:
    """Wall segment between two points, load-bearing or not.

    Attributes
    ----------
    porteur : bool
        A load-bearing wall is fixed: ``geom`` keeps every room on its side (one
        inequality per room, see :class:`archlux.geom.graph.WallSide`), and
        ``certify.proof`` checks that no room crosses it.
    """

    id: str
    a: Point
    b: Point
    load_bearing: bool = False
    thickness: float = 0.10

    @property
    def length(self) -> float:
        """Length of the segment, in metres.

        Returns
        -------
        float
            Distance between the two end points, in metres.
        """
        return math.dist(self.a, self.b)


@dataclass(frozen=True, slots=True, kw_only=True)
class Opening:
    """Opening defined **relatively to its wall**, never in absolute coordinates.

    Storing an absolute position desynchronizes walls and windows as soon as the solver
    moves a partition: `ARCHITECTURE.md` §10 makes it a fatal anti-pattern. The absolute
    position is derived on demand by :meth:`absolute_segment`.

    Attributes
    ----------
    s : float
        Abscissa of the center along the wall, in ``[0, 1]``.
    largeur_rel : float
        Width as a fraction of the wall length, in ``]0, 1]``.
    """

    id: str
    wall_id: str
    s: float
    relative_width: float
    sill_height: float = 1.00
    head_height: float = 2.15

    def __post_init__(self) -> None:
        """Refuse ``s`` outside ``[0, 1]`` and ``relative_width`` outside ``]0, 1]``."""
        for name in ("s", "relative_width"):  # a string compared with a float is a TypeError
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, Real):
                raise InvalidInput(
                    f"openings[{self.id}].{name}", f"must be a number, got {value!r}"
                )
        if not 0.0 <= self.s <= 1.0:
            raise InvalidInput(f"openings[{self.id}].s", f"must be in [0, 1], got {self.s}")
        if not 0.0 < self.relative_width <= 1.0:
            raise InvalidInput(
                f"openings[{self.id}].relative_width",
                f"must be in ]0, 1], got {self.relative_width}",
            )

    def absolute_segment(self, wall: Wall) -> tuple[Point, Point]:
        """Derive the two ends of the opening on ``wall``.

        Parameters
        ----------
        wall : Wall
            The wall carrying this opening; its ``id`` must equal ``self.wall_id``.

        Returns
        -------
        tuple of Point
            Ends of the opening, in absolute coordinates.

        Raises
        ------
        InvariantViolation
            If ``wall.id`` does not match ``self.wall_id``.

        Complexity
        ----------
        O(1).

        Examples
        --------
        >>> from archlux.types import Opening, Wall
        >>> wall = Wall(id="m", a=(0.0, 0.0), b=(10.0, 0.0))
        >>> Opening(id="f", wall_id="m", s=0.5, relative_width=0.2).absolute_segment(wall)
        ((4.0, 0.0), (6.0, 0.0))
        """
        if wall.id != self.wall_id:
            raise InvariantViolation(
                (f"opening {self.id} carried by {self.wall_id}, derived on {wall.id}",)
            )
        (ax, ay), (bx, by) = wall.a, wall.b
        length = wall.length
        # Unit direction of the wall; a degenerate wall would divide by zero, which the
        # guard below turns into a violated invariant rather than a NaN.
        if length == 0.0:
            raise InvariantViolation((f"wall {wall.id} has zero length",))
        ux, uy = (bx - ax) / length, (by - ay) / length
        cx, cy = ax + (bx - ax) * self.s, ay + (by - ay) * self.s
        half = self.relative_width * length / 2.0
        return ((cx - half * ux, cy - half * uy), (cx + half * ux, cy + half * uy))


@dataclass(frozen=True, slots=True)
class Plan:
    """An apartment plan, proposed or legalized.

    A **legalized** plan always carries its ``certificate``; a proposed plan never does.
    The field is therefore the marker of the state of the plan, not a decoration.

    ``trace`` holds the Frank-Wolfe sequence only on the deprecated path
    ``legalize(..., trace=True)``; its replacement, :func:`~archlux.api.legalize_trace`,
    returns the trace instead. **Not serialized** (not part of the JSON schema).
    """

    rooms: tuple[Room, ...]
    walls: tuple[Wall, ...] = ()
    openings: tuple[Opening, ...] = ()
    outline: tuple[Point, ...] = ()
    certificate: Certificate | None = None
    # Typed ``object`` on purpose: ``solve.Trace`` would add a ``types → solve`` edge,
    # which is forbidden. The trace is not serialized; only the deprecated ``trace=True``
    # path fills it (``legalize_trace`` is the replacement).
    # ``compare=False``: the trace is a diagnostic, not part of the plan's identity. With
    # it in the comparison, ``hash(plan)`` failed on the trace's arrays.
    trace: object | None = field(default=None, compare=False, repr=False)

    @property
    def room_ids(self) -> tuple[str, ...]:
        """Room identifiers, **sorted**: guarantees determinism.

        Returns
        -------
        tuple of str
            The room identifiers, sorted.
        """
        return tuple(sorted(p.id for p in self.rooms))

    @classmethod
    def from_json(cls, path: Path | str) -> Plan:
        """Read a plan from a JSON file.

        Facade over :func:`archlux.io.json_io.charger`. The import is **local**, at call
        time: ``types`` depends on nothing at import, and no cycle exists. See ADR-5 of
        the blueprint and the nominal exemption of
        ``tests/test_dependances.py``.

        Parameters
        ----------
        path : Path or str
            Fichier source.

        Returns
        -------
        Plan
            The rebuilt plan, certificate included if present.

        Raises
        ------
        InvariantViolation
            The file does not respect the declared schema.
        """
        from archlux.io import load

        return load(path)

    def to_json(self, path: Path | str) -> None:
        """Write this plan as JSON, sorted keys, UTF-8 encoding.

        Parameters
        ----------
        path
            Target file.
        """
        from archlux.io import write

        write(self, path)

    @classmethod
    def from_dxf(
        cls,
        path: Path | str,
        room_layer: str = "ROOMS",
        *,
        label_layer: str | None = None,
        wall_layer: str | None = None,
        load_bearing_layer: str | None = None,
        outline_layer: str | None = None,
        default_type: str | None = None,
        scale: float | None = None,
    ) -> Plan:
        """Read a plan from a DXF drawing (needs the extra ``cad``).

        Facade over :func:`archlux.io.dxf_io.load_dxf_plan`, by local import, like
        :meth:`from_json` (ADR-5 exemption); the conventions are documented there.

        Parameters
        ----------
        path : Path or str
            The ``.dxf`` file.
        room_layer : str, optional
            Layer of the room rectangles, each labelled with its type.
        label_layer : str, optional
            Layer of the type labels; defaults to ``room_layer``.
        wall_layer : str, optional
            Layer of the partitions.
        load_bearing_layer : str, optional
            Layer of the load-bearing walls.
        outline_layer : str, optional
            Layer of the outline; defaults to the rooms' bounding box.
        default_type : str, optional
            Type of an unlabelled room; by default one is refused.
        scale : float, optional
            Metres per drawing unit, overriding the file's ``$INSUNITS``.

        Returns
        -------
        Plan
            The proposed plan, rooms identified ``"<type>-<n>"``.

        Raises
        ------
        InvalidInput
            Unreadable file, no room, ambiguous or missing label, bad outline or scale.
        UnsupportedInput
            ``ezdxf`` missing, or a room that is not an axis-aligned rectangle.
        """
        from archlux.io import load_dxf_plan

        return load_dxf_plan(
            path,
            room_layer,
            label_layer=label_layer,
            wall_layer=wall_layer,
            load_bearing_layer=load_bearing_layer,
            outline_layer=outline_layer,
            default_type=default_type,
            scale=scale,
        )

    @classmethod
    def from_ifc(
        cls, path: Path | str, *, storey: str | None = None, default_type: str | None = None
    ) -> Plan:
        """Read one floor of an IFC model (needs the extra ``bim``).

        Facade over :func:`archlux.io.ifc_io.load_ifc_plan`, by local import (ADR-5
        exemption); the conventions are documented there.

        Parameters
        ----------
        path : Path or str
            The ``.ifc`` file.
        storey : str, optional
            ``Name`` of the storey to read; needed when spaces sit on several.
        default_type : str, optional
            Type of a space with neither ``LongName`` nor ``ObjectType``.

        Returns
        -------
        Plan
            Rooms from ``IfcSpace``, walls from ``IfcWall``, the rooms' bounding box as
            outline.

        Raises
        ------
        InvalidInput
            Unreadable file, no space, ambiguous storey, unlabelled space.
        UnsupportedInput
            ``ifcopenshell`` missing, or a footprint that is not an axis-aligned rectangle
            or needs a geometry kernel.
        """
        from archlux.io import load_ifc_plan

        return load_ifc_plan(path, storey=storey, default_type=default_type)

    def repair_report(
        self,
        before: Plan,
        regulation: Regulation,
        *,
        lang: Literal["en", "fr"] = "en",
        not_checked: tuple[str, ...] = (),
    ) -> str:
        """Report what the repair changed, room by room, for an architect (PLAN.md 5.5).

        Facade over :func:`archlux.certify.repair.render_repair`, reached through
        :mod:`archlux.certify.report` by local import, like :meth:`Certificate.report`
        (ADR-5 exemption).

        Parameters
        ----------
        before : Plan
            The plan as proposed; ``self`` is the repaired one.
        regulation : Regulation
            The regulation the repair enforced.
        lang : {"en", "fr"}, optional
            Language of the report.
        not_checked : tuple of str, optional
            Rules the regulation leaves unchecked, e.g. a preset's ``not_checked``.

        Returns
        -------
        str
            Verdict, room table (before, after, minimum, margin, wall move), widths, what
            limited the repair, and what is not checked.
        """
        from archlux.certify.report import render_repair

        return render_repair(before, self, regulation, lang=lang, not_checked=not_checked)

    def to_dxf(self, path: Path | str) -> None:
        """Write the rooms as ``LWPOLYLINE`` and the walls as ``LINE`` in a DXF file.

        Facade over :func:`archlux.export.dxf.to_dxf`, by local import, like
        :meth:`from_json` (ADR-5 exemption).

        Parameters
        ----------
        path
            Target ``.dxf`` file.

        Raises
        ------
        InvariantViolation
            The plan has a blocking geometric pathology (overlap, gap...).
        """
        from archlux.export import to_dxf

        to_dxf(self, path)

    def to_ifc(self, path: Path | str, *, validate: bool = True) -> ExportReport:
        """Write the plan as IFC4 and return the report of the export.

        Facade over :func:`archlux.export.ifc.to_ifc`. With ``validate`` (default), a
        pathological plan is not written: the report says why, nothing is raised.

        Parameters
        ----------
        path
            Target ``.ifc`` file.
        validate
            Whether to refuse writing a pathological plan.

        Returns
        -------
        ExportReport
            The report of the export.
        """
        from archlux.export import to_ifc

        return to_ifc(self, path, validate=validate)

    def to_svg(self, path: Path | str, *, title: str = "", walls: tuple[Wall, ...] = ()) -> None:
        """Draw the plan as a standalone SVG file, valid or not (the diagnostic use).

        Facade over :func:`archlux.export.svg.render` (exported as ``render_svg``).
        ``walls`` adds walls to draw, typically ``ctx.structure.load_bearing_walls``.

        Parameters
        ----------
        path
            Target ``.svg`` file.
        title
            Label drawn at the top.
        walls
            Extra walls to draw.
        """
        from archlux.export import render_svg

        Path(path).write_text(render_svg(self, title=title, walls=walls), encoding="utf-8")


FIELDS_VECTOR = ("x", "y", "w", "h")
"""Per-room fields of :func:`vectorize`'s output, in order."""


def vectorize(plan: Plan) -> FloatVector:
    """Flatten a plan to ``(x, y, w, h)`` per room, in ``plan.rooms`` order.

    The plain conversion, with no solver-specific layout: a caller that only wants a
    numeric encoding of the geometry does not need to reach into ``geom`` for it. The
    decision-vector encoding a polytope actually solves against, ordered by a specific
    index and possibly counting slack variables, stays
    :func:`archlux.geom.polytope.vectorize`; the two are not interchangeable.

    Parameters
    ----------
    plan : Plan
        Plan to encode.

    Returns
    -------
    numpy.ndarray
        Shape ``(4 * len(plan.rooms),)``, ``FIELDS_VECTOR`` repeated once per room.

    Examples
    --------
    >>> plan = Plan(rooms=(Room(id="a", type="living_room", x=0.0, y=0.0, w=3.0, h=4.0),))
    >>> vectorize(plan)
    array([0., 0., 3., 4.])
    """
    # Local import: numpy is not part of `import archlux`'s budget (PLAN.md 3.13), and
    # `types` is loaded eagerly by the package root.
    import numpy as np

    return np.array([(room.x, room.y, room.w, room.h) for room in plan.rooms], dtype=float).ravel()


# ======================================================================================
# Contexte
# ======================================================================================


@dataclass(frozen=True, slots=True)
class Orientation:
    """Azimuth of the plan, in degrees. A **circular** variable: see :mod:`archlux.orient`.

    Treating 359° and 1° as far apart gives wrong conclusions. Every statistic on this
    field goes through :mod:`archlux.orient.circular`.
    """

    deg: float


@dataclass(frozen=True, slots=True)
class Regulation:
    """Regulatory thresholds: minimum areas and widths per room type.

    A regulation is **data**, not code: changing the regulations must never require
    changing ``geom`` or ``lmo``.
    """

    min_areas: tuple[tuple[str, float], ...]
    min_width: float = 1.80

    def min_area(self, room_type: str) -> float:
        """Minimum area required for ``room_type``, in square metres.

        Parameters
        ----------
        room_type : str
            Program category, as carried by :attr:`Room.type`.

        Returns
        -------
        float
            The threshold, or ``0.0`` if the type is not regulated. An unknown type does
            not raise: "no threshold" and "zero threshold" have the same effect on the
            polytope, and telling them apart would push the nuance onto every caller.

        Complexity
        ----------
        O(k), k = number of regulated types: a handful in practice.
        """
        for known_type, threshold in self.min_areas:
            if known_type == room_type:
                return threshold
        return 0.0


@dataclass(frozen=True, slots=True)
class Structure:
    """Load-bearing structure: what the solver may not move."""

    load_bearing_walls: tuple[Wall, ...]
    columns: tuple[Point, ...] = ()

    @classmethod
    def from_dxf(
        cls, path: Path | str, layer: str = "LOAD_BEARING", *, scale: float | None = None
    ) -> Structure:
        """Read the load-bearing walls and columns of a DXF layer (needs the extra ``cad``).

        Facade over :func:`archlux.io.dxf_io.load_dxf_structure`, by local import (ADR-5
        exemption).

        Parameters
        ----------
        path : Path or str
            The ``.dxf`` file.
        layer : str, optional
            Layer of the walls (``LINE``, polylines) and columns (``POINT``, ``CIRCLE``).
        scale : float, optional
            Metres per drawing unit, overriding the file's ``$INSUNITS``.

        Returns
        -------
        Structure
            The load-bearing structure.

        Raises
        ------
        InvalidInput
            Unreadable file, or nothing on the layer.
        UnsupportedInput
            ``ezdxf`` missing, or a polyline with arc segments.
        """
        from archlux.io import load_dxf_structure

        return load_dxf_structure(path, layer, scale=scale)

    @classmethod
    def from_ifc(cls, path: Path | str, *, storey: str | None = None) -> Structure:
        """Read the load-bearing walls and columns of one IFC floor (needs the extra ``bim``).

        Facade over :func:`archlux.io.ifc_io.load_ifc_structure`, by local import (ADR-5
        exemption).

        Parameters
        ----------
        path : Path or str
            The ``.ifc`` file.
        storey : str, optional
            ``Name`` of the storey to read; needed when spaces sit on several.

        Returns
        -------
        Structure
            Walls whose ``Pset_WallCommon.LoadBearing`` is true, and ``IfcColumn`` origins.

        Raises
        ------
        InvalidInput
            Unreadable file, or ambiguous storey.
        UnsupportedInput
            ``ifcopenshell`` missing, or a load-bearing wall without an axis.
        """
        from archlux.io import load_ifc_structure

        return load_ifc_structure(path, storey=storey)


@dataclass(frozen=True, slots=True)
class Context:
    """Everything that is not the plan: structure, orientation, outline, regulation.

    Separating ``Plan`` and ``Context`` is what lets ``legalize`` have two arguments and
    not twelve, and makes the context reusable over a batch of plans.
    """

    structure: Structure
    orientation: Orientation
    regulation: Regulation
    program: tuple[str, ...] = ()
    outline: tuple[Point, ...] = field(default=(), kw_only=True)
    """Outline of the site. Empty means "the outline of the plan": ``legalize`` takes
    ``plan.outline`` then (an outline given here wins over the plan's)."""


# ======================================================================================
# Certificate: the two guarantees, separated by construction
# ======================================================================================


@dataclass(frozen=True, slots=True)
class GeometricProof:
    """**Exact** guarantee, verified independently of the solver.

    This type holds **no probability field** and must never hold one. It is the thesis of
    the project written into the type system: a proof and a prediction are not of the
    same kind, and nothing must allow them to be mixed.
    """

    valid: bool
    overlap: bool
    gaps: bool
    areas_ok: bool
    structure_kept: bool
    max_displacement: float
    violations: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """A valid proof reports no fault; a displacement is never negative or NaN.

        ``inf`` is allowed: an unbounded displacement is how an invalid proof reports a
        NaN reference.
        """
        if not self.max_displacement >= 0.0:
            raise InvalidInput("max_displacement", f"must be >= 0, got {self.max_displacement}")
        if self.valid and (
            self.overlap
            or self.gaps
            or not self.areas_ok
            or not self.structure_kept
            or self.violations
        ):
            raise InvalidInput(
                "valid", "a valid proof cannot report an overlap, a gap or any violation"
            )


Regime = Literal["exchangeable", "selected", "policy_calibrated", "selection_adjusted"]
"""Under which assumption a conformal bound was computed (PLAN.md batch 1.6).

- ``"exchangeable"``: the plan is exchangeable with the calibration set (for example a
  held-out plan). The nominal coverage ``1 - alpha`` is guaranteed, marginally.
- ``"selected"``: the plan was chosen by the optimizer to maximize the prediction.
  Exchangeability is broken twice, by distribution shift and by the winner's curse (the
  argmax goes where the surrogate overestimates), so the nominal coverage is **not**
  guaranteed until the chosen plan is re-evaluated by the oracle.
- ``"policy_calibrated"``: the plan was chosen by the optimizer, but the calibration
  scores were computed on the outputs of **that same frozen policy** (same surrogate,
  same settings), run on input plans exchangeable with this one. The nominal coverage
  then holds again, marginally over such inputs (``results/j5_selection.md``: 91.3 %
  measured for a 90 % target, on synthetic two-room plans). It says nothing about a
  plan produced with other settings, which :func:`archlux.legalize` refuses.
- ``"selection_adjusted"``: the plan was returned by that same frozen policy **and then
  kept** by a randomized selection rule with known keep probabilities
  (:func:`archlux.solve.selection.select_randomized`). Weighted conformal scores of the
  policy's outputs, weighted by those probabilities, restore the nominal coverage
  marginally over start plans exchangeable with the calibration starts and over the
  randomized keep (:mod:`archlux.uq.weighted`, PLAN.md 6.4). Only
  :func:`archlux.uq.weighted.bound_weighted` issues it. It says nothing about a plan
  kept by any other rule (a hard threshold, the best of a batch, a hand pick).
"""

REGIMES: tuple[Regime, ...] = (
    "exchangeable",
    "selected",
    "policy_calibrated",
    "selection_adjusted",
)


@dataclass(frozen=True, slots=True)
class PerformanceBound:
    """**Probabilistic** guarantee: an interval with coverage ``≥ 1 − α``.

    ``coverage`` and ``n_calibration`` are mandatory: a conformal bound without its
    coverage level or its calibration size cannot be verified, hence is worthless.
    ``regime`` is mandatory for the same reason: a coverage computed for an exchangeable
    plan does not hold for a plan the optimizer selected (:data:`Regime`).
    """

    indicator: Indicator
    value: float
    lower: float
    upper: float
    coverage: float
    n_calibration: int
    regime: Regime

    def __post_init__(self) -> None:
        """Refuse a bound without calibration, an out-of-range coverage or regime."""
        if self.n_calibration < 1:
            raise InvariantViolation(("n_calibration must be >= 1",))
        if not 0.0 < self.coverage <= 1.0:
            raise InvariantViolation((f"couverture hors ]0, 1] : {self.coverage}",))
        if self.regime not in REGIMES:
            raise InvariantViolation((f"unknown regime {self.regime!r}, expected {REGIMES}",))
        if not self.lower <= self.upper:
            raise InvariantViolation((f"inverted interval: {self.lower} > {self.upper}",))

    @property
    def coverage_guaranteed(self) -> bool:
        """True only when the nominal coverage holds (marginally, see :data:`Regime`).

        Returns
        -------
        bool
            ``True`` in the exchangeable, policy-calibrated and selection-adjusted
            regimes, each under its own assumptions (:data:`Regime`); ``False`` for a
            selected plan bounded by a passive calibration.
        """
        return self.regime in ("exchangeable", "policy_calibrated", "selection_adjusted")


@dataclass(frozen=True, slots=True)
class ModelTrace:
    """Model fingerprint and calibration size: fields of the benchmark manifest.

    ``weights_fingerprint`` is a fingerprint (SHA), never the tensor itself.
    """

    weights_fingerprint: str
    calibration_n: int
    alpha: float

    def __post_init__(self) -> None:
        """Validate fingerprint, calibration size and level α."""
        if not self.weights_fingerprint:
            raise InvariantViolation(("weights fingerprint is required",))
        if self.calibration_n < 1:
            raise InvariantViolation(("calibration_n must be >= 1",))
        if not 0.0 < self.alpha < 1.0:
            raise InvariantViolation((f"alpha hors ]0, 1[ : {self.alpha}",))

    def __getitem__(self, key: str) -> str | int | float:
        """Dictionary access for manifest assertions (`MILESTONE-6`).

        Parameters
        ----------
        key
            Field name.

        Returns
        -------
        str, int or float
            The value of that field.
        """
        try:
            return getattr(self, key)  # type: ignore[no-any-return]
        except AttributeError as exc:
            raise KeyError(key) from exc


@dataclass(frozen=True, slots=True)
class Manifest:
    """Reproducibility trace emitted at every run, without exception.

    The fields are tuples of pairs, not ``dict``: the manifest is frozen and must
    serialize in a stable order, otherwise its fingerprint is not reproducible.
    """

    version: str
    timestamp: str
    seed: int
    data_fingerprint: str | None = None
    split: str | None = None
    environment: tuple[tuple[str, str], ...] = ()
    parameters: tuple[tuple[str, str], ...] = ()
    model: ModelTrace | None = None


Evidence = Literal["exact", "numeric", "refused"]
"""Nature of a geometric validation (:class:`archlux.certify.validation.ValidationReport`).

- ``"exact"``: every hard constraint settled in exact rational arithmetic against a
  declared tolerance;
- ``"numeric"``: at least one relied on a floating-point computation with tolerance
  (GEOS): a numerical validation, not a proof;
- ``"refused"``: a hard constraint is violated or could not be checked.
"""


@dataclass(frozen=True, slots=True)
class ValidationSummary:
    """What the independent validator established on the returned plan, in brief.

    Built by :meth:`archlux.certify.validation.ValidationReport.to_summary`; the full
    report (one measure per constraint) is recomputed on demand by
    :func:`archlux.certify.validate_plan`. Hashable, unlike the report.

    Attributes
    ----------
    evidence : {"exact", "numeric", "refused"}
        See :data:`Evidence`.
    plan_fingerprint : str
        Fingerprint of the plan checked: the summary is about that geometry only.
    checked : tuple of str
        Identifiers of the hard constraints found satisfied.
    failing : tuple of str
        Identifiers of the hard constraints violated or unknown.
    not_applicable : tuple of str
        Identifiers of the constraints skipped (no budget, no opening...).
    scope : tuple of str
        What the validation never establishes (building code, fire safety, daylight...).
    """

    evidence: Evidence
    plan_fingerprint: str
    checked: tuple[str, ...] = ()
    failing: tuple[str, ...] = ()
    not_applicable: tuple[str, ...] = ()
    scope: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Refuse an unknown evidence, or a non-refused summary with failing checks."""
        if self.evidence not in ("exact", "numeric", "refused"):
            raise InvalidInput("evidence", f"unknown evidence {self.evidence!r}")
        if (self.evidence == "refused") != bool(self.failing):
            raise InvalidInput("evidence", "refused if and only if a hard check fails")

    @property
    def valid(self) -> bool:
        """``True`` iff no hard constraint failed.

        Returns
        -------
        bool
            The validator's verdict.
        """
        return self.evidence != "refused"


@dataclass(frozen=True, slots=True)
class OptimizationStatus:
    """How the Frank-Wolfe run that produced the plan stopped.

    A plan from a run that did not converge is still geometrically valid (every iterate
    stays in the domain) but must not be described as optimised.

    Attributes
    ----------
    status : str
        Stop status (:data:`archlux.solve.trace.StopStatus`).
    iterations : int
        Iterations run.
    gap : float
        Frank-Wolfe gap at the returned point (``inf`` when unknown). A stationarity
        measure, never an optimality certificate (no shipped surrogate is concave).
    """

    status: str
    iterations: int
    gap: float

    @property
    def converged(self) -> bool:
        """Whether the run reached its stationarity tolerance.

        Returns
        -------
        bool
            ``True`` only for the ``converged`` status.
        """
        return self.status == "converged"


@dataclass(frozen=True, slots=True)
class Certificate:
    """Exact proof + optional probabilistic bound + dual diagnostic.

    ``performance`` is ``None`` in classic legalization: there is then nothing
    probabilistic to claim, and the certificate must say so rather than suggest it.

    Attributes
    ----------
    duaux : tuple of (str, float)
        Dual prices **already translated** through ``Polytope.origins``:
        ``("load-bearing wall p1 at x = 6 m: ...", 4.1)``. Never a bare row index.
    validation : ValidationSummary or None
        Verdict of the independent validator on the returned plan (``None`` on
        certificates built before it existed, or by hand).
    optimization : OptimizationStatus or None
        How Frank-Wolfe stopped; ``None`` in classic mode (no optimization).
    """

    geometry: GeometricProof
    performance: PerformanceBound | None = None
    duals: tuple[tuple[str, float], ...] = ()
    manifest: Manifest | None = None
    validation: ValidationSummary | None = None
    optimization: OptimizationStatus | None = None

    def report(self) -> str:
        """Render the certificate as text, ``[EXACT]`` and ``[PREDICTION]`` sections.

        Facade over :func:`archlux.certify.report.render`, by local import: same pattern
        as :meth:`Plan.from_json`, same nominal exemption (ADR-5). The rendering itself
        stays in ``certify``: this type does not know how to format, only whom to ask.

        Returns
        -------
        str
            A readable report. The two kinds of guarantee are always visually separated
            and never aggregated into a single score.
        """
        from archlux.certify.report import render

        return render(self)


DEPRECATED_NAMES: Final = MappingProxyType(
    {
        "Piece": "Room",
        "Mur": "Wall",
        "Ouverture": "Opening",
        "Contexte": "Context",
        "Referentiel": "Regulation",
        "Certificat": "Certificate",
        "PreuveGeometrique": "GeometricProof",
        "BornePerformance": "PerformanceBound",
        "Manifeste": "Manifest",
        "ModeleTrace": "ModelTrace",
        "Indicateur": "Indicator",
    }
)
"""Former French names of the model classes, kept as deprecated aliases until 1.0.0 (ADR 0001,
PLAN.md 3.9 wave 2). Not part of ``__all__``."""

__getattr__ = lazy_aliases(
    __name__,
    {old: Alias(globals()[new], f"archlux.types.{new}") for old, new in DEPRECATED_NAMES.items()},
)
