"""How much a repaired plan still resembles the plan it was asked to repair (PLAN.md 6.5).

Validity alone rewards any repair that throws the input away: a blank tiling of the
outline is valid. These metrics measure what the repair kept, room by room, against the
**proposed** plan (the only plan a repair method sees):

- **IoU per room**: area of the intersection over area of the union of a room before
  and after, matched by identifier; a room the repair dropped scores 0;
- **adjacency preservation**: Jaccard index of the two adjacency graphs (an edge when
  two rooms share a wall stretch of at least ``min_contact``, or overlap);
- **program preservation**: every room kept, with its type, and no side below
  :data:`INTACT_SIDE_M` (a residue the drawing would not even show);
- **displacement**: per room, the largest change of ``x``, ``y``, ``w`` or ``h`` (the
  L-infinity of :func:`archlux.certify.proof.max_displacement`), averaged and maximized
  over the rooms; and the L1 sum over every coordinate, the objective archlux and the
  MILP baseline both minimize.

Formulas: ``docs/formulas/repair-baselines.md``.
"""

from __future__ import annotations

from dataclasses import dataclass

from archlux.types import Plan, Room

__all__ = ["INTACT_SIDE_M", "Resemblance", "adjacency", "resemblance"]

INTACT_SIDE_M = 0.50
"""Below this side a room is a residue, not a room (same threshold as milestone 8,
:data:`archlux.bench.generation.INTACT_SIDE_M`)."""

CONTACT_GAP_M = 0.05
"""Two walls closer than this are one shared wall: a generated plan draws a partition
as two nearby edges."""

MIN_CONTACT_M = 0.30
"""Shortest shared wall stretch that makes two rooms neighbours (a corner is not one)."""


@dataclass(frozen=True, slots=True)
class Resemblance:
    """What a repair kept of the proposed plan.

    Attributes
    ----------
    mean_iou, min_iou : float
        Mean and smallest IoU over the rooms of the proposed plan (0 for a dropped room).
    adjacency_jaccard : float
        Jaccard index of the adjacency edge sets (1 when both are empty).
    program_kept : bool
        Every room kept, same type, both sides at least :data:`INTACT_SIDE_M`.
    rooms_kept : int
        Rooms that satisfy that condition.
    mean_displacement_m, max_displacement_m : float
        Mean and largest per-room L-infinity displacement of ``(x, y, w, h)``.
    l1_displacement_m : float
        Sum of ``|dx| + |dy| + |dw| + |dh|`` over the rooms kept by identifier.
    """

    mean_iou: float
    min_iou: float
    adjacency_jaccard: float
    program_kept: bool
    rooms_kept: int
    mean_displacement_m: float
    max_displacement_m: float
    l1_displacement_m: float


def _gap(a0: float, a1: float, b0: float, b1: float) -> float:
    """Signed gap between two intervals: positive apart, minus the overlap otherwise.

    Parameters
    ----------
    a0, a1, b0, b1 : float
        Ends of the intervals ``[a0, a1]`` and ``[b0, b1]``.

    Returns
    -------
    float
        ``max(b0 - a1, a0 - b1)``: the distance between them, or minus their overlap.
    """
    return max(b0 - a1, a0 - b1)


def _neighbours(a: Room, b: Room, min_contact: float) -> bool:
    """Whether ``a`` and ``b`` share a wall stretch of ``min_contact`` or overlap.

    Parameters
    ----------
    a, b : Room
        The two rooms.
    min_contact : float
        Shortest shared stretch, in metres.

    Returns
    -------
    bool
        True when one axis gap is at most :data:`CONTACT_GAP_M` and the other axis
        overlaps by at least ``min_contact``.
    """
    gap_x = _gap(a.x, a.x + a.w, b.x, b.x + b.w)
    gap_y = _gap(a.y, a.y + a.h, b.y, b.y + b.h)
    return (gap_x <= CONTACT_GAP_M and -gap_y >= min_contact) or (
        gap_y <= CONTACT_GAP_M and -gap_x >= min_contact
    )


def adjacency(plan: Plan, *, min_contact: float = MIN_CONTACT_M) -> frozenset[tuple[str, str]]:
    """Adjacency graph of a plan, as sorted identifier pairs.

    Parameters
    ----------
    plan : Plan
        Any plan, valid or not: overlapping rooms count as neighbours.
    min_contact : float, optional
        Shortest shared wall stretch, in metres (default :data:`MIN_CONTACT_M`).

    Returns
    -------
    frozenset of (str, str)
        One ``(a, b)`` pair per adjacent pair, ``a < b``.

    Examples
    --------
    >>> from archlux.types import Room
    >>> a = Room(id="a", type="t", x=0.0, y=0.0, w=2.0, h=2.0)
    >>> b = Room(id="b", type="t", x=2.0, y=0.0, w=2.0, h=2.0)
    >>> sorted(adjacency(Plan(rooms=(a, b))))
    [('a', 'b')]
    """
    rooms = sorted(plan.rooms, key=lambda r: r.id)
    return frozenset(
        (a.id, b.id)
        for i, a in enumerate(rooms)
        for b in rooms[i + 1 :]
        if _neighbours(a, b, min_contact)
    )


def _iou(a: Room, b: Room) -> float:
    """Intersection over union of two rectangles.

    Parameters
    ----------
    a, b : Room
        The two rectangles.

    Returns
    -------
    float
        IoU in ``[0, 1]``; 0 when both are degenerate.
    """
    inter_w = max(0.0, -_gap(a.x, a.x + a.w, b.x, b.x + b.w))
    inter_h = max(0.0, -_gap(a.y, a.y + a.h, b.y, b.y + b.h))
    inter = inter_w * inter_h
    union = a.w * a.h + b.w * b.h - inter
    return inter / union if union > 0.0 else 0.0


def _displacement(a: Room, b: Room) -> tuple[float, float]:
    """L-infinity and L1 change of ``(x, y, w, h)`` between two versions of a room.

    Parameters
    ----------
    a, b : Room
        The room after and before.

    Returns
    -------
    tuple of float
        ``(max, sum)`` of the four absolute differences.
    """
    deltas = (abs(a.x - b.x), abs(a.y - b.y), abs(a.w - b.w), abs(a.h - b.h))
    return max(deltas), sum(deltas)


def _jaccard(a: frozenset[tuple[str, str]], b: frozenset[tuple[str, str]]) -> float:
    """Jaccard index of two edge sets, 1 when both are empty.

    Parameters
    ----------
    a, b : frozenset
        Edge sets.

    Returns
    -------
    float
        ``|a & b| / |a | b|``.
    """
    union = a | b
    return len(a & b) / len(union) if union else 1.0


def _intact(after: Room | None, before: Room) -> bool:
    """Whether a room survived the repair as a room of the same type.

    Parameters
    ----------
    after : Room or None
        The repaired room, ``None`` when dropped.
    before : Room
        The proposed room.

    Returns
    -------
    bool
        Same type and both sides at least :data:`INTACT_SIDE_M`.
    """
    return (
        after is not None and after.type == before.type and min(after.w, after.h) >= INTACT_SIDE_M
    )


def resemblance(after: Plan, before: Plan) -> Resemblance:
    """Resemblance of a repaired plan to the proposed one, matched by room identifier.

    Parameters
    ----------
    after : Plan
        The repaired plan.
    before : Plan
        The proposed plan the repair started from.

    Returns
    -------
    Resemblance
        The metrics of the module docstring.
    """
    by_id = {room.id: room for room in after.rooms}
    ious = [_iou(by_id[r.id], r) if r.id in by_id else 0.0 for r in before.rooms]
    moves = [_displacement(by_id[r.id], r) for r in before.rooms if r.id in by_id]
    worst = [m for m, _ in moves]
    kept = sum(_intact(by_id.get(r.id), r) for r in before.rooms)
    return Resemblance(
        mean_iou=_average(ious, empty=1.0),
        min_iou=min(ious, default=1.0),
        adjacency_jaccard=_jaccard(adjacency(after), adjacency(before)),
        program_kept=kept == len(before.rooms) == len(after.rooms),
        rooms_kept=kept,
        mean_displacement_m=_average(worst, empty=0.0),
        max_displacement_m=max(worst, default=0.0),
        l1_displacement_m=sum(s for _, s in moves),
    )


def _average(values: list[float], *, empty: float) -> float:
    """Arithmetic mean, ``empty`` for an empty list.

    Parameters
    ----------
    values : list of float
        The values.
    empty : float
        Value of the mean of nothing.

    Returns
    -------
    float
        The mean.
    """
    return sum(values) / len(values) if values else empty
