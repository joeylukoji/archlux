"""Data model of the independent validator: constraint specs, results, report.

Split from :mod:`archlux.certify.validation` (tech-debt D1); import from there.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite
from typing import Literal, Protocol, TypeVar

from archlux.errors import InvalidInput
from archlux.geom.rectilinear import RectilinearRoom
from archlux.tolerances import SNAP_M
from archlux.types import Context, Evidence, Plan, Room, ValidationSummary

ConstraintKind = Literal["hard", "soft"]
"""``hard``: an accepted plan never violates it; ``soft``: reported, never blocking."""


ConstraintStatus = Literal["satisfied", "violated", "unknown"]
"""Outcome of one check; ``unknown`` when the check could not be carried out."""


Method = Literal["exact_rational", "geos_tolerance"]
"""How a result was obtained (see the module docstring)."""


NOT_COVERED: tuple[str, ...] = (
    "building code compliance",
    "accessibility",
    "fire safety",
    "structural soundness",
    "constructibility",
    "daylight performance",
)
"""What a :class:`ValidationReport` never establishes, whatever its verdict."""


_REPORT_VERSION = 1


_T = TypeVar("_T", bound=str)


@dataclass(frozen=True, slots=True, kw_only=True)
class ConstraintSpec:
    """Declaration of one checked rule.

    Attributes
    ----------
    id : str
        Stable identifier (``rooms.no_overlap``, ``cut.area_bedroom``...).
    description : str
        What the rule requires, in one sentence.
    kind : ConstraintKind
        ``hard`` or ``soft``.
    severity : str
        ``error`` for a hard rule, ``warning`` for a soft one.
    method : Method
        How the rule is checked.
    tolerance : float
        Declared tolerance of the check, in ``unit``.
    unit : str
        Unit of the measure and of the tolerance (``m``, ``m2``, ``count``).
    params : tuple of (str, str)
        Parameters of the rule (a budget, a minimum), as text.
    """

    id: str
    description: str
    kind: ConstraintKind
    severity: str
    method: Method
    tolerance: float
    unit: str
    params: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class ConstraintResult:
    """Result of checking one :class:`ConstraintSpec` on one plan.

    Attributes
    ----------
    spec : ConstraintSpec
        The rule checked.
    status : ConstraintStatus
        ``satisfied``, ``violated`` or ``unknown``.
    measure : float or None
        Worst case measured, in ``spec.unit`` (``None`` when nothing could be measured).
    reason : str
        Why the status holds, in one sentence; the offending elements when violated.
    """

    spec: ConstraintSpec
    status: ConstraintStatus
    measure: float | None
    reason: str

    def to_dict(self) -> dict[str, object]:
        """Serialize to JSON-compatible values.

        Returns
        -------
        dict
            The result, its spec flattened alongside.
        """
        spec = self.spec
        return {
            "id": spec.id,
            "description": spec.description,
            "kind": spec.kind,
            "severity": spec.severity,
            "method": spec.method,
            "tolerance": spec.tolerance,
            "unit": spec.unit,
            "params": [list(pair) for pair in spec.params],
            "status": self.status,
            "measure": self.measure,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> ConstraintResult:
        """Rebuild a result from :meth:`to_dict`.

        Parameters
        ----------
        data : dict
            Output of :meth:`to_dict`.

        Returns
        -------
        ConstraintResult
            The same result.
        """
        params = data["params"]
        assert isinstance(params, list)
        measure = data["measure"]
        spec = ConstraintSpec(
            id=str(data["id"]),
            description=str(data["description"]),
            kind=_literal(data["kind"], ("hard", "soft")),
            severity=str(data["severity"]),
            method=_literal(data["method"], ("exact_rational", "geos_tolerance")),
            tolerance=float(str(data["tolerance"])),
            unit=str(data["unit"]),
            params=tuple((str(k), str(v)) for k, v in params),
        )
        return cls(
            spec=spec,
            status=_literal(data["status"], ("satisfied", "violated", "unknown")),
            measure=None if measure is None else float(str(measure)),
            reason=str(data["reason"]),
        )


def _literal(value: object, allowed: tuple[_T, ...]) -> _T:
    """Narrow a deserialized string to one of the allowed literals.

    Parameters
    ----------
    value : object
        Value read back.
    allowed : tuple of str
        Accepted values.

    Returns
    -------
    str
        ``value``, typed as the literal.

    Raises
    ------
    InvalidInput
        If ``value`` is not allowed: a tampered report is refused, not reinterpreted.
    """
    for candidate in allowed:
        if value == candidate:
            return candidate
    raise InvalidInput("report", f"{value!r} is not one of {allowed}")


@dataclass(frozen=True, slots=True, kw_only=True)
class ValidationReport:
    """Every constraint checked on one plan, and what follows from them.

    Attributes
    ----------
    results : tuple of ConstraintResult
        One result per constraint checked, in a fixed order.
    not_applicable : tuple of (str, str)
        Constraints skipped, with the reason (no budget given, no opening...).
    plan_fingerprint : str
        :func:`plan_fingerprint` of the plan checked: the report is about that plan only.
    scope : tuple of str
        What the report does not establish (:data:`NOT_COVERED`).
    """

    results: tuple[ConstraintResult, ...]
    not_applicable: tuple[tuple[str, str], ...] = ()
    plan_fingerprint: str = ""
    scope: tuple[str, ...] = field(default=NOT_COVERED)

    @property
    def valid(self) -> bool:
        """``True`` iff every hard constraint is ``satisfied`` (none violated nor unknown).

        Returns
        -------
        bool
            The verdict of the report.
        """
        return all(r.status == "satisfied" for r in self.results if r.spec.kind == "hard")

    @property
    def violated(self) -> tuple[ConstraintResult, ...]:
        """Hard and soft results that are ``violated``.

        Returns
        -------
        tuple of ConstraintResult
            The violated constraints, in check order.
        """
        return tuple(r for r in self.results if r.status == "violated")

    @property
    def unknown(self) -> tuple[ConstraintResult, ...]:
        """Results that could not be established.

        Returns
        -------
        tuple of ConstraintResult
            The constraints left ``unknown``, in check order.
        """
        return tuple(r for r in self.results if r.status == "unknown")

    @property
    def evidence(self) -> Evidence:
        """``exact`` when every hard result is exact, ``numeric`` otherwise; ``refused``.

        Returns
        -------
        Evidence
            ``refused`` for an invalid plan; ``exact`` when every hard constraint was
            settled in exact rational arithmetic; ``numeric`` when at least one relied on
            a floating-point computation with tolerance.
        """
        if not self.valid:
            return "refused"
        hard = (r for r in self.results if r.spec.kind == "hard")
        return "exact" if all(r.spec.method == "exact_rational" for r in hard) else "numeric"

    def result(self, constraint_id: str) -> ConstraintResult:
        """The result of one constraint, by identifier.

        Parameters
        ----------
        constraint_id : str
            Identifier of the constraint.

        Returns
        -------
        ConstraintResult
            Its result.

        Raises
        ------
        KeyError
            If that constraint was not checked.
        """
        for r in self.results:
            if r.spec.id == constraint_id:
                return r
        raise KeyError(constraint_id)

    def matches(self, plan: Plan) -> bool:
        """Whether this report was computed on ``plan`` (same geometry, bit for bit).

        Parameters
        ----------
        plan : Plan
            Plan the report is claimed for.

        Returns
        -------
        bool
            ``True`` iff the fingerprints agree.
        """
        return self.plan_fingerprint == plan_fingerprint(plan)

    def summary(self) -> str:
        """Plain-text summary: verdict, evidence, then one line per constraint.

        Returns
        -------
        str
            A few lines, stating the scope limits last.
        """
        verdict = "VALID" if self.valid else "NOT VALID"
        lines = [f"Geometric validation: {verdict} (evidence: {self.evidence})"]
        for r in self.results:
            measure = "-" if r.measure is None else f"{r.measure:.6g} {r.spec.unit}"
            lines.append(
                f"  [{r.spec.kind}] {r.spec.id:<26} {r.status:<9} {measure} "
                f"(tol {r.spec.tolerance:g}, {r.spec.method}): {r.reason}"
            )
        lines.extend(f"  [n/a] {cid}: {why}" for cid, why in self.not_applicable)
        lines.append("Not established: " + ", ".join(self.scope))
        return "\n".join(lines)

    def to_summary(self) -> ValidationSummary:
        """The hashable summary attached to :attr:`archlux.types.Certificate.validation`.

        Returns
        -------
        ValidationSummary
            Evidence, fingerprint, satisfied and failing hard constraints, skipped
            constraints and scope.
        """
        hard = [r for r in self.results if r.spec.kind == "hard"]
        return ValidationSummary(
            evidence=self.evidence,
            plan_fingerprint=self.plan_fingerprint,
            checked=tuple(r.spec.id for r in hard if r.status == "satisfied"),
            failing=tuple(r.spec.id for r in hard if r.status != "satisfied"),
            not_applicable=tuple(cid for cid, _ in self.not_applicable),
            scope=self.scope,
        )

    def to_dict(self) -> dict[str, object]:
        """Serialize to JSON-compatible values.

        Returns
        -------
        dict
            The report, with its verdict and evidence for readers without archlux.
        """
        return {
            "version": _REPORT_VERSION,
            "valid": self.valid,
            "evidence": self.evidence,
            "plan_fingerprint": self.plan_fingerprint,
            "results": [r.to_dict() for r in self.results],
            "not_applicable": [list(pair) for pair in self.not_applicable],
            "scope": list(self.scope),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> ValidationReport:
        """Rebuild a report from :meth:`to_dict`; the verdict is recomputed, not trusted.

        Parameters
        ----------
        data : dict
            Output of :meth:`to_dict`.

        Returns
        -------
        ValidationReport
            The same report.

        Raises
        ------
        InvalidInput
            If the stored verdict or evidence disagrees with the stored results.
        """
        results, skipped, scope = data["results"], data["not_applicable"], data["scope"]
        assert isinstance(results, list) and isinstance(skipped, list)
        assert isinstance(scope, list)
        report = cls(
            results=tuple(ConstraintResult.from_dict(r) for r in results),
            not_applicable=tuple((str(a), str(b)) for a, b in skipped),
            plan_fingerprint=str(data["plan_fingerprint"]),
            scope=tuple(str(s) for s in scope),
        )
        if data.get("valid") != report.valid or data.get("evidence") != report.evidence:
            raise InvalidInput("report.valid", "stored verdict disagrees with the stored results")
        return report


class ExtraConstraint(Protocol):
    """A constraint added during optimization, checked with the original ones."""

    @property
    def spec(self) -> ConstraintSpec:
        """Declaration of the constraint."""
        ...

    def check(self, plan: Plan, ctx: Context) -> ConstraintResult:
        """Check the constraint on the final plan.

        Parameters
        ----------
        plan : Plan
            Final plan.
        ctx : Context
            Its context.

        Returns
        -------
        ConstraintResult
            The result, its ``spec`` being :attr:`spec`.
        """
        ...


_FIELDS = ("x", "y", "w", "h")


@dataclass(frozen=True, slots=True)
class _Linear:
    """``sum(coefficient * room.field) <= rhs + tolerance``, checked exactly."""

    spec: ConstraintSpec
    terms: tuple[tuple[str, str, float], ...]
    rhs: float

    def check(self, plan: Plan, ctx: Context) -> ConstraintResult:
        """Evaluate the left-hand side exactly on the plan.

        Parameters
        ----------
        plan : Plan
            Final plan.
        ctx : Context
            Unused: a linear constraint only reads room coordinates.

        Returns
        -------
        ConstraintResult
            ``unknown`` if a room is missing, the excess over ``rhs`` otherwise.
        """
        del ctx
        by_id = {room.id: room for room in plan.rooms}
        missing = sorted({room_id for room_id, _, _ in self.terms} - set(by_id))
        if missing:
            return _unknown(self.spec, f"rooms not in the plan: {missing}")
        lhs = sum(
            (Fraction(c) * Fraction(getattr(by_id[r], f)) for r, f, c in self.terms),
            Fraction(0),
        )
        excess = lhs - Fraction(self.rhs)
        ok = excess <= Fraction(self.spec.tolerance)
        return _result(self.spec, ok, float(excess), f"lhs - rhs = {float(excess):.6g}")


def linear_constraint(
    constraint_id: str,
    terms: tuple[tuple[str, str, float], ...],
    rhs: float,
    *,
    description: str = "",
    tolerance: float = SNAP_M,
) -> ExtraConstraint:
    """A hard linear inequality over room coordinates, for constraints added on the way.

    Parameters
    ----------
    constraint_id : str
        Identifier, e.g. ``cut.area_bed``.
    terms : tuple of (str, str, float)
        ``(room id, field, coefficient)``; ``field`` is one of ``x``, ``y``, ``w``, ``h``.
    rhs : float
        Right-hand side: the constraint is ``sum(coefficient * field) <= rhs``.
    description : str, optional
        Human description; a default one is derived from the terms.
    tolerance : float, optional
        Accepted excess over ``rhs``, in the unit of the terms (metres by default).

    Returns
    -------
    ExtraConstraint
        A constraint to pass to :func:`validate_plan` through ``extra``.

    Raises
    ------
    InvalidInput
        If a field is not one of ``x``, ``y``, ``w``, ``h``.

    Examples
    --------
    >>> from archlux.types import Plan, Room
    >>> cut = linear_constraint("cut.width_a", (("a", "w", -1.0),), -2.0)
    >>> plan = Plan(rooms=(Room(id="a", type="bedroom", x=0.0, y=0.0, w=3.0, h=3.0),))
    >>> cut.check(plan, None).status  # doctest: +SKIP
    'satisfied'
    """
    bad = [f for _, f, _ in terms if f not in _FIELDS]
    if bad:
        raise InvalidInput("terms", f"unknown room fields {bad}: expected one of {_FIELDS}")
    text = " + ".join(f"{c:g}*{r}.{f}" for r, f, c in terms) + f" <= {rhs:g}"
    spec = ConstraintSpec(
        id=constraint_id,
        description=description or text,
        kind="hard",
        severity="error",
        method="exact_rational",
        tolerance=tolerance,
        unit="m",
        params=(("inequality", text),),
    )
    return _Linear(spec, terms, rhs)


def _result(spec: ConstraintSpec, ok: bool, measure: float | None, reason: str) -> ConstraintResult:
    status: ConstraintStatus = "satisfied" if ok else "violated"
    return ConstraintResult(spec=spec, status=status, measure=measure, reason=reason)


def _unknown(spec: ConstraintSpec, reason: str) -> ConstraintResult:
    return ConstraintResult(spec=spec, status="unknown", measure=None, reason=reason)


def _hard(
    cid: str, description: str, method: Method, tolerance: float, unit: str, **params: object
) -> ConstraintSpec:
    return ConstraintSpec(
        id=cid,
        description=description,
        kind="hard",
        severity="error",
        method=method,
        tolerance=tolerance,
        unit=unit,
        params=tuple((k, str(v)) for k, v in params.items()),
    )


def _q(value: float) -> Fraction:
    """The float read as an exact rational.

    Parameters
    ----------
    value : float
        Stored coordinate or tolerance.

    Returns
    -------
    Fraction
        Its exact value: no rounding happens.
    """
    return Fraction(value)


def _box(room: Room) -> tuple[Fraction, Fraction, Fraction, Fraction]:
    x0, y0 = _q(room.x), _q(room.y)
    return x0, y0, x0 + _q(room.w), y0 + _q(room.h)


def _listing(items: list[str], limit: int = 5) -> str:
    shown = ", ".join(items[:limit])
    return shown + (f" (+{len(items) - limit} more)" if len(items) > limit else "")


def _finite_rooms(plan: Plan) -> bool:
    return all(
        all(isfinite(v) for v in (r.x, r.y, r.w, r.h)) and r.w > 0.0 and r.h > 0.0
        for r in plan.rooms
    )


def _merged_ids(merges: tuple[RectilinearRoom, ...]) -> set[str]:
    return {rect.id for fused in merges for rect in fused.rectangles}


def plan_fingerprint(plan: Plan) -> str:
    """SHA-256 of the plan geometry, bit for bit (``float.hex``), certificate excluded.

    Parameters
    ----------
    plan : Plan
        Plan to fingerprint.

    Returns
    -------
    str
        Hex digest; any change of a coordinate, an id, a type or an opening changes it.
    """
    parts: list[str] = []
    for r in sorted(plan.rooms, key=lambda r: r.id):
        parts.append(
            "R|" + "|".join([r.id, r.type, *(float(v).hex() for v in (r.x, r.y, r.w, r.h))])
        )
    for w in sorted(plan.walls, key=lambda w: w.id):
        coords = (*w.a, *w.b, w.thickness)
        parts.append(
            "W|" + "|".join([w.id, str(w.load_bearing), *(float(v).hex() for v in coords)])
        )
    for o in sorted(plan.openings, key=lambda o: o.id):
        values = (o.s, o.relative_width, o.sill_height, o.head_height)
        parts.append("O|" + "|".join([o.id, o.wall_id, *(float(v).hex() for v in values)]))
    parts.extend("C|" + float(x).hex() + "|" + float(y).hex() for x, y in plan.outline)
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()
