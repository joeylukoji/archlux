r"""Independent, exact verification of an infeasibility certificate (PLAN.md batch 1.5c).

The solver is never believed on its word (``ARCHITECTURE.md``). When the LP says
"infeasible", it returns multipliers ``y >= 0`` for the rows of ``A x <= b`` and free
multipliers ``z`` for the rows of ``A_eq x = b_eq``. Any admissible ``x`` then satisfies

.. math::

    r^\top x \le \beta, \qquad r = A^\top y + A_{eq}^\top z, \qquad
    \beta = b^\top y + b_{eq}^\top z.

If even the smallest value of :math:`r^\top x` over the box of variable bounds exceeds
:math:`\beta`, no admissible ``x`` exists. That minimum is separable,
:math:`\sum_j \min(r_j l_j, r_j u_j)`, and it is computed here in exact rational
arithmetic: a float multiplier is an exact rational, so the conclusion is rigorous even
if the solver rounded. A noisy certificate can fail to verify; it can never verify a
feasible system.

Minimum areas
-------------
``w h >= a`` is not a row of ``A``, so a conflict that needs a minimum area cannot be
proved from the rows alone. The certificate may therefore also use tangents of the
hyperbola. For any slope ``p > 0`` and any ``w, h >= 0`` with ``w h >= a``, the
arithmetic-geometric mean inequality gives

.. math::

    p\,w + \frac{a}{p}\,h \;\ge\; 2\sqrt{p\,w \cdot \tfrac{a}{p}\,h} \;\ge\; 2a .

The certificate only names the room, ``p`` and a weight. The other coefficient ``a / p``
and the right-hand side ``2 a`` are rebuilt here as exact fractions from the minimum
area, so no tangent has to be trusted: a wrong slope gives a weak inequality, never a
false one. ``a`` is the minimum less ``AREA_PROOF_M2``, the deficit the plan proof
accepts, so that no plan it would accept is excluded.

Scope: the certificate proves infeasibility **of this polytope**, that is for the
relative order read from the proposed plan. Another order might admit a valid plan.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite
from typing import TYPE_CHECKING

from archlux.tolerances import AREA_PROOF_M2

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from scipy.sparse import csr_matrix

    from archlux.arrays import FloatVector
    from archlux.geom.polytope import Polytope

__all__ = ["AreaTangent", "FarkasCheck", "verify_infeasibility"]


@dataclass(frozen=True, slots=True)
class AreaTangent:
    """One use of a minimum area in a certificate: ``p w + (a / p) h >= 2 a``.

    Attributes
    ----------
    room : str
        Room whose minimum area is used.
    slope : float
        Coefficient ``p`` of the width, in metres, strictly positive.
    weight : float
        Multiplier of the inequality; a negative one (solver noise) counts as zero.
    """

    room: str
    slope: float
    weight: float


@dataclass(frozen=True, slots=True)
class FarkasCheck:
    """Outcome of the exact check of an infeasibility certificate.

    Attributes
    ----------
    verified : bool
        True if the certificate proves that the polytope is empty.
    margin : float
        ``min r^T x - beta`` over the bounds (positive when verified), as a float.
    reason : str
        Why the certificate does not verify, empty when it does.
    """

    verified: bool
    margin: float
    reason: str = ""


def _accumulate(
    rows: csr_matrix,
    b: FloatVector,
    raw_weights: FloatVector,
    r: list[Fraction],
    beta: Fraction,
    *,
    clip_negative: bool,
) -> Fraction:
    """Add ``weight * row`` into ``r`` (in place) and ``weight * b`` into ``beta``.

    Extracted from :func:`verify_infeasibility` (PLAN.md phase 4, block 9): the
    inequality rows (``clip_negative=True``, negative solver noise clipped to zero)
    and the equality rows (``clip_negative=False``, any sign) share this exact loop.

    Parameters
    ----------
    rows
        Rows of ``A`` or ``A_eq``.
    b
        Right-hand sides of those rows.
    raw_weights
        Multiplier of each row.
    r
        Combination ``A^T y``, updated in place.
    beta
        Running ``b^T y``.
    clip_negative
        Whether negative multipliers are clipped to zero.

    Returns
    -------
    Fraction
        The updated ``beta``.
    """
    for i in range(rows.shape[0]):
        raw = float(raw_weights[i])
        weight = Fraction(max(raw, 0.0)) if clip_negative else Fraction(raw)
        if weight == 0:
            continue
        beta += weight * Fraction(float(b[i]))
        for k in range(rows.indptr[i], rows.indptr[i + 1]):
            r[rows.indices[k]] += weight * Fraction(float(rows.data[k]))
    return beta


def _lowest_over_box(poly: Polytope, r: list[Fraction]) -> Fraction | str:
    """Minimum of ``r @ x`` over the box of variable bounds.

    Returns the name of the first unbounded variable whose bound the minimum would
    need, instead, when one is encountered.

    Parameters
    ----------
    poly
        Polytope providing the bounds.
    r
        Combination ``A^T y``.

    Returns
    -------
    Fraction or str
        The minimum, or the name of an unbounded variable it would need.
    """
    names = {column: name for name, column in poly.index.items()}
    lowest = Fraction(0)
    for j, coefficient in enumerate(r):
        if coefficient == 0:
            continue
        low, high = poly.bounds[j]
        bound = low if coefficient > 0 else high
        if not isfinite(bound):
            return names[j]
        lowest += coefficient * Fraction(bound)
    return lowest


def _exact_tangent(
    poly: Polytope, tangent: AreaTangent, minima: Mapping[str, float]
) -> tuple[int, int, Fraction] | str:
    """Columns and exact area of a tangent, or why it cannot be used.

    Parameters
    ----------
    poly
        Polytope providing the columns and their bounds.
    tangent
        Tangent named by the certificate.
    minima
        Minimum area of each room, by identifier.

    Returns
    -------
    tuple or str
        ``(width column, height column, area)``, or the reason of the refusal.
    """
    width, height = (poly.index.get(f"{tangent.room}.{side}") for side in ("w", "h"))
    area = Fraction(float(minima.get(tangent.room, 0.0))) - Fraction(AREA_PROOF_M2)
    if area <= 0 or tangent.slope <= 0 or width is None or height is None:
        return f"no minimum area to use for {tangent.room}"
    if poly.bounds[width][0] < 0 or poly.bounds[height][0] < 0:
        return f"a dimension of {tangent.room} may be negative"
    return width, height, area


def _finite(y: FloatVector, z: FloatVector | None, tangents: Sequence[AreaTangent]) -> bool:
    """Whether every number of the certificate is finite.

    Parameters
    ----------
    y
        Multipliers of ``A``.
    z
        Multipliers of ``A_eq``, or ``None``.
    tangents
        Area tangents.

    Returns
    -------
    bool
        ``True`` when no multiplier and no slope is infinite or undefined.
    """
    multipliers = [float(v) for v in y] + ([] if z is None else [float(v) for v in z])
    multipliers += [v for tangent in tangents for v in (tangent.slope, tangent.weight)]
    return all(isfinite(v) for v in multipliers)


def _add_tangents(
    poly: Polytope,
    tangents: Sequence[AreaTangent],
    minima: Mapping[str, float],
    r: list[Fraction],
    beta: Fraction,
) -> Fraction | str:
    """Add the area tangents, rebuilt exactly from the minima, to ``r`` and ``beta``.

    Parameters
    ----------
    poly
        Polytope providing the columns and their bounds.
    tangents
        Tangents named by the certificate.
    minima
        Minimum area of each room, by identifier.
    r
        Combination of the rows, updated in place.
    beta
        Running right-hand side.

    Returns
    -------
    Fraction or str
        The updated ``beta``, or why a tangent cannot be used.
    """
    for tangent in tangents:
        weight, slope = Fraction(max(tangent.weight, 0.0)), Fraction(tangent.slope)
        if weight == 0:
            continue
        exact = _exact_tangent(poly, tangent, minima)
        if isinstance(exact, str):
            return exact
        width, height, area = exact
        r[width] -= weight * slope
        r[height] -= weight * area / slope
        beta -= weight * 2 * area
    return beta


def verify_infeasibility(
    poly: Polytope,
    y: FloatVector,
    z: FloatVector | None,
    *,
    tangents: Sequence[AreaTangent] = (),
    minima: Mapping[str, float] | None = None,
) -> FarkasCheck:
    """Check exactly that ``(y, z)`` proves ``poly`` empty.

    With ``tangents``, the claim is that no point of ``poly`` meets the areas ``minima``.

    Parameters
    ----------
    poly : Polytope
        The system the certificate is about.
    y : numpy.ndarray
        One multiplier per row of ``A``; negative entries (solver noise) are clipped to
        zero, which keeps the combination valid.
    z : numpy.ndarray or None
        One multiplier per row of ``A_eq``, any sign; ``None`` means none.
    tangents : sequence of AreaTangent, optional
        Uses of the minimum areas, each rebuilt exactly before being added.
    minima : mapping of str to float, optional
        Minimum area of each room, in square metres. Taken from the regulation, never
        from the certificate.

    Returns
    -------
    FarkasCheck
        ``verified`` is True only if the proof holds in exact arithmetic.
    """
    if not _finite(y, z, tangents):
        return FarkasCheck(False, float("nan"), "non-finite multiplier")
    r = [Fraction(0)] * len(poly.index)
    beta = _accumulate(poly.A.tocsr(), poly.b, y, r, Fraction(0), clip_negative=True)
    if z is not None and poly.A_eq.shape[0]:
        beta = _accumulate(poly.A_eq.tocsr(), poly.b_eq, z, r, beta, clip_negative=False)

    with_areas = _add_tangents(poly, tangents, minima or {}, r, beta)
    if isinstance(with_areas, str):
        return FarkasCheck(False, float("nan"), with_areas)
    beta = with_areas

    lowest = _lowest_over_box(poly, r)
    if isinstance(lowest, str):
        return FarkasCheck(False, float("-inf"), f"unbounded variable {lowest}")

    margin = lowest - beta
    if margin > 0:
        return FarkasCheck(True, float(margin))
    return FarkasCheck(False, float(margin), "the combination does not exclude the box")
