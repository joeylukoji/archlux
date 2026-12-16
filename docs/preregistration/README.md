# Preregistrations (PLAN.md phase 6)

Every phase-6 experiment is preregistered here **before** it is run: hypothesis, metric,
statistical test, sample size (computed with `archlux.bench.stats.power`), seeds and
split. A preregistration is frozen by the commit that adds it; a later change is a new
file that says what changed and why, never an edit. Results are published whatever they
say, negative ones included.

The sample sizes are reproduced, from the repository root, by
`python experiments/prereg_power.py`; `tests/test_experiments_prereg.py` checks that each
frozen file quotes the line that script prints.

| File | Experiment | Sample size | Script → results | Status |
|---|---|---|---|---|
| [`6.1-per-room-surrogate.md`](6.1-per-room-surrogate.md) | Per-room surrogate and its scalarisation | 40 plans × 8 azimuths | `p61_per_room.py` → `p61_per_room{.md,_raw.csv}` | Frozen |
| [`6.3-surrogate-vs-baselines.md`](6.3-surrogate-vs-baselines.md) | Surrogate against trivial baselines | ≥ 11,919 test rooms | `p63_baselines.py` → `p63_baselines{.md,_raw.csv}` | Frozen |
| [`6.4-coverage-under-selection.md`](6.4-coverage-under-selection.md) | Conformal coverage under selection | 24 draws × 400 plans × 4 azimuths | `p64_selection.py` → `p64_selection{.md,_raw.csv}` | Frozen |
| [`6.6-active-learning.md`](6.6-active-learning.md) | Active against random acquisition | 959 paired campaigns | `p66_active.py` → `p66_active{.md,_raw.csv}` | Frozen |

Frozen on 2026-12-16 by commit `<hash>` (recorded by the commit that follows it).
The reference oracle of 6.3, 6.4 and 6.6 is the frozen `SplitFluxOracle` until the
Radiance pipeline of 6.2 (postponed) exists.

Template: [`TEMPLATE.md`](TEMPLATE.md).
