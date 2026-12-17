# Radiance validation v3

Radiance: CIE overcast sky, -aa 0.05; 440 of 440 plans measured.

## A. Ranking (Spearman rho within family, averaged; bootstrap 95 % CI)

n = 200 plans

| model | rho vs mean lux | 95 % CI | rho vs total flux | 95 % CI |
|---|---|---|---|---|
| oracle_split_flux | -0.04 | [-0.17, 0.09] | 0.01 | [-0.13, 0.15] |
| analytic | -0.04 | [-0.17, 0.09] | -0.00 | [-0.14, 0.14] |
| dense_before | -0.03 | [-0.17, 0.10] | 0.02 | [-0.12, 0.16] |
| dense_after | -0.03 | [-0.17, 0.10] | 0.02 | [-0.12, 0.16] |

rho vs total flux, by family:

| geometry        |   oracle_split_flux |   analytic |   dense_before |   dense_after |
|:----------------|--------------------:|-----------:|---------------:|--------------:|
| generated       |                0.24 |       0.25 |           0.25 |          0.25 |
| split2          |                0.09 |       0.02 |           0.09 |          0.09 |
| t2              |               -0.27 |      -0.21 |          -0.27 |         -0.26 |
| t3_load_bearing |               -0.01 |      -0.06 |           0.02 |          0.01 |

## B. Frank-Wolfe: gain measured by Radiance (mean over plans; bootstrap 95 % CI; Wilcoxon vs 0)

n = 192 optimisations

| objective | plans moved | gain mean lux % | 95 % CI | p | gain total flux % | 95 % CI | p |
|---|---|---|---|---|---|---|---|
| analytic | 35/48 | +2.02 | [+1.48, +2.58] | 1.25e-09 | +2.02 | [+1.49, +2.57] | 1.25e-09 |
| new | 48/48 | +1.89 | [+1.26, +2.52] | 8.85e-07 | +1.89 | [+1.30, +2.51] | 8.85e-07 |
| old | 48/48 | +2.05 | [+1.44, +2.67] | 1.93e-07 | +2.05 | [+1.47, +2.66] | 1.93e-07 |
| oracle | 48/48 | +2.93 | [+2.39, +3.50] | 8.96e-12 | +2.93 | [+2.34, +3.48] | 8.96e-12 |

Spearman(oracle-predicted gain, Radiance total-flux gain) over all optimisations: 0.43
