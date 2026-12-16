"""PLAN.md 6.1: statistics and page of the per-room study (``experiments/p61_per_room.py``).

Reads the raw rows of :mod:`archlux.bench.per_room_study` and applies the preregistered
test: exact McNemar on the paired binary outcome (degenerate variant or not), per-room
scalarisation against plan-level surrogate, same plans and azimuths, two-sided, Holm
across the three scalarisations at ``alpha = 0.05``. Intervals resample whole plans
(the eight azimuths of one plan are not independent).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from archlux.bench import per_room_study as study, repro
from archlux.bench.stats import (
    Interval,
    cluster_bootstrap_proportion,
    holm_adjusted,
    mcnemar_exact,
)
from archlux.seeds import derive
from archlux.types import SCALARISATIONS

__all__ = ["ArmResult", "compare_arms", "run_per_room_study", "write_page"]

ALPHA = 0.05
N_BOOT = 2000
_Unadjusted = tuple[str, int, Interval, Interval, Interval, int, int, float]

_PAGE = """# 6.1: per-room surrogate against plan-level surrogate

Preregistration:
[`docs/preregistration/6.1-per-room-surrogate.md`](../docs/preregistration/6.1-per-room-surrogate.md).
Script: `experiments/p61_per_room.py` (logic in `archlux.bench.per_room_study` and
`archlux.bench.per_room_report`). Raw rows: `p61_per_room_raw.csv`, one row per plan,
azimuth and arm. Manifest: `p61_per_room_manifest.json`.

## What is measured

{n_plans} generated plans x 8 azimuths. Each plan is legalized once (tiling, repair budget
16, regulatory `min_width` = {min_width:.2f} m, no minimum area). From that valid plan,
Frank-Wolfe runs within a {budget:g} m budget under four objectives, all built on the B9
surrogate `AnalyticSurrogate("sDA")`:

- `plan`: the plan-level value, the sum of the room values (the B9 objective);
- `area_mean`: area-weighted mean of the room intensities (value per square metre);
- `soft_min`: smooth minimum of the room intensities (log-sum-exp, temperature 0.05);
- `share_above`: smoothed share of rooms whose intensity exceeds the median intensity
  of the starting plan at that azimuth (sigmoid, temperature 0.05).

Formulas: `docs/formulas/scalarisation.md`. A variant is **degenerate** when one of its
rooms has its smaller side on `min_width` (within {tol_mm:g} mm). This measures where the
optimiser pushes the rooms, **not daylight**: the surrogate is a closed form, not a
simulation, and its values are not an sDA.

## Result

Exact two-sided McNemar per scalarisation against `plan` on the same (plan, azimuth)
pairs, Holm over the three scalarisations, alpha = 0.05. `b`: pairs degenerate under
`plan` only; `c`: under the scalarisation only. Shares and difference with 95 %
intervals that resample whole plans (2,000 replicates).

{table}

Plans whose legalization failed (all their pairs excluded): {failed}.

Before any Frank-Wolfe step, {at_start} of the {n_pairs} starting plans (plan, azimuth)
already have a room on `min_width`: the L1 legalization widens a narrow generated room
just to the minimum and no further. Such a pair is counted degenerate in an arm when
Frank-Wolfe leaves that room there. `area_mean` is the plan value divided by the total
room area, which a tiling of a fixed outline keeps constant: it is expected to move the
rooms as the plan-level value does.

**Success criterion (no degenerate variant, and fewer than the plan-level surrogate at
Holm p < 0.05): {verdict}.** As preregistered, if it is not met J9 stays suspended and
the paper keeps the plan-level surrogate as a stated limitation.

## Deviations from the preregistration

1. **Sample size.** The preregistration asks for at least 40 generated plans x 8
   azimuths, from the HouseDiffusion corpus. That corpus (`j8_plans_divers.jsonl`) is
   not in the repository. The run uses the {n_plans} generated plans the repository
   holds: every published repaired sheet of the `divers` conditioning, rebuilt to about
   1 mm in `results/j9_inputs.json` (`timing_plans`). The power function
   (`bench.stats.power`, paired difference approximated by a one-sample t-test, effect =
   the B9 rate 20/48, alpha 0.05/3, power 0.80) asks for {required} pairs; the run has
   the pairs counted in the table.
2. **Status of the preregistration.** The file still reads "Frozen on: not yet
   (draft)". It was followed as written, not edited.
3. **Choices the preregistration leaves open, fixed before the run:** the surrogate
   (`AnalyticSurrogate("sDA")`, the B9 one), the temperatures (0.05, the default), the
   threshold of `share_above` (median starting intensity), the 1 mm tolerance, the
   3 m budget and the legalization settings of B9 with `min_width` raised to 0.90 m.
4. **Seeds.** Every row carries `derive(17, "6.1/<plan>/<azimuth>")`, but the pipeline
   is deterministic and consumes no randomness; the bootstrap intervals use
   `derive(17, "6.1/bootstrap/<scalarisation>")`.
5. **Split.** "Surrogate trained on sites disjoint from the optimised plans" holds
   vacuously: the analytic surrogate is a closed form, never trained.
6. **Independence.** McNemar treats the 8 azimuths of a plan as independent pairs; they
   are not. The plan-bootstrap intervals are reported next to it for that reason.
7. **`results/orientation/`** is not regenerated here: the J9 figure stays as published,
   and this page measures the preregistered quantity on fresh variants.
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
        Share of degenerate variants, with a 95 % plan-bootstrap interval.
    difference : Interval
        ``arm_share - plan_share``, with a 95 % paired plan-bootstrap interval.
    only_plan, only_arm : int
        Discordant pairs: degenerate under the plan-level surrogate only (``b``), or under
        the scalarisation only (``c``).
    p_value, p_holm : float
        Exact two-sided McNemar p-value, and its Holm adjustment over the three arms.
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

    @property
    def success(self) -> bool:
        """Preregistered criterion: no degenerate variant, and fewer (Holm p < 0.05).

        Returns
        -------
        bool
            Whether this scalarisation meets the success criterion.
        """
        fewer = self.only_arm < self.only_plan and self.p_holm < ALPHA
        return fewer and self.arm_share.value == 0.0


def _paired(rows: list[study.Row], arm: str) -> list[tuple[str, bool, bool]]:
    ok = {(r["plan"], r["azimuth"], r["arm"]): r for r in rows if r["status"] == "ok"}
    return [
        (plan, bool(ok[(plan, az, "plan")]["degenerate"]), bool(r["degenerate"]))
        for (plan, az, name), r in sorted(ok.items())
        if name == arm and (plan, az, "plan") in ok
    ]


def _difference(pairs: list[tuple[str, bool, bool]], seed: int) -> Interval:
    names = sorted({p for p, _, _ in pairs})
    index = {n: i for i, n in enumerate(names)}
    delta, size = np.zeros(len(names)), np.zeros(len(names))
    for plan, base, arm in pairs:
        delta[index[plan]] += float(arm) - float(base)
        size[index[plan]] += 1
    draws = np.random.default_rng(seed).integers(0, len(names), size=(N_BOOT, len(names)))
    rates = delta[draws].sum(axis=1) / size[draws].sum(axis=1)
    low, high = np.quantile(rates, [ALPHA / 2, 1 - ALPHA / 2])
    return Interval(float(delta.sum() / size.sum()), float(low), float(high))


def _unadjusted(rows: list[study.Row], arm: str) -> _Unadjusted:
    pairs = _paired(rows, arm)
    plans = [p for p, _, _ in pairs]
    seed = derive(study.SEED, f"6.1/bootstrap/{arm}")
    b = sum(base and not other for _, base, other in pairs)
    c = sum(other and not base for _, base, other in pairs)
    return (
        arm,
        len(pairs),
        cluster_bootstrap_proportion([x for _, x, _ in pairs], plans, seed=seed),
        cluster_bootstrap_proportion([y for _, _, y in pairs], plans, seed=seed),
        _difference(pairs, seed),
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
    adjusted = holm_adjusted([f[-1] for f in found])
    return [ArmResult(*f, p_holm=p) for f, p in zip(found, adjusted, strict=True)]


def _pct(interval: Interval) -> str:
    return f"{100 * interval.value:.1f} % [{100 * interval.low:.1f}, {100 * interval.high:.1f}]"


def _table(results: list[ArmResult]) -> list[str]:
    lines = [
        "| scalarisation | pairs | plan-level degenerate | per-room degenerate "
        "| difference | b | c | p (exact McNemar) | p (Holm) | criterion met |",
        "|---|--:|--:|--:|--:|--:|--:|--:|--:|---|",
    ]
    for r in results:
        lines.append(
            f"| `{r.arm}` | {r.pairs} | {_pct(r.plan_share)} | {_pct(r.arm_share)} "
            f"| {_pct(r.difference)} | {r.only_plan} | {r.only_arm} | {r.p_value:.3g} "
            f"| {r.p_holm:.3g} | {'yes' if r.success else 'no'} |"
        )
    return lines


def _failures(rows: list[study.Row]) -> str:
    failed = sorted({r["plan"] for r in rows if str(r["status"]).startswith("legalize:")})
    return ", ".join(f"`{p}`" for p in failed) or "none"


def _at_start(rows: list[study.Row]) -> tuple[int, int]:
    starts = [r for r in rows if r["arm"] == "plan" and r["status"] == "ok"]
    limit = study.MIN_WIDTH_M + study.DEGENERATE_TOL_M
    return sum(float(r["smallest_side_start_m"]) <= limit for r in starts), len(starts)


def write_page(path: Path, rows: list[study.Row], results: list[ArmResult], n_plans: int) -> None:
    """Write ``p61_per_room.md``: protocol, result table, verdict and deviations.

    Parameters
    ----------
    path : pathlib.Path
        Output page.
    rows : list of dict
        Raw rows.
    results : list of ArmResult
        Output of :func:`compare_arms`.
    n_plans : int
        Generated plans run.
    """
    template = _PAGE
    verdict = "met" if any(r.success for r in results) else "not met"
    at_start, n_pairs = _at_start(rows)
    text = template.format(
        at_start=at_start,
        n_pairs=n_pairs,
        n_plans=n_plans,
        failed=_failures(rows),
        required=study.required_pairs(),
        table="\n".join(_table(results)),
        verdict=verdict,
        min_width=study.MIN_WIDTH_M,
        budget=study.BUDGET_M,
        tol_mm=1000 * study.DEGENERATE_TOL_M,
    )
    path.write_text(text, encoding="utf-8")


def run_per_room_study(
    inputs: Path,
    out: Path,
    legalize_trace: study.LegalizeTrace,
    *,
    command: str,
    n_plans: int | None = None,
) -> list[ArmResult]:
    """Run the 6.1 study end to end and write its three files into ``out``.

    Parameters
    ----------
    inputs : pathlib.Path
        ``results/j9_inputs.json`` (generated plans held by the repository).
    out : pathlib.Path
        Output directory: ``p61_per_room_raw.csv``, ``p61_per_room.md``,
        ``p61_per_room_manifest.json``.
    legalize_trace : callable
        :func:`archlux.legalize_trace`, injected (``bench`` may not import ``api``).
    command : str
        Command line recorded in the manifest.
    n_plans : int or None, optional
        Run only the first plans (tests); ``None`` runs them all.

    Returns
    -------
    list of ArmResult
        The test, one entry per scalarisation.
    """
    plans = list(study.load_generated_plans(inputs).items())[:n_plans]
    rows = [row for name, plan in plans for row in study.plan_rows(name, plan, legalize_trace)]
    raw, page = out / "p61_per_room_raw.csv", out / "p61_per_room.md"
    study.write_raw(raw, rows)
    results = compare_arms(rows)
    write_page(page, rows, results, len(plans))
    parameters = {
        "min_width_m": study.MIN_WIDTH_M,
        "budget_m": study.BUDGET_M,
        "repair_budget": study.REPAIR_BUDGET,
        "azimuths": list(study.AZIMUTHS),
        "degenerate_tol_m": study.DEGENERATE_TOL_M,
        "surrogate": "AnalyticSurrogate(target_indicator='sDA')",
        "arms": list(study.ARMS),
        "n_plans": len(plans),
        "required_pairs": study.required_pairs(),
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
