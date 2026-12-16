# 6.4 Coverage under selection

400 source plans x 4 azimuths, 24 calibration draws, alpha = 0.1, seed 17, oracle SplitFluxOracle. Raw rows: `p64_selection_raw.csv`.

| procedure | regime | draws | mean coverage [95 % CI over draws] | TOST p | equivalent | pooled [Clopper-Pearson 95 %] | draws within band | width / sd [95 % CI] |
|---|---|--:|:--:|--:|:--:|:--:|--:|:--:|
| passive | exchangeable | 24 | 88.9 % [86.5 ; 91.3] | 0.0108 | yes | 88.9 % [88.2 ; 89.5] | 58 % | 1.299 [1.220 ; 1.379] |
| passive_on_selected | descriptive | 24 | 72.3 % [67.1 ; 77.5] | 1.0000 | no | 72.2 % [71.2 ; 73.2] | 21 % | 1.331 [1.239 ; 1.423] |
| policy | descriptive | 24 | 86.4 % [83.1 ; 89.8] | 0.4019 | no | 86.8 % [86.0 ; 87.6] | 54 % | 1.530 [1.499 ; 1.562] |
| selection_adjusted | selected | 24 | 91.2 % [88.9 ; 93.5] | 0.0087 | yes | 91.3 % [90.7 ; 92.0] | 46 % | 1.603 [1.549 ; 1.657] |

- TOST equivalence, exchangeable: yes (p = 0.0108); selected: yes (p = 0.0087).
- Mean width / target sd, selected regime: 1.603 (criterion < 1).
- Paired Wilcoxon, selected - exchangeable coverage (descriptive): statistic 100.0, p = 0.1600; mean difference +2.3 points.
- **Success criterion: NOT met.**

Kept by the randomized rule: 7285 of 9600 test plans (75.9 %). Policy half: 50 points, Kish effective size 44.1 on average (min 37.8). Infinite weighted intervals: 0.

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
