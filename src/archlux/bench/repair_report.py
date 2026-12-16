"""Tables of the repair baselines and ablations (PLAN.md 6.5), from the raw rows.

Every proportion carries its Wilson 95 % interval, every mean a bootstrap 95 % interval
(:func:`archlux.bench.stats.paired_bootstrap`, against zero for a single sample). The
statistical unit is the case: one source plan, one proposed plan, so the rows of one
configuration and method are independent.

Resemblance means are over the **valid** repairs of each method (a refused or invalid
output has no resemblance worth averaging), so the denominators differ between methods
and are printed. The fixed-order cost is **paired**: archlux and the MILP on the same
cases, both valid.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from archlux.bench.stats import paired_bootstrap
from archlux.export.wilson import wilson_interval

__all__ = ["ORDER_TOLERANCE_M", "summarize_repair"]

ORDER_TOLERANCE_M = 1e-3
"""archlux is "at the global optimum" when its L1 is within 1 mm of the MILP's."""

Row = dict[str, object]
_METHODS = ("archlux", "grid_snap", "milp", "milp_order")
_ABLATIONS = (
    "main", "no_tiling", "budget_0", "budget_4", "budget_8", "budget_16",
    "min_width_0", "min_width_2", "min_width_3", "no_walls",
)  # fmt: skip


def _pick(rows: Sequence[Row], **where: object) -> list[Row]:
    """Rows whose fields equal ``where``.

    Parameters
    ----------
    rows : Sequence of dict
        Raw rows.
    **where : object
        Field values to match.

    Returns
    -------
    list of dict
        The matching rows, in order.
    """
    return [r for r in rows if all(r.get(k) == v for k, v in where.items())]


def _share(k: int, n: int) -> str:
    """``k/n`` with its Wilson 95 % interval, in percent.

    Parameters
    ----------
    k, n : int
        Successes and trials.

    Returns
    -------
    str
        Two table cells: ``k/n`` and ``[lo ; hi]``.
    """
    if n == 0:
        return "0/0 | -"
    lo, hi = wilson_interval(k, n)
    return f"{k}/{n} | [{100 * lo:.1f} ; {100 * hi:.1f}]"


def _mean(values: Sequence[float], seed: int, digits: int = 3) -> str:
    """Mean and bootstrap 95 % interval of a sample.

    Parameters
    ----------
    values : Sequence of float
        The sample (may be empty).
    seed : int
        Bootstrap seed.
    digits : int, optional
        Decimals.

    Returns
    -------
    str
        ``mean [lo ; hi]``, or ``-`` for an empty sample.
    """
    if not values:
        return "-"
    ci = paired_bootstrap(list(values), [0.0] * len(values), seed=seed)
    return f"{ci.value:.{digits}f} [{ci.low:.{digits}f} ; {ci.high:.{digits}f}]"


def _floats(rows: Sequence[Row], field: str) -> list[float]:
    """One float column.

    Parameters
    ----------
    rows : Sequence of dict
        Rows.
    field : str
        Column.

    Returns
    -------
    list of float
        The values, in order.
    """
    return [float(str(r[field])) for r in rows]


def _quality_line(label: str, rows: Sequence[Row], seed: int) -> str:
    """One line of a validity-and-resemblance table.

    Parameters
    ----------
    label : str
        First cells (set, method or configuration).
    rows : Sequence of dict
        Rows of one set, configuration and method.
    seed : int
        Bootstrap seed.

    Returns
    -------
    str
        The markdown line.
    """
    valid = [r for r in rows if r.get("valid") is True]
    kept = sum(r.get("program_kept") is True for r in valid)
    cells = [label, _share(len(valid), len(rows)), _share(kept, len(rows))]
    for field in _QUALITY_FIELDS:
        cells.append(_mean(_floats(valid, field), seed))
    return "| " + " | ".join(cells) + " |"


_QUALITY_FIELDS = (
    "mean_iou",
    "adjacency_jaccard",
    "source_iou",
    "source_adjacency_jaccard",
    "mean_displacement_m",
    "max_displacement_m",
    "l1_m",
)
_QUALITY_HEAD = (
    "| {first} | valid | Wilson 95 % | valid, program kept | Wilson 95 % | IoU to input | "
    "adjacency Jaccard to input | IoU to source | adjacency Jaccard to source | "
    "mean displ. (m) | max displ. (m) | L1 displ. (m) |\n"
    "|---|---|--:|:--:|--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|"
)


def _main_table(rows: Sequence[Row], sets: list[str], seed: int) -> str:
    """Validity and resemblance of every method in the main configuration.

    Parameters
    ----------
    rows : Sequence of dict
        Raw rows.
    sets : list of str
        Input sets, in order.
    seed : int
        Bootstrap seed.

    Returns
    -------
    str
        A markdown table.
    """
    lines = [_QUALITY_HEAD.format(first="set | method")]
    for name in sets:
        for method in _METHODS:
            chosen = _pick(rows, set=name, config="main", method=method)
            lines.append(_quality_line(f"{name} | {method}", chosen, seed))
    return "\n".join(lines)


def _pairs(rows: Sequence[Row], name: str, config: str, other: str) -> list[tuple[Row, Row]]:
    """The archlux row and the ``other`` row of every case that has both.

    Parameters
    ----------
    rows : Sequence of dict
        Raw rows.
    name, config : str
        Set and configuration.
    other : str
        Method paired with archlux.

    Returns
    -------
    list of (dict, dict)
        ``(archlux row, other row)`` per case.
    """
    mine = {r["case"]: r for r in _pick(rows, set=name, config=config, method="archlux")}
    return [
        (mine[r["case"]], r)
        for r in _pick(rows, set=name, config=config, method=other)
        if r["case"] in mine
    ]


def _both_valid(pairs: Sequence[tuple[Row, Row]]) -> list[tuple[Row, Row]]:
    """The pairs whose two outputs passed the exact proof.

    Parameters
    ----------
    pairs : Sequence of (dict, dict)
        Paired rows.

    Returns
    -------
    list of (dict, dict)
        The pairs where both rows are valid.
    """
    return [(a, m) for a, m in pairs if a.get("valid") is True and m.get("valid") is True]


def _cost_line(rows: Sequence[Row], name: str, config: str, seed: int) -> str:
    """One line of the fixed-order cost table.

    Parameters
    ----------
    rows : Sequence of dict
        Raw rows.
    name, config : str
        Set and configuration.
    seed : int
        Bootstrap seed.

    Returns
    -------
    str
        The markdown line.
    """
    pairs = _pairs(rows, name, config, "milp")
    both = _both_valid(pairs)
    ours, best = _floats([a for a, _ in both], "l1_m"), _floats([m for _, m in both], "l1_m")
    cost = [a - m for a, m in zip(ours, best, strict=True)]
    at_optimum = sum(c <= ORDER_TOLERANCE_M for c in cost)
    rescued = len([m for a, m in pairs if m.get("valid") is True]) - len(both)
    relative = 100 * sum(cost) / sum(best) if sum(best) > 0 else math.nan
    cells = [name, config, str(len(pairs)), f"{len(both)}/{len(pairs)}"]
    cells += [_mean(ours, seed), _mean(best, seed), _mean(cost, seed), f"{relative:+.1f} %"]
    cells += [_share(at_optimum, len(both)), f"{rescued}", *_milp_cells([m for _, m in pairs])]
    return "| " + " | ".join(cells) + " |"


def _milp_cells(rows: Sequence[Row]) -> list[str]:
    """Status counts and median optimality gap of the MILP runs.

    Parameters
    ----------
    rows : Sequence of dict
        ``milp`` rows.

    Returns
    -------
    list of str
        ``optimal / feasible / infeasible / no plan`` counts, and the median gap.
    """
    status = [str(m.get("milp_status", "unknown")) for m in rows]
    counts = " / ".join(
        str(status.count(s)) for s in ("optimal", "feasible", "infeasible", "unknown")
    )
    gaps = sorted(
        float(str(m["milp_gap"])) for m in rows if m.get("milp_status") in ("optimal", "feasible")
    )
    return [counts, f"{gaps[len(gaps) // 2]:.3f}" if gaps else "-"]


def _order_line(rows: Sequence[Row], name: str, seed: int) -> str:
    """Heuristic order (archlux) against MILP order (same LP), paired, main configuration.

    Parameters
    ----------
    rows : Sequence of dict
        Raw rows.
    name : str
        Set.
    seed : int
        Bootstrap seed.

    Returns
    -------
    str
        The markdown line.
    """
    both = _both_valid(_pairs(rows, name, "main", "milp_order"))
    cells = [name, str(len(both))]
    for field in ("l1_m", "mean_iou", "adjacency_jaccard", "max_displacement_m"):
        diff = [float(str(a[field])) - float(str(m[field])) for a, m in both]
        cells.append(_mean(diff, seed))
    return "| " + " | ".join(cells) + " |"


def _ablation_table(rows: Sequence[Row], sets: list[str], method: str, seed: int) -> str:
    """Validity and resemblance of one method across the ablation configurations.

    Parameters
    ----------
    rows : Sequence of dict
        Raw rows.
    sets : list of str
        Input sets.
    method : str
        ``archlux`` or ``grid_snap``.
    seed : int
        Bootstrap seed.

    Returns
    -------
    str
        A markdown table.
    """
    lines = [_QUALITY_HEAD.format(first="set | configuration")]
    for name in sets:
        for config in _ABLATIONS:
            chosen = _pick(rows, set=name, config=config, method=method)
            if chosen:
                lines.append(_quality_line(f"{name} | {config}", chosen, seed))
    return "\n".join(lines)


def summarize_repair(rows: Sequence[Row], *, seed: int) -> str:
    """The four tables of ``results/p65_repair_baselines.md``.

    Parameters
    ----------
    rows : Sequence of dict
        Output of :func:`archlux.bench.repair_study.run_case`, concatenated.
    seed : int
        Bootstrap seed.

    Returns
    -------
    str
        Markdown: main comparison, fixed-order cost, heuristic vs MILP order, ablations.
    """
    sets = list(dict.fromkeys(str(r["set"]) for r in rows))
    cost_head = (
        "| set | configuration | cases | both valid | archlux L1 (m) | MILP L1 (m) | "
        "cost of the fixed order (m) | relative | archlux within 1 mm of the MILP | Wilson 95 % "
        "| MILP valid where archlux is not | MILP optimal / feasible / infeasible / no plan "
        "| median MILP gap |\n|---|---|--:|--:|:--:|:--:|:--:|--:|--:|:--:|--:|:--:|--:|"
    )
    cost = [_cost_line(rows, s, c, seed) for s in sets for c in ("main", "no_walls")]
    order_head = (
        "| set | both valid | L1 archlux - MILP order (m) | mean IoU difference | "
        "adjacency Jaccard difference | max displ. difference (m) |\n|---|--:|:--:|:--:|:--:|:--:|"
    )
    parts = [
        "## Main configuration\n\n" + _main_table(rows, sets, seed),
        "## Cost of the fixed relative order\n\n" + "\n".join([cost_head, *cost]),
        "## Heuristic order against MILP order (same LP, paired)\n\n"
        + "\n".join([order_head, *(_order_line(rows, s, seed) for s in sets)]),
        "## Ablations of archlux\n\n" + _ablation_table(rows, sets, "archlux", seed),
        "## The grid baseline under the same knobs\n\n"
        + _ablation_table(rows, sets, "grid_snap", seed),
    ]
    return "\n\n".join(parts) + "\n"
