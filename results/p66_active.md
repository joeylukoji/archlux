# 6.6: active against random acquisition

Preregistered in `docs/preregistration/6.6-active-learning.md`. 959 paired campaigns (pool 48, budget 24 in batches of 4, 16 calibration and 30 hold-out plans), seeds `derive(17, "6.6/<k>")`, oracle `SplitFluxOracle`. Raw rows: `p66_active_raw.csv`.

| quantity | value |
|---|---|
| mean width, random | 10.765 |
| mean width, active | 10.739 |
| mean of width_random - width_active | **+0.026** |
| paired bootstrap 95 % interval | [-0.275, +0.327] |
| active narrower | 464 / 959 |
| Wilcoxon signed-rank p (two-sided) | 0.801 |
| TOST p (margin ±0.528) | 0.000581 |
| TOST equivalent at alpha 0.05 | True |

**Verdict: equivalent.**

## Deviations from the preregistration

None in the protocol, the sample size, the seeds, the tests or the margin. Two details the preregistration leaves open are fixed here: the bootstrap uses 9999 replications on seed `derive(17, "6.6/bootstrap")`.
