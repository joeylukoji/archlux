# 6.1: per-room surrogate against plan-level surrogate

Preregistration:
[`docs/preregistration/6.1-per-room-surrogate.md`](../docs/preregistration/6.1-per-room-surrogate.md).
Script: `experiments/p61_per_room.py` (logic in `archlux.bench.per_room_study` and
`archlux.bench.per_room_report`). Raw rows: `p61_per_room_raw.csv`, one row per plan,
azimuth and arm. Manifest: `p61_per_room_manifest.json`.

## What is measured

23 generated plans x 8 azimuths. Each plan is legalized once (tiling, repair budget
16, regulatory `min_width` = 0.90 m, no minimum area). From that valid plan,
Frank-Wolfe runs within a 3 m budget under four objectives, all built on the B9
surrogate `AnalyticSurrogate("sDA")`:

- `plan`: the plan-level value, the sum of the room values (the B9 objective);
- `area_mean`: area-weighted mean of the room intensities (value per square metre);
- `soft_min`: smooth minimum of the room intensities (log-sum-exp, temperature 0.05);
- `share_above`: smoothed share of rooms whose intensity exceeds the median intensity
  of the starting plan at that azimuth (sigmoid, temperature 0.05).

Formulas: `docs/formulas/scalarisation.md`. A variant is **degenerate** when one of its
rooms has its smaller side on `min_width` (within 1 mm). This measures where the
optimiser pushes the rooms, **not daylight**: the surrogate is a closed form, not a
simulation, and its values are not an sDA.

## Result

Exact two-sided McNemar per scalarisation against `plan` on the same (plan, azimuth)
pairs, Holm over the three scalarisations, alpha = 0.05. `b`: pairs degenerate under
`plan` only; `c`: under the scalarisation only. Shares and difference with 95 %
intervals that resample whole plans (2,000 replicates).

| scalarisation | pairs | plan-level degenerate | per-room degenerate | difference | b | c | p (exact McNemar) | p (Holm) | criterion met |
|---|--:|--:|--:|--:|--:|--:|--:|--:|---|
| `area_mean` | 184 | 54.9 % [42.9, 65.8] | 54.9 % [42.9, 65.8] | 0.0 % [0.0, 0.0] | 0 | 0 | 1 | 1 | no |
| `soft_min` | 184 | 54.9 % [43.5, 66.3] | 48.4 % [37.0, 59.2] | -6.5 % [-15.2, 2.7] | 35 | 23 | 0.148 | 0.444 | no |
| `share_above` | 184 | 54.9 % [42.9, 65.8] | 56.5 % [46.7, 65.8] | 1.6 % [-6.5, 9.8] | 30 | 33 | 0.801 | 1 | no |

Plans whose legalization failed (all their pairs excluded): none.

Before any Frank-Wolfe step, 64 of the 184 starting plans (plan, azimuth)
already have a room on `min_width`: the L1 legalization widens a narrow generated room
just to the minimum and no further. Such a pair is counted degenerate in an arm when
Frank-Wolfe leaves that room there. `area_mean` is the plan value divided by the total
room area, which a tiling of a fixed outline keeps constant: it is expected to move the
rooms as the plan-level value does.

**Success criterion (no degenerate variant, and fewer than the plan-level surrogate at
Holm p < 0.05): not met.** As preregistered, if it is not met J9 stays suspended and
the paper keeps the plan-level surrogate as a stated limitation.

## Deviations from the preregistration

1. **Sample size.** The preregistration asks for at least 40 generated plans x 8
   azimuths, from the HouseDiffusion corpus. That corpus (`j8_plans_divers.jsonl`) is
   not in the repository. The run uses the 23 generated plans the repository
   holds: every published repaired sheet of the `divers` conditioning, rebuilt to about
   1 mm in `results/j9_inputs.json` (`timing_plans`). The power function
   (`bench.stats.power`, paired difference approximated by a one-sample t-test, effect =
   the B9 rate 20/48, alpha 0.05/3, power 0.80) asks for 18 pairs; the run has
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
