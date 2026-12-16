# 6.1: per-room surrogate against plan-level surrogate

Preregistration (frozen):
[`docs/preregistration/6.1-per-room-surrogate.md`](../docs/preregistration/6.1-per-room-surrogate.md).
Scripts: `experiments/p61_inputs.py` (inputs), `experiments/p61_per_room.py` (logic in
`archlux.bench.per_room_study` and `archlux.bench.per_room_report`). Raw rows:
`p61_per_room_raw.csv`, one row per plan, azimuth and arm. Manifest:
`p61_per_room_manifest.json`.

## What is measured

40 HouseDiffusion plans (J8 sheets, B9 plans excluded, permutation
`derive(17, "6.1/plans")`) x 8 azimuths. Each plan is legalized once (tiling, repair
budget 16, regulatory `min_width` = 0.90 m), then Frank-Wolfe runs from it within
a 3 m budget:

- `plan` arm: the plan-level `AnalyticSurrogate("sDA")`, the B9 objective;
- per-room arms: a per-room surrogate (analytic room values rescaled per room, fitted on
  3200 rooms of synthetic four-room plans labelled per room by the frozen
  `SplitFluxOracle`, seed `derive(17, "6.1/train")`), optimised through
  `area_mean` (area-weighted mean of room intensities), `soft_min` (smooth minimum over
  rooms, log-sum-exp, temperature 0.05) and `share_above` (smoothed share of rooms whose
  intensity exceeds 1.367, the median per-room intensity of the training labels).

Formulas: `docs/formulas/scalarisation.md`. A variant is **saturated** when a room has its
smaller side `<= min_width + 0.001 m`. This measures where the optimiser pushes the rooms,
**not daylight**: both surrogates are closed forms, neither a simulation nor an sDA.

## Primary result

Exact two-sided McNemar per scalarisation against `plan` on the same (plan, azimuth)
pairs, Holm across the three scalarisations, alpha = 0.05. `b`: pairs saturated under
`plan` only; `c`: under the per-room arm only. Shares and difference with 95 % intervals
that resample whole plans (2,000 replicates).

| scalarisation | pairs | plan-level saturated | per-room saturated | difference | b | c | p (exact McNemar) | p (Holm) | Holm rejects | criterion met |
|---|--:|--:|--:|--:|--:|--:|--:|--:|---|---|
| `area_mean` | 320 | 59.4 % [50.6, 68.1] | 59.4 % [50.6, 68.1] | 0.0 % [0.0, 0.0] | 0 | 0 | 1 | 1 | no | no |
| `soft_min` | 320 | 59.4 % [50.6, 68.4] | 14.4 % [8.4, 21.6] | -45.0 % [-54.4, -35.3] | 157 | 13 | 1.45e-32 | 4.34e-32 | yes | no |
| `share_above` | 320 | 59.4 % [50.6, 68.1] | 41.9 % [34.4, 50.0] | -17.5 % [-27.8, -7.8] | 99 | 43 | 2.96e-06 | 5.92e-06 | yes | no |

Before any Frank-Wolfe step, 128 of the 320 starting variants already have a
room on `min_width`: the legalization widens a narrow generated room just to the minimum.
Such a variant counts as saturated in an arm when Frank-Wolfe leaves that room there.

**Success criterion (fewer saturated variants than `plan` at Holm p < 0.05, and no
saturated variant): not met.** As preregistered, a failure means J9 stays suspended, the
paper keeps the plan-level surrogate and states the saturation as a limitation.

## Secondary: predicted gain of each objective

Mean of `objective_after - objective_before` over the variants of each arm, in the unit of
that arm's objective (not comparable across arms), 95 % plan-bootstrap interval.

| arm | variants | mean predicted gain [95 %] |
|---|--:|--:|
| `plan` | 320 | 25.04 [21.17, 29.18] |
| `area_mean` | 320 | 0.2874 [0.2572, 0.3177] |
| `soft_min` | 320 | 0.5258 [0.4647, 0.5873] |
| `share_above` | 320 | 0.1579 [0.1404, 0.175] |

## By HouseDiffusion conditioning

Saturated variants / variants, per arm (descriptive, no test).

| arm | divers | etoile | plausible |
|---|--:|--:|--:|
| `plan` | 140 / 216 | 26 / 56 | 24 / 48 |
| `area_mean` | 140 / 216 | 26 / 56 | 24 / 48 |
| `soft_min` | 42 / 216 | 1 / 56 | 3 / 48 |
| `share_above` | 101 / 216 | 18 / 56 | 15 / 48 |

## Plans skipped by the legalization

In permutation order, before the last kept plan: `divers/hd0047` (GridNotRecoverable), `plausible/hd00_015` (GridNotRecoverable), `divers/hd0092` (GridNotRecoverable), `divers/hd0015` (GridNotRecoverable), `divers/hd0079` (GridNotRecoverable), `etoile/hd00_015` (GridNotRecoverable), `divers/hd0096` (GridNotRecoverable), `plausible/hd00_031` (GridNotRecoverable), `divers/hd0076` (GridNotRecoverable), `divers/hd0072` (GridNotRecoverable), `divers/hd0043` (GridNotRecoverable), `divers/hd0083` (GridNotRecoverable).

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
