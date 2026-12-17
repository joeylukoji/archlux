# Coverage under selection, facade-aware oracle

400 source plans x 4 azimuths, 24 draws, alpha = 0.1, seed 17, oracle FacadeFluxOracle on four fixed windows (two south, two north).

| procedure | regime | draws | mean coverage [95 % CI over draws] | TOST p | equivalent | pooled [Clopper-Pearson 95 %] | draws within band | width / sd [95 % CI] |
|---|---|--:|:--:|--:|:--:|:--:|--:|:--:|
| passive | exchangeable | 24 | 89.6 % [87.7 ; 91.5] | 0.0003 | yes | 89.6 % [89.0 ; 90.2] | 58 % | 2.971 [2.854 ; 3.087] |
| passive_on_selected | descriptive | 24 | 79.4 % [71.5 ; 87.3] | 0.9514 | no | 78.9 % [77.9 ; 79.8] | 12 % | 2.387 [2.298 ; 2.476] |
| policy | descriptive | 24 | 89.6 % [87.9 ; 91.2] | 0.0001 | yes | 89.5 % [88.8 ; 90.2] | 67 % | 2.512 [2.485 ; 2.540] |
| selection_adjusted | selected | 24 | 90.4 % [89.0 ; 91.8] | 0.0000 | yes | 90.4 % [89.7 ; 91.1] | 75 % | 2.518 [2.489 ; 2.547] |

- TOST equivalence, exchangeable: yes (p = 0.0003); selected: yes (p = 0.0000).
- Mean width / target sd, selected regime: 2.518 (criterion < 1).
- Paired Wilcoxon, selected - exchangeable coverage (descriptive): statistic 122.0, p = 0.4389; mean difference +0.8 points.
- **Success criterion: NOT met.**

Kept by the randomized rule: 7090 of 9600 test plans (73.9 %). Policy half: 50 points, Kish effective size 43.1 on average (min 38.3). Infinite weighted intervals: 0.

## Deviations from the preregistration

1. **Selection rule, not specified by the preregistration.** It names "weighted
   conformal with randomised selection" without the rule. Fixed in code before the run
   (`bench.selection_adjusted.SHARPNESS`, `uq.weighted.SoftSelection`): a returned plan
   is kept with probability `min(1, exp((y_hat - t) / s))`, `t` and `s` the median and
   standard deviation of the predictions at the policy's outputs from the *passive*
   calibration half (disjoint from the weighted calibration and the test). The selected
   regime is therefore measured on the Frank-Wolfe outputs **the rule kept**, not on every
   output: without a randomized keep there is no likelihood ratio to weight by, and the
   weighted procedure reduces to the existing `policy` one (weights all equal).
2. **Raw columns.** `p64_selection_raw.csv` has exactly the columns of
   `j5_selection_raw.csv`; the keep probabilities are not a column. Each draw's rule
   (`rule_threshold`, `rule_scale`, `rule_sharpness`), its seeds and sizes are in
   `p64_selection_manifest.json` (`runs`).
3. **Pooled Clopper-Pearson.** It treats the pooled test plans as independent; they are
   clustered (4 azimuths per source, one calibration per draw), so it is narrower than
   the uncertainty of the mean coverage. The test is the TOST over draws, as
   preregistered; the pooled interval is descriptive.

Not a deviation: the reference oracle is the frozen `SplitFluxOracle`, as preregistered;
the Radiance pipeline of 6.2 is postponed, and the conclusion is about coverage of this
closed-form oracle only.
