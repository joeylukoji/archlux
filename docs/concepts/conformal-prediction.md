# Conformal prediction

Four steps, one trap, one assumption. Module: `archlux.uq.conformal`.
Source: Vovk, Gammerman & Shafer (2005), [bibliography](../formulas/sources.md) no. 12.

## The four steps

1. **Freeze** the surrogate, issue the token (`freeze_and_issue`). The calibration
   set has never been read during training.
2. **Score** each calibration plan: \(s_i = \lvert y_i - \hat y_i\rvert / \hat\sigma_i\).
3. **Take the rank** \(k = \lceil (n+1)(1-\alpha)\rceil\) in the sorted scores.
   That is \(q̂\). Not the empirical quantile at \(1-\alpha\).
4. **Announce** the interval \(\hat y \pm q̂\,\hat\sigma\) and the target coverage
   \(1-\alpha\), with \(n\) shown.

Worked example. \(n = 100\), \(\alpha = 0{,}10\). The conformal rank is
\(\lceil 101 \times 0{,}90\rceil = 91\). The empirical quantile at 0.90 falls lower
(between ranks 90 and 91, interpolation). The conformal interval is
**strictly wider**. With 1,000 points the difference is tiny; with 100, the
guarantee fails if the correction is omitted.

If \(k > n\) (set too small for \(\alpha\)), `conformal_quantile` raises
`InvariantViolation`. No silent infinite bound.

## The exchangeability assumption

The coverage \(\ge 1-\alpha\) holds if the plan to bound is **exchangeable** with
the \(n\) calibration plans. A plan *selected* by Frank-Wolfe to maximize \(\hat y\)
no longer quite is: the optimizer seeks out the network's errors (winner's curse).
Each bound therefore declares its **regime** (`PerformanceBound.regime`), and the
report prints a coverage only for the three regimes that guarantee one:

| Regime | Calibration | Plan bounded | Coverage \(\ge 1-\alpha\) |
|---|---|---|---|
| `"exchangeable"` | passive plans | a plan exchangeable with them | guaranteed, marginally |
| `"selected"` | passive plans | a plan chosen by Frank-Wolfe | **not** guaranteed (winner's curse) |
| `"policy_calibrated"` | outputs of the same frozen policy | an output of that policy | guaranteed, marginally over start plans |
| `"selection_adjusted"` | the same, weighted by keep probabilities | an output of that policy kept by a randomized rule | guaranteed, marginally over start plans and the keep |

`legalize` picks the regime from the calibration it is given (`Calibration`,
`PolicyCalibration`, `SelectionCalibration`). For an exchangeable plan, if an
exchangeability test rejects, `build_bound` returns `None` and the certificate carries
`NOT EVALUABLE`.

## Exchangeability with grouped data

Variants of one dwelling (its azimuths, its corruptions) are **not** exchangeable with
each other: they share the plan. Two consequences, both enforced by
`bench.selection`:

- the sets are drawn on **source plans** (`data.provenance.split_by_group`), and
  `check_no_group_leakage` refuses a source that reaches two of train, validation,
  calibration and test;
- each calibration uses **one variant per source**; the test set may keep all of
  them, but its intervals then resample sources, not rows.

The guarantee is **marginal**: averaged over the draw of the calibration set and over
plans. It says nothing about a given orientation or prediction level; a stratum may
be far below \(1-\alpha\) while the marginal coverage holds.

## Measured: coverage after selection

Protocol `experiments/j5_selection.py` (`results/j5_selection.md`): 400 synthetic
two-room source plans x 4 azimuths, sets 40 / 10 / 25 / 25 % of the sources, the
analytic surrogate rescaled on train (kept because it wins on validation), the frozen
`SplitFluxOracle` as reference, \(\alpha = 0.10\), 10 repetitions with a fresh split,
50 calibration plans per half. Mean of the repetitions, Student 95 % interval over
them:

| Procedure | Coverage | Mean width | Guarantee |
|---|--:|--:|---|
| passive calibration, passive test plans | 88.6 % [85.9 ; 91.4] | 31.3 | yes (exchangeable) |
| passive calibration, plans chosen by Frank-Wolfe | **76.0 %** [71.9 ; 80.0] | 31.3 | **no** |
| calibration on the frozen policy's outputs | 91.3 % [88.2 ; 94.4] | 38.0 | yes (see below) |

Per stratum (passive calibrator on selected plans): west-facing 39.7 %, south 64.1 %,
highest prediction tercile 49.4 %. Even the passive calibrator covers only 61.7 % of
the south-facing passive plans: marginal coverage, not conditional.

The paper's B4 (89.8 % passive, 87.8 % selected) used intervals 4.7 target standard
deviations wide; with a surrogate rescaled on a training set the intervals narrow and
the selection effect is no longer small. The passive number does **not** carry over
to selected plans, and the size of the drop depends on how precise the surrogate is.

**Calibration on the frozen policy.** Freeze the surrogate and the policy (its
\(\hat q\) comes from the passive half of the calibration set). Run the policy from a
**second, disjoint** half and calibrate on its outputs. Under exchangeable source
plans, the policy's output on a new source is exchangeable with these, and the split
conformal guarantee holds again for that policy, at the price of wider intervals
(+21 % here). It holds for that frozen policy only: a policy re-tuned on these scores,
or a change of surrogate, needs a new calibration.

**Per room and with a varying \(\hat\sigma\)** (`experiments/j5_rooms.py`,
`results/j5_rooms.md`): 400 typed four-room synthetic plans x 4 azimuths, 5
repetitions, same reference. Per room (analytic surrogate rescaled per room, one
calibration room per source): passive 91.1 %, passive on selected **59.2 %**, frozen
policy 90.1 %. The drop is the same for every room type (58.6-59.7 %): it depends on
orientation (south passive 79.8 %, policy south 80.8 %), not on the room type. Per plan
with a bootstrap ensemble of 5 `DenseSurrogate` (\(\hat\sigma\) = spread of the
members, the first that varies): passive 88.3 %, passive on selected **45.1 %**, frozen
policy 90.3 %. With a more precise surrogate the selection effect gets larger, and the
policy calibration still restores the marginal level, not the per-stratum one (policy,
west 81.4 %, middle \(\hat\sigma\) tercile 81.9 %). Synthetic plans, closed-form
reference: none of this measures daylight.

**When the guarantee is not available**, the system says so rather than publish the
nominal level: `bench.selection.guarantee` returns `refused` below
`minimal_n_conformal(alpha)` and `not guaranteed` for a passive calibrator applied to
selected plans, and `below_target` flags any procedure or stratum whose
repetition-level interval lies under \(1-\alpha\).

## The selection-adjusted regime (PLAN.md 6.4)

A designer rarely keeps every plan the optimizer returns: they keep the ones that
**predict best**, a second selection on top of Frank-Wolfe's. The policy calibration
above does not cover it: it is exchangeable with *all* the policy's outputs, not with
the best-predicted ones. Module `archlux.uq.weighted`; sources: Tibshirani, Foygel
Barber, Candès & Ramdas (2019), weighted conformal under covariate shift; Fannjiang,
Bates, Angelopoulos, Listgarten & Jordan (2022), conformal prediction under feedback
covariate shift ([bibliography](../formulas/sources.md) nos. 29 and 30).

1. **The covariate is the start plan** \(Z\), not the plan returned. The score of a
   calibration start is taken at the frozen policy's output,
   \(s(Z) = \lvert y(\pi(Z)) - \hat y(\pi(Z))\rvert / \hat\sigma(\pi(Z))\). The
   deterministic move \(Z \mapsto \pi(Z)\) is part of the score, so no density of
   the returned plans is needed (they have none: Frank-Wolfe lands on faces of the
   polytope).
2. **The keep is randomized** with a known probability
   \(p = \min(1, \exp(\lambda(\hat y - t)/s))\) (`SoftSelection`), drawn by
   `solve.selection.select_randomized`. A kept start plan has density proportional to
   \(p(Z)\,P(dZ)\): a covariate shift whose likelihood ratio is \(p\) itself, known
   exactly, from quantities archlux has (the surrogate's prediction at the returned
   plan).
3. **Weighted quantile.** The interval is \(\hat y \pm \hat q(Z)\,\hat\sigma\), with
   \(\hat q(Z)\) the \(1-\alpha\) quantile of
   \(\sum_i p_i\,\delta_{s_i} + p_{n+1}\,\delta_{+\infty}\),
   \(p_i \propto p(Z_i)\), \(p_{n+1} \propto p(Z)\) (`weighted_conformal_quantile`).
   Equal weights give the split-conformal rank back.

**When the coverage holds**, marginally over the calibration draw, the start plan and
the keep: the calibration starts and the starts of use come from one distribution; the
policy (surrogate, its \(\hat q\), budget, Frank-Wolfe settings) and the rule
(\(t\), \(s\), \(\lambda\)) were frozen on data disjoint from the calibration set;
the plan was kept by the randomized rule with exactly these probabilities, all
\(> 0\). **When it does not**: a plan kept by a hard threshold (probability zero below
it, no likelihood ratio), the best of a batch, a hand pick, a rule fitted on the
calibration set, or a policy with other settings (`legalize` refuses that
calibration). It is never conditional on the plan, an orientation or a prediction level.
With heavy weights the effective calibration size \(( \sum p_i)^2 / \sum p_i^2\)
shrinks; when the test point carries more than \(\alpha\) of the mass the quantile is
infinite and the certificate says `NOT EVALUABLE` instead of publishing a bound. An
unweighted calibrator cannot claim the regime: `bound(..., regime="selection_adjusted")`
raises.

**Measured** (preregistration `docs/preregistration/6.4-coverage-under-selection.md`,
`experiments/p64_selection.py`, `results/p64_selection.md`): 24 calibration draws x
400 synthetic two-room source plans x 4 azimuths, the frozen `SplitFluxOracle` as
reference (the Radiance pipeline of 6.2 is postponed), \(\lambda = 1\), \(t\) and
\(s\) the median and standard deviation of the predictions at the policy's outputs
from the passive half. Mean over draws, Student 95 % interval:

| Procedure | Plans | Coverage | Width / target sd | TOST in [86 ; 94] % |
|---|---|--:|--:|:--:|
| passive (exchangeable regime) | all test plans | 88.9 % [86.5 ; 91.3] | 1.30 | yes (p = 0.011) |
| passive | Frank-Wolfe outputs kept by the rule (75.9 %) | **72.3 %** [67.1 ; 77.5] | 1.33 | no |
| policy, unweighted | same | 86.4 % [83.1 ; 89.8] | 1.53 | no |
| **selection-adjusted** (selected regime) | same | **91.2 %** [88.9 ; 93.5] | 1.60 | yes (p = 0.009) |

Coverage is restored in both regimes. The preregistered success criterion is still
**not met**: the intervals are 1.6 target standard deviations wide (criterion < 1).
The width is the surrogate's, not the procedure's: the passive intervals on
unselected plans already measure 1.3. Synthetic plans, closed-form reference: none of
this measures daylight.

## Direction of the indicators

- sDA, UDI, view: the **lower bound** is published (`>=`).
- ASE: the **upper bound** is published (`<=`).

One calibrator per indicator: the errors do not have the same scale.

## Pessimistic objective

Frank-Wolfe maximizes \(J = \hat\mu - q̂\,\hat\sigma\), not \(\hat\mu\). Where
\(\hat\sigma\) widens, \(J\) drops, and the optimizer backs off. Class:
`light.objective.Daylight`. The float \(q̂\) is injected: `light` does not import
`uq`.

**Measured limit.** Every shipped surrogate returns a **constant** \(\hat\sigma\)
(`AnalyticSurrogate.sigma_nominal`, `DenseSurrogate.uncertainty`). The penalty is then
a constant shift: it changes \(J\), not its gradient, and the optimizer lands on the
same plan with or without it (`results/ablations.md`: `fw_surrogate` and
`fw_surrogate_no_penalty` give identical outputs on all 270 cases). The pessimistic
objective only backs off once \(\hat\sigma\) varies with the plan.

Formula: [statistics](../formulas/statistics.md).
Tutorial: [calibrate a surrogate](../tutorials/calibrate-a-surrogate.md).
