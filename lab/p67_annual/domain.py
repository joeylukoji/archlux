"""Frank-Wolfe domain of a corpus house, with its facades pinned.

The order polytope anchors the bounding box of the outline, not its notches: on an L-,
T- or U-shaped house, a facade set back from the box can slide, and the windows read on
it are then off every room edge. For a daylight study the facades must stay where the
windows are. This module adds, to the legal domain used elsewhere (frozen contacts,
inner area chords, minimum-area shares of merged rooms), the tiling grid when it can be
deduced, and one equality per room edge lying on the outline: ``x = c``, ``x + w = c``,
``y = c`` or ``y + h = c``.
"""

from __future__ import annotations

from contextlib import suppress
from dataclasses import replace
from itertools import pairwise

import numpy as np
from scipy import sparse

from archlux.geom.graph import deduce_order
from archlux.geom.grid import deduce_grid
from archlux.geom.polytope import build_polytope, freeze_contacts, vectorize
from archlux.geom.rectilinear import minimum_area_shares
from archlux.geom.tiling import extend_tiling
from archlux.lmo.cuts import inner_area_constraints

_TOL = 1e-4


def _on_outline(outline, axis: int, value: float, lo: float, hi: float) -> bool:
    """Whether the segment ``axis = value`` over ``[lo, hi]`` lies on an outline edge."""
    for a, b in pairwise([*outline, outline[0]]):
        if abs(a[axis] - value) < _TOL and abs(b[axis] - value) < _TOL:
            other = 1 - axis
            s0, s1 = sorted((a[other], b[other]))
            if lo >= s0 - _TOL and hi <= s1 + _TOL and hi - lo > _TOL:
                return True
    return False


def pin_facades(poly, plan, outline):
    """Add ``edge = const`` for every room edge on the outline; return the polytope and count."""
    rows, cols, vals, rhs = [], [], [], []
    for room in plan.rooms:
        k = {f: poly.index[f"{room.id}.{f}"] for f in "xywh"}
        edges = (
            (0, room.x, room.y, room.y + room.h, (k["x"],)),
            (0, room.x + room.w, room.y, room.y + room.h, (k["x"], k["w"])),
            (1, room.y, room.x, room.x + room.w, (k["y"],)),
            (1, room.y + room.h, room.x, room.x + room.w, (k["y"], k["h"])),
        )
        for axis, value, lo, hi, terms in edges:
            if _on_outline(outline, axis, value, lo, hi):
                for c in terms:
                    rows.append(len(rhs))
                    cols.append(c)
                    vals.append(1.0)
                rhs.append(value)
    if not rhs:
        return poly, 0
    extra = sparse.coo_matrix((vals, (rows, cols)), shape=(len(rhs), len(poly.index))).tocsr()
    a_eq = sparse.vstack([poly.A_eq, extra], format="csr") if poly.A_eq.shape[0] else extra
    b_eq = np.concatenate([poly.b_eq, rhs]) if poly.A_eq.shape[0] else np.asarray(rhs)
    labels = poly.eq_labels() + tuple(f"facade {i}" for i in range(len(rhs)))
    return replace(poly, A_eq=a_eq, b_eq=b_eq, origins_eq=labels), len(rhs)


def build(item: dict):
    """``(plan, ctx, base, x0, domain, shares)`` of a corpus house, facades pinned."""
    plan, ctx = item["plan"], item["ctx"]
    base = build_polytope(deduce_order(plan, structure=ctx.structure), ctx)
    x0 = vectorize(plan, base.index)
    shares = minimum_area_shares(plan.rooms, tuple(item["merges"]), ctx.regulation)
    domain = inner_area_constraints(freeze_contacts(base, x0), x0, ctx, plan.rooms, minima=shares)
    with suppress(Exception):  # no grid: contacts stay frozen, facades are pinned below
        domain = extend_tiling(domain, deduce_grid(plan, ctx))
    domain, _ = pin_facades(domain, plan, ctx.outline)
    return plan, ctx, base, x0, domain, shares
