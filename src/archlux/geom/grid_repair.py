"""Repair of a recovered grid: orphan-line consolidation and bounded partition repair.

Split from :mod:`archlux.geom.tiling` (PLAN.md phase 4, block 3). Both passes move
**indices only**, never a coordinate; :func:`archlux.geom.grid.deduce_grid` calls them.
See :mod:`archlux.geom.tiling` for the rationale (support of a line, repair budget).
"""

from __future__ import annotations

import numpy as np

__all__: list[str] = []


def _consolidate(
    lines: list[float],
    borders: list[tuple[int, int]],
    protected: set[int],
    min_support: int,
) -> tuple[list[float], list[tuple[int, int]], set[int]]:
    """Absorb the **orphan** lines into their nearest neighbor.

    In a sound plan, an interior grid line is carried by several
    edges: a wall separates two rooms, so at least one edge on each side.
    Moving a room makes one edge leave its line and creates a new one,
    carried by it alone. The **support** (the number of edges carried) thus
    distinguishes the intended structure from the accident, without any metric
    tolerance having to be guessed.

    Absorption continues while an interior line of support ``< min_support`` remains,
    merging it with the nearest line, unless this **crushes a
    room**, that is, brings both of its edges onto the same line. This refusal is what
    keeps a narrow room from being absorbed by a tolerance that is too wide.

    Parameters
    ----------
    lines : list of float
        Line positions, increasing.
    borders : list of (int, int)
        One ``(low_line, high_line)`` pair per room, on this axis.
    protected : set of int
        Lines that are never absorbed: the outline edges.
    min_support : int
        Below this number of carried edges, an interior line is an orphan.

    Returns
    -------
    tuple
        ``(lines, borders, protected)`` reindexed, with no absorbable orphan line left.
    """
    while True:
        merge = _find_merge(lines, borders, protected, min_support)
        if merge is None:
            return lines, borders, protected
        lines, borders, protected = _absorb(lines, borders, protected, *merge)


def _support(n_lines: int, borders: list[tuple[int, int]]) -> dict[int, int]:
    """Number of room edges carried by each line.

    Parameters
    ----------
    n_lines
        Number of lines.
    borders
        One ``(low_line, high_line)`` pair per room.

    Returns
    -------
    dict of int to int
        Line index -> number of edges it carries.
    """
    support: dict[int, int] = dict.fromkeys(range(n_lines), 0)
    for low_line, high_line in borders:
        support[low_line] += 1
        support[high_line] += 1
    return support


def _collapses(orphan: int, target: int, borders: list[tuple[int, int]]) -> bool:
    """Whether moving ``orphan`` onto ``target`` crushes or reverses a room.

    The nearest neighbor may lie on the other side of the moved edge: testing equality
    is not enough, strict order is needed, otherwise the room comes out with its edges
    reversed.

    Parameters
    ----------
    orphan
        Line to absorb.
    target
        Line it would be merged into.
    borders
        One ``(low_line, high_line)`` pair per room.

    Returns
    -------
    bool
        True if some room would end with ``low >= high``.
    """
    replaced = {orphan: target}
    return any(
        replaced.get(low_line, low_line) >= replaced.get(high_line, high_line)
        for low_line, high_line in borders
    )


def _find_merge(
    lines: list[float],
    borders: list[tuple[int, int]],
    protected: set[int],
    min_support: int,
) -> tuple[int, int] | None:
    """The first absorbable ``(orphan, target)`` pair, weakest orphan first.

    Parameters
    ----------
    lines
        Line positions, increasing.
    borders
        One ``(low_line, high_line)`` pair per room.
    protected
        Lines never absorbed.
    min_support
        Below this number of carried edges, an interior line is an orphan.

    Returns
    -------
    tuple of int or None
        The pair to merge, or ``None`` when no orphan can be absorbed.
    """
    support = _support(len(lines), borders)
    candidates = sorted(
        (k for k, n in support.items() if n < min_support and k not in protected),
        key=lambda k: (support[k], k),
    )
    for orphan in candidates:
        neighbours = sorted(
            (j for j in range(len(lines)) if j != orphan),
            key=lambda j: abs(lines[j] - lines[orphan]),
        )
        for target in neighbours:
            if not _collapses(orphan, target, borders):
                return orphan, target
    return None


def _absorb(
    lines: list[float],
    borders: list[tuple[int, int]],
    protected: set[int],
    orphan: int,
    target: int,
) -> tuple[list[float], list[tuple[int, int]], set[int]]:
    """Merge ``orphan`` into ``target`` and reindex, removing the absorbed line.

    Parameters
    ----------
    lines
        Line positions, increasing.
    borders
        One ``(low_line, high_line)`` pair per room.
    protected
        Lines never absorbed; reindexed too.
    orphan
        Line removed.
    target
        Line that takes its edges.

    Returns
    -------
    tuple
        ``(lines, borders, protected)`` reindexed.
    """
    kept = [k for k in range(len(lines)) if k != orphan]
    new = {old: rank for rank, old in enumerate(kept)}
    new[orphan] = new[target]
    return (
        [lines[k] for k in kept],
        [(new[low_line], new[high_line]) for low_line, high_line in borders],
        {new[k] for k in protected if k != orphan},
    )


def _coverage(
    incidences: list[tuple[str, int, int, int, int]], shape: tuple[int, int]
) -> np.ndarray:
    """Number of rooms covering each cell.

    Parameters
    ----------
    incidences
        Cells covered by each room.
    shape
        Shape of the cell array.

    Returns
    -------
    numpy.ndarray
        Number of rooms covering each cell.
    """
    grid = np.zeros(shape, dtype=int)
    for _, left, right, low, high in incidences:
        grid[left:right, low:high] += 1
    return grid


def _touch_ups(
    incidence: tuple[str, int, int, int, int], shape: tuple[int, int]
) -> list[tuple[tuple[str, int, int, int, int], tuple[slice, slice], bool]]:
    """Growths and shrinks of one step, with the cells concerned.

    The boolean says whether it is an extension (true) or a reduction (false).
    Moving a single index by one step leaves the room rectangular by construction.

    Parameters
    ----------
    incidence
        Cells covered by one room.
    shape
        Shape of the cell array.

    Returns
    -------
    list of tuple
        Each one-step change, the cells it affects, and whether it is a growth.
    """
    name, left, right, low, high = incidence
    width, height = shape
    proposals: list[tuple[tuple[str, int, int, int, int], tuple[slice, slice], bool]] = []
    if left > 0:
        proposals.append(
            (
                (name, left - 1, right, low, high),
                (slice(left - 1, left), slice(low, high)),
                True,
            )
        )
    if right < width:
        proposals.append(
            (
                (name, left, right + 1, low, high),
                (slice(right, right + 1), slice(low, high)),
                True,
            )
        )
    if low > 0:
        proposals.append(
            (
                (name, left, right, low - 1, high),
                (slice(left, right), slice(low - 1, low)),
                True,
            )
        )
    if high < height:
        proposals.append(
            (
                (name, left, right, low, high + 1),
                (slice(left, right), slice(high, high + 1)),
                True,
            )
        )
    if right - left > 1:
        proposals.append(
            (
                (name, left + 1, right, low, high),
                (slice(left, left + 1), slice(low, high)),
                False,
            )
        )
        proposals.append(
            (
                (name, left, right - 1, low, high),
                (slice(right - 1, right), slice(low, high)),
                False,
            )
        )
    if high - low > 1:
        proposals.append(
            (
                (name, left, right, low + 1, high),
                (slice(left, right), slice(low, low + 1)),
                False,
            )
        )
        proposals.append(
            (
                (name, left, right, low, high - 1),
                (slice(left, right), slice(high - 1, high)),
                False,
            )
        )
    return proposals


def _repair_partition(
    incidences: list[tuple[str, int, int, int, int]],
    inside: np.ndarray,
    budget: int,
) -> list[tuple[str, int, int, int, int]] | None:
    """Fix a partition that is off by a few cells, in indices only.

    After consolidation, **local** defects remain: a cell that is not
    covered, or covered twice. Measured on MSD, this is the dominant case:
    127 gaps and 115 overlaps of exactly one cell out of 1,200 corruptions.

    They are absorbed by growing or shrinking a room **by one step**, which
    leaves it rectangular by construction: only the indices move, never
    a coordinate. An extension is kept only if **all** the cells
    it gains are missing; a reduction, only if all those it
    frees are in excess. No structure is thus invented: a room gets back
    what a fault had taken from it, or loses what it had taken.

    Parameters
    ----------
    incidences : list of (str, int, int, int, int)
        Current incidences, possibly faulty.
    inside : numpy.ndarray of bool
        Mask of the cells inside the outline.
    budget : int
        Maximum number of adjustments. Bounding it distinguishes a **repair** from a
        reconstruction: beyond it, the fault is no longer a wrong dimension but an
        order inconsistency, and one must refuse rather than guess.

    Returns
    -------
    list or None
        Repaired incidences, or ``None`` if the budget is exhausted before a partition.
    """
    shape = (int(inside.shape[0]), int(inside.shape[1]))
    incidences = list(incidences)
    for _ in range(budget):
        grid = _coverage(incidences, shape)
        missing = inside & (grid < 1)
        surplus = (inside & (grid > 1)) | (~inside & (grid > 0))
        if not missing.any() and not surplus.any():
            return incidences
        best = _best_touch_up(incidences, shape, missing, surplus)
        if best is None:
            return None
        rank, propose = best
        incidences[rank] = propose
    grid = _coverage(incidences, shape)
    rest = bool((inside & (grid != 1)).any() or (~inside & (grid > 0)).any())
    return None if rest else incidences


def _best_touch_up(
    incidences: list[tuple[str, int, int, int, int]],
    shape: tuple[int, int],
    missing: np.ndarray,
    surplus: np.ndarray,
) -> tuple[int, tuple[str, int, int, int, int]] | None:
    """The one-step change that fixes the most cells, first one on ties.

    Parameters
    ----------
    incidences
        Current incidences.
    shape
        Shape of the cell array.
    missing
        Inside cells covered by no room.
    surplus
        Cells covered twice, or covered outside the outline.

    Returns
    -------
    tuple or None
        ``(rank, new_incidence)``, or ``None`` when no change fixes only faulty cells.
    """
    best: tuple[int, tuple[str, int, int, int, int], int] | None = None
    for rank, incidence in enumerate(incidences):
        for propose, cells, extension in _touch_ups(incidence, shape):
            zone = (missing if extension else surplus)[cells]
            if zone.size and bool(zone.all()):
                gain = int(zone.size)
                if best is None or gain > best[2]:
                    best = (rank, propose, gain)
    return None if best is None else (best[0], best[1])


def _merge_thin_strips(
    lines: list[float],
    borders: list[tuple[int, int]],
    protected: set[int],
    max_width: float,
) -> tuple[list[float], list[tuple[int, int]], set[int]]:
    """Merge the two lines of every strip thinner than ``max_width`` that no room owns.

    Support consolidation (:func:`_consolidate`) leaves two well-supported lines a few
    centimetres apart: a generator, or a person, drew the bottom of one room at 4.30 m
    and the top of its neighbour at 4.35 m. Each line carries two edges, neither is an
    orphan, and the 5 cm strip between them stays an uncovered row of cells that no
    one-step repair can fill.

    A strip thinner than the regulatory minimum width cannot be a room of its own. If
    no room spans exactly that strip, it is a drawing defect, and its two lines are one
    wall. The weaker line (fewer edges) is absorbed into the other; an outline line is
    never absorbed, and a merge that would crush a room is refused, as in
    :func:`_consolidate`.

    Parameters
    ----------
    lines : list of float
        Line positions, increasing.
    borders : list of (int, int)
        One ``(low_line, high_line)`` pair per room, on this axis.
    protected : set of int
        Lines never absorbed: the outline edges.
    max_width : float
        Strips strictly thinner than this, in metres, are merged. ``0`` merges nothing.

    Returns
    -------
    tuple
        ``(lines, borders, protected)`` reindexed.
    """
    while True:
        pair = _thin_pair(lines, borders, protected, max_width)
        if pair is None:
            return lines, borders, protected
        lines, borders, protected = _absorb(lines, borders, protected, *pair)


def _thin_pair(
    lines: list[float],
    borders: list[tuple[int, int]],
    protected: set[int],
    max_width: float,
) -> tuple[int, int] | None:
    """The thinnest mergeable strip, as ``(absorbed line, kept line)``.

    Parameters
    ----------
    lines, borders, protected, max_width
        As in :func:`_merge_thin_strips`.

    Returns
    -------
    tuple of int or None
        The merge to apply, or ``None`` when no strip qualifies.
    """
    support = _support(len(lines), borders)
    strips = sorted(
        (lines[k + 1] - lines[k], k)
        for k in range(len(lines) - 1)
        if lines[k + 1] - lines[k] < max_width
    )
    for _, k in strips:
        if (k, k + 1) in borders:
            continue  # a room lives in this strip: it is a narrow room, not a defect
        pair = sorted(
            ((k, k + 1), (k + 1, k)), key=lambda p: (p[0] in protected, support.get(p[0], 0))
        )[0]
        if pair[0] not in protected and not _collapses(pair[0], pair[1], borders):
            return pair
    return None
