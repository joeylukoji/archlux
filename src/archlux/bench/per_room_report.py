"""PLAN.md 6.1: statistics and page of the per-room study (``experiments/p61_per_room.py``).

Applies the frozen test of ``docs/preregistration/6.1-per-room-surrogate.md``: exact
McNemar on the paired binary outcome (saturated variant or not), per-room arm against the
plan-level arm, same plans and azimuths, two-sided, Holm across the three scalarisations
at ``alpha = 0.05`` (:func:`archlux.bench.stats.holm`). Intervals resample whole plans
(the eight azimuths of one plan are not independent).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from archlux.bench import per_room_study as study, repro
from archlux.bench.stats import (
    Interval,
    cluster_bootstrap_proportion,
    holm,
    holm_adjusted,
    mcnemar_exact,
)
from archlux.seeds import derive
from archlux.types import SCALARISATIONS

__all__ = ["ArmResult", "compare_arms", "run_per_room_study", "write_page"]

ALPHA = 0.05
N_BOOT = 2000
_Pairs = list[tuple[str, bool, bool]]

_PAGE = """# 6.1: per-room surrogate against plan-level surrogate

Preregistration (frozen):
[`docs/preregistration/6.1-per-room-surrogate.md`](../docs/preregistration/6.1-per-room-surrogate.md).
Scripts: `experiments/p61_inputs.py` (inputs), `experiments/p61_per_room.py` (logic in
`archlux.bench.per_room_study` and `archlux.bench.per_room_report`). Raw rows:
`p61_per_room_raw.csv`, one row per plan, azimuth and arm. Manifest:
`p61_per_room_manifest.json`.

## What is measured

{n_plans} HouseDiffusion plans (J8 sheets, B9 plans excluded, permutation
`derive(17, "6.1/plans")`) x 8 azimuths. Each plan is legalized once (tiling, repair
budget 16, regulatory `min_width` = {min_width:.2f} m), then Frank-Wolfe runs from it within
a {budget:g} m budget:

- `plan` arm: the plan-level `AnalyticSurrogate("sDA")`, the B9 objective;
- per-room arms: a per-room surrogate (analytic room values rescaled per room, fitted on
  {n_train} rooms of synthetic four-room plans labelled per room by the frozen
  `SplitFluxOracle`, seed `derive(17, "6.1/train")`), optimised through
  `area_mean` (area-weighted mean of room intensities), `soft_min` (smooth minimum over
  rooms, log-sum-exp, temperature 0.05) and `share_above` (smoothed share of rooms whose
  intensity exceeds {threshold:.4g}, the median per-room intensity of the training labels).

Formulas: `docs/formulas/scalarisation.md`. A variant is **saturated** when a room has its
smaller side `<= min_width + 0.001 m`. This measures where the optimiser pushes the rooms,
**not daylight**: both surrogates are closed forms, neither a simulation nor an sDA.

## Primary result

Exact two-sided McNemar per scalarisation against `plan` on the same (plan, azimuth)
pairs, Holm across the three scalarisations, alpha = 0.05. `b`: pairs saturated under
`plan` only; `c`: under the per-room arm only. Shares and difference with 95 % intervals
that resample whole plans (2,000 replicates).

{table}

Before any Frank-Wolfe step, {at_start} of the {n_pairs} starting variants already have a
room on `min_width`: the legalization widens a narrow generated room just to the minimum.
Such a variant counts as saturated in an arm when Frank-Wolfe leaves that room there.

**Success criterion (fewer saturated variants than `plan` at Holm p < 0.05, and no
saturated variant): {verdict}.** As preregistered, a failure means J9 stays suspended, the
paper keeps the plan-level surrogate and states the saturation as a limitation.

## Secondary: predicted gain of each objective

Mean of `objective_after - objective_before` over the variants of each arm, in the unit of
that arm's objective (not comparable across arms), 95 % plan-bootstrap interval.

{gains}

## By HouseDiffusion conditioning

Saturated variants / variants, per arm (descriptive, no test).

{strata}

## Plans skipped by the legalization

In permutation order, before the last kept plan: {skipped}.

## Deviations from the preregistration

1. **Plan source.** The preregistration draws from the generated corpus of J8/J9
   (`scripts/results.py --hd`). Its files (`j8_plans_*.jsonl`) are not in the repository;
   the plans are rebuilt to about 1 mm from the published J8 sheets of the three
   conditionings (`results/visuals/`, all outcomes, 148 plans), by
   `experiments/p61_inputs.py`, as `j9_inputs.py` did for B9. The frame is therefore the
   published sheets, not the whole corpus.
2. **Plans the legalization refuses.** The preregistration takes the first 40 of the
   permutation. A plan the legalization refuses at `min_width` 0.90 m has no starting
   point for either arm; it is skipped and the next one in the permutation taken, so that
   40 plans x 8 azimuths = 320 variants are run. The skipped plans are listed above.
3. **Minimum over rooms.** Implemented as the smooth minimum (log-sum-exp, temperature
   0.05), a lower bound within 0.05 log n of the exact minimum: the exact minimum has no
   gradient where two rooms tie (`docs/formulas/scalarisation.md`).
4. **Criterion (b)** asks for `results/orientation/` regenerated with the regulatory
   `min_width`. That figure is not regenerated here; (b) is read on the variants of this
   run (share of saturated variants equal to zero).
5. **Independence.** McNemar treats the 8 azimuths of a plan as independent pairs; they
   are not (the preregistered design effect is 2.84). The plan-bootstrap interval on the
   difference, preregistered as the interval, is the inference that accounts for it.

## History

A first run of this script (commit `3a7d28b`), written before it was aligned with the
frozen preregistration, optimised the per-room values of the untrained
`AnalyticSurrogate` on the 23 divers repaired plans, with the threshold taken from each
starting plan. It found no difference for any scalarisation (`soft_min` 48.4 % against
54.9 %, Holm p = 0.44). It is superseded by the run above; its files are in the git
history.
"""


@dataclass(frozen=True, slots=True)
class ArmResult:
    """One scalarisation against the plan-level surrogate, on their common pairs.

    Attributes
    ----------
    arm : str
        Scalarisation.
    pairs : int
        (plan, azimuth) pairs where both runs succeeded.
    plan_share, arm_share : Interval
        Share of saturated variants, with a 95 % plan-bootstrap interval.
    difference : Interval
        ``arm_share - plan_share``, with a 95 % paired plan-bootstrap interval.
    only_plan, only_arm : int
        Discordant pairs: saturated under the plan-level surrogate only (``b``), or under
        the per-room arm only (``c``).
    p_value, p_holm : float
        Exact two-sided McNemar p-value, and its Holm adjustment over the three arms.
    rejected : bool
        Holm decision at ``alpha = 0.05`` (:func:`archlux.bench.stats.holm`).
    """

    arm: str
    pairs: int
    plan_share: Interval
    arm_share: Interval
    difference: Interval
    only_plan: int
    only_arm: int
    p_value: float
    p_holm: float
    rejected: bool

    @property
    def success(self) -> bool:
        """Preregistered criterion: fewer (Holm), and no saturated variant.

        Returns
        -------
        bool
            Whether this scalarisation meets the success criterion.
        """
        return self.rejected and self.only_arm < self.only_plan and self.arm_share.value == 0.0


def _paired(rows: list[study.Row], arm: str) -> _Pairs:
    ok = {(r["plan"], r["azimuth"], r["arm"]): r for r in rows if r["status"] == "ok"}
    return [
        (plan, bool(ok[(plan, az, "plan")]["saturated"]), bool(r["saturated"]))
        for (plan, az, name), r in sorted(ok.items())
        if name == arm and (plan, az, "plan") in ok
    ]


def _cluster_mean(values: Sequence[float], clusters: Sequence[str], seed: int) -> Interval:
    """Mean of ``values`` and its percentile interval, resampling whole clusters.

    Parameters
    ----------
    values : sequence of float
        One value per row.
    clusters : sequence of str
        Cluster (plan) of each row.
    seed : int
        Bootstrap seed.

    Returns
    -------
    Interval
        Row mean and its 95 % cluster-bootstrap interval.
    """
    names = sorted(set(clusters))
    index = {n: i for i, n in enumerate(names)}
    total, size = np.zeros(len(names)), np.zeros(len(names))
    for value, cluster in zip(values, clusters, strict=True):
        total[index[cluster]] += value
        size[index[cluster]] += 1
    draws = np.random.default_rng(seed).integers(0, len(names), size=(N_BOOT, len(names)))
    means = total[draws].sum(axis=1) / size[draws].sum(axis=1)
    low, high = np.quantile(means, [ALPHA / 2, 1 - ALPHA / 2])
    return Interval(float(total.sum() / size.sum()), float(low), float(high))


def _unadjusted(
    rows: list[study.Row], arm: str
) -> tuple[str, int, Interval, Interval, Interval, int, int, float]:
    pairs = _paired(rows, arm)
    plans = [p for p, _, _ in pairs]
    seed = derive(study.SEED, f"6.1/bootstrap/{arm}")
    b = sum(base and not other for _, base, other in pairs)
    c = sum(other and not base for _, base, other in pairs)
    delta = [float(other) - float(base) for _, base, other in pairs]
    return (
        arm,
        len(pairs),
        cluster_bootstrap_proportion([x for _, x, _ in pairs], plans, seed=seed),
        cluster_bootstrap_proportion([y for _, _, y in pairs], plans, seed=seed),
        _cluster_mean(delta, plans, seed),
        b,
        c,
        mcnemar_exact(b, c),
    )


def compare_arms(rows: list[study.Row]) -> list[ArmResult]:
    """Apply the preregistered test to each scalarisation.

    Parameters
    ----------
    rows : list of dict
        Raw rows of :func:`archlux.bench.per_room_study.plan_rows`.

    Returns
    -------
    list of ArmResult
        One per scalarisation, in :data:`archlux.types.SCALARISATIONS` order.
    """
    found = [_unadjusted(rows, arm) for arm in SCALARISATIONS]
    p_values = [f[-1] for f in found]
    decisions = holm(p_values, alpha=ALPHA)
    adjusted = holm_adjusted(p_values)
    return [
        ArmResult(*f, p_holm=p, rejected=d)
        for f, p, d in zip(found, adjusted, decisions, strict=True)
    ]


def _pct(interval: Interval) -> str:
    return f"{100 * interval.value:.1f} % [{100 * interval.low:.1f}, {100 * interval.high:.1f}]"


def _table(results: list[ArmResult]) -> str:
    lines = [
        "| scalarisation | pairs | plan-level saturated | per-room saturated "
        "| difference | b | c | p (exact McNemar) | p (Holm) | Holm rejects | criterion met |",
        "|---|--:|--:|--:|--:|--:|--:|--:|--:|---|---|",
    ]
    for r in results:
        lines.append(
            f"| `{r.arm}` | {r.pairs} | {_pct(r.plan_share)} | {_pct(r.arm_share)} "
            f"| {_pct(r.difference)} | {r.only_plan} | {r.only_arm} | {r.p_value:.3g} "
            f"| {r.p_holm:.3g} | {'yes' if r.rejected else 'no'} "
            f"| {'yes' if r.success else 'no'} |"
        )
    return "\n".join(lines)


def _gains(rows: list[study.Row]) -> str:
    lines = ["| arm | variants | mean predicted gain [95 %] |", "|---|--:|--:|"]
    for arm in study.ARMS:
        ok = [r for r in rows if r["arm"] == arm and r["status"] == "ok"]
        gain = [float(r["objective_after"]) - float(r["objective_before"]) for r in ok]
        seed = derive(study.SEED, f"6.1/gain/{arm}")
        interval = _cluster_mean(gain, [r["plan"] for r in ok], seed)
        lines.append(
            f"| `{arm}` | {len(ok)} "
            f"| {interval.value:.4g} [{interval.low:.4g}, {interval.high:.4g}] |"
        )
    return "\n".join(lines)


def _strata(rows: list[study.Row]) -> str:
    groups = sorted({r["conditioning"] for r in rows})
    lines = ["| arm | " + " | ".join(groups) + " |", "|---|" + "--:|" * len(groups)]
    for arm in study.ARMS:
        cells = []
        for group in groups:
            ok = [
                r for r in rows if (r["arm"], r["conditioning"], r["status"]) == (arm, group, "ok")
            ]
            cells.append(f"{sum(bool(r['saturated']) for r in ok)} / {len(ok)}")
        lines.append(f"| `{arm}` | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _at_start(rows: list[study.Row]) -> tuple[int, int]:
    starts = [r for r in rows if r["arm"] == "plan"]
    limit = study.MIN_WIDTH_M + study.SATURATION_TOL_M
    return sum(float(r["smallest_side_start_m"]) <= limit for r in starts), len(starts)


def write_page(
    path: Path,
    rows: list[study.Row],
    results: list[ArmResult],
    *,
    model: study.PerRoomModel,
    n_plans: int,
    skipped: list[tuple[str, str]],
) -> None:
    """Write ``p61_per_room.md``: protocol, result tables, verdict and deviations.

    Parameters
    ----------
    path : pathlib.Path
        Output page.
    rows : list of dict
        Raw rows.
    results : list of ArmResult
        Output of :func:`compare_arms`.
    model : PerRoomModel
        The trained per-room surrogate and threshold.
    n_plans : int
        Plans run.
    skipped : list of tuple
        ``(name, error)`` of the plans the legalization refused.
    """
    at_start, n_pairs = _at_start(rows)
    text = _PAGE.format(
        n_plans=n_plans,
        min_width=study.MIN_WIDTH_M,
        budget=study.BUDGET_M,
        n_train=model.n_rooms,
        threshold=model.threshold,
        table=_table(results),
        at_start=at_start,
        n_pairs=n_pairs,
        verdict="met" if any(r.success for r in results) else "not met",
        gains=_gains(rows),
        strata=_strata(rows),
        skipped=", ".join(f"`{n}` ({e})" for n, e in skipped) or "none",
    )
    path.write_text(text, encoding="utf-8")


def run_per_room_study(
    inputs: Path,
    out: Path,
    legalize_trace: study.LegalizeTrace,
    *,
    command: str,
    n_plans: int = study.N_PLANS,
) -> list[ArmResult]:
    """Run the 6.1 study end to end and write its three files into ``out``.

    Parameters
    ----------
    inputs : pathlib.Path
        ``results/p61_inputs.json`` (generated plans rebuilt from the J8 sheets).
    out : pathlib.Path
        Output directory: ``p61_per_room_raw.csv``, ``p61_per_room.md``,
        ``p61_per_room_manifest.json``.
    legalize_trace : callable
        :func:`archlux.legalize_trace`, injected (``bench`` may not import ``api``).
    command : str
        Command line recorded in the manifest.
    n_plans : int, optional
        Plans to keep (the frozen 40; fewer in tests).

    Returns
    -------
    list of ArmResult
        The test, one entry per scalarisation.
    """
    model = study.train_per_room()
    kept, skipped = study.select_plans(
        study.load_generated_plans(inputs), legalize_trace, n_plans=n_plans
    )
    rows = [r for n, c, plan in kept for r in study.plan_rows(n, c, plan, model, legalize_trace)]
    raw, page = out / "p61_per_room_raw.csv", out / "p61_per_room.md"
    study.write_raw(raw, rows)
    results = compare_arms(rows)
    write_page(page, rows, results, model=model, n_plans=len(kept), skipped=skipped)
    parameters = {
        "min_width_m": study.MIN_WIDTH_M,
        "budget_m": study.BUDGET_M,
        "repair_budget": study.REPAIR_BUDGET,
        "azimuths": list(study.AZIMUTHS),
        "saturation_tol_m": study.SATURATION_TOL_M,
        "plan_level": "AnalyticSurrogate(target_indicator='sDA')",
        "per_room": {
            "model": "RoomAffineSurrogate(AnalyticSurrogate) fitted on SplitFluxOracle rooms",
            "scale": model.surrogate.scale,
            "offset": model.surrogate.offset,
            "training_rooms": model.n_rooms,
            "share_above_threshold": model.threshold,
        },
        "arms": list(study.ARMS),
        "plans": [n for n, _, _ in kept],
        "skipped": [n for n, _ in skipped],
        "test": "exact McNemar, two-sided, Holm over 3 scalarisations, alpha 0.05",
    }
    record = repro.record(
        seed=study.SEED,
        command=command,
        parameters=parameters,
        inputs=[inputs],
        outputs=[raw, page],
    )
    repro.write_record(out / "p61_per_room_manifest.json", record)
    return results
