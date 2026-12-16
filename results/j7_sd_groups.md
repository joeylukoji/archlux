# B7 breakdown against the closed form (not against simulations)

400 typed four-room synthetic source plans x 4 azimuths, split by source (train 200 / test 200 sources), seed 17. Reference: frozen `SplitFluxOracle`, a closed form: these errors say how well a surrogate reproduces that oracle, **not** daylight. Intervals resample whole source plans. Glazing is not represented (no openings, oracle ignores glazing): that breakdown needs the Swiss Dwellings run of `j7_sd_labels.py`.

## Plan level: `analytic_affine`

| grouping | group | n | clusters | MAE (score) [95 % cluster CI] | bias (score) [95 % CI] | relative MAE | Spearman |
|---|---|--:|--:|:--:|:--:|--:|--:|
| all | all | 800 | 200 | 11.400 [11.029 ; 11.770] | -0.118 [-0.278 ; +0.050] | 6.6 % | +0.983 |
| orientation | 0 | 200 | 200 | 4.821 [4.530 ; 5.134] | +3.104 [+2.501 ; +3.713] | 4.4 % | +0.859 |
| orientation | 180 | 200 | 200 | 16.951 [15.786 ; 18.136] | -14.687 [-16.340 ; -13.088] | 6.4 % | +0.945 |
| orientation | 270 | 200 | 200 | 16.971 [16.227 ; 17.681] | +16.971 [+16.257 ; +17.744] | 8.7 % | +0.998 |
| orientation | 90 | 200 | 200 | 6.856 [6.035 ; 7.724] | -5.858 [-6.857 ; -4.850] | 5.5 % | +0.996 |
| dominant_room_type | bathroom | 200 | 50 | 11.258 [10.550 ; 12.002] | -0.141 [-0.413 ; +0.137] | 6.5 % | +0.981 |
| dominant_room_type | bedroom | 212 | 53 | 10.935 [10.321 ; 11.587] | -0.102 [-0.416 ; +0.207] | 6.3 % | +0.984 |
| dominant_room_type | kitchen | 204 | 51 | 11.747 [11.079 ; 12.448] | -0.348 [-0.718 ; +0.044] | 6.9 % | +0.981 |
| dominant_room_type | living_room | 184 | 46 | 11.705 [10.939 ; 12.538] | +0.145 [-0.188 ; +0.494] | 6.7 % | +0.980 |
| glazing | not represented (no openings; oracle ignores glazing) | 800 | 200 | 11.400 [11.050 ; 11.757] | -0.118 [-0.274 ; +0.043] | 6.6 % | +0.983 |

## Plan level: `dense`

| grouping | group | n | clusters | MAE (score) [95 % cluster CI] | bias (score) [95 % CI] | relative MAE | Spearman |
|---|---|--:|--:|:--:|:--:|--:|--:|
| all | all | 800 | 200 | 1.890 [1.738 ; 2.048] | -0.058 [-0.194 ; +0.093] | 1.1 % | +0.999 |
| orientation | 0 | 200 | 200 | 1.007 [0.870 ; 1.148] | +0.053 [-0.155 ; +0.243] | 0.9 % | +0.991 |
| orientation | 180 | 200 | 200 | 1.989 [1.780 ; 2.224] | -0.263 [-0.608 ; +0.102] | 0.8 % | +0.995 |
| orientation | 270 | 200 | 200 | 3.372 [3.055 ; 3.711] | -0.200 [-0.774 ; +0.371] | 1.7 % | +0.999 |
| orientation | 90 | 200 | 200 | 1.192 [0.998 ; 1.402] | +0.178 [-0.087 ; +0.446] | 1.0 % | +0.991 |
| dominant_room_type | bathroom | 200 | 50 | 1.738 [1.477 ; 2.047] | -0.137 [-0.404 ; +0.128] | 1.0 % | +0.999 |
| dominant_room_type | bedroom | 212 | 53 | 1.824 [1.556 ; 2.122] | -0.229 [-0.525 ; +0.067] | 1.1 % | +0.999 |
| dominant_room_type | kitchen | 204 | 51 | 1.864 [1.615 ; 2.164] | -0.092 [-0.370 ; +0.201] | 1.1 % | +0.999 |
| dominant_room_type | living_room | 184 | 46 | 2.160 [1.788 ; 2.570] | +0.262 [-0.036 ; +0.557] | 1.2 % | +0.998 |
| glazing | not represented (no openings; oracle ignores glazing) | 800 | 200 | 1.890 [1.734 ; 2.053] | -0.058 [-0.199 ; +0.084] | 1.1 % | +0.999 |

## Plan level: `ensemble`

| grouping | group | n | clusters | MAE (score) [95 % cluster CI] | bias (score) [95 % CI] | relative MAE | Spearman |
|---|---|--:|--:|:--:|:--:|--:|--:|
| all | all | 800 | 200 | 1.908 [1.756 ; 2.067] | -0.076 [-0.211 ; +0.076] | 1.1 % | +0.999 |
| orientation | 0 | 200 | 200 | 1.014 [0.870 ; 1.160] | +0.014 [-0.192 ; +0.205] | 0.9 % | +0.990 |
| orientation | 180 | 200 | 200 | 1.955 [1.756 ; 2.180] | -0.309 [-0.651 ; +0.059] | 0.7 % | +0.994 |
| orientation | 270 | 200 | 200 | 3.397 [3.077 ; 3.738] | -0.183 [-0.760 ; +0.400] | 1.7 % | +0.999 |
| orientation | 90 | 200 | 200 | 1.267 [1.072 ; 1.478] | +0.172 [-0.109 ; +0.451] | 1.0 % | +0.991 |
| dominant_room_type | bathroom | 200 | 50 | 1.774 [1.498 ; 2.080] | -0.124 [-0.405 ; +0.160] | 1.0 % | +0.998 |
| dominant_room_type | bedroom | 212 | 53 | 1.847 [1.576 ; 2.147] | -0.241 [-0.540 ; +0.061] | 1.1 % | +0.999 |
| dominant_room_type | kitchen | 204 | 51 | 1.884 [1.636 ; 2.178] | -0.102 [-0.371 ; +0.187] | 1.1 % | +0.999 |
| dominant_room_type | living_room | 184 | 46 | 2.150 [1.781 ; 2.557] | +0.193 [-0.104 ; +0.481] | 1.2 % | +0.998 |
| glazing | not represented (no openings; oracle ignores glazing) | 800 | 200 | 1.908 [1.752 ; 2.070] | -0.076 [-0.218 ; +0.065] | 1.1 % | +0.999 |

## Room level: analytic surrogate rescaled per room

| grouping | group | n | clusters | MAE (score) [95 % cluster CI] | bias (score) [95 % CI] | relative MAE | Spearman |
|---|---|--:|--:|:--:|:--:|--:|--:|
| all | all | 3200 | 200 | 4.387 [4.276 ; 4.495] | -0.020 [-0.049 ; +0.009] | 10.2 % | +0.963 |
| room_type | bathroom | 800 | 200 | 4.235 [4.036 ; 4.425] | -0.026 [-0.444 ; +0.375] | 9.7 % | +0.964 |
| room_type | bedroom | 800 | 200 | 4.325 [4.130 ; 4.526] | -0.093 [-0.545 ; +0.345] | 10.1 % | +0.960 |
| room_type | kitchen | 800 | 200 | 4.633 [4.422 ; 4.851] | -0.064 [-0.536 ; +0.403] | 10.7 % | +0.962 |
| room_type | living_room | 800 | 200 | 4.355 [4.141 ; 4.555] | +0.102 [-0.355 ; +0.524] | 10.2 % | +0.965 |
| orientation | 0 | 800 | 200 | 2.948 [2.814 ; 3.086] | +1.796 [+1.658 ; +1.928] | 10.9 % | +0.894 |
| orientation | 180 | 800 | 200 | 6.224 [5.964 ; 6.480] | -4.923 [-5.295 ; -4.542] | 9.5 % | +0.955 |
| orientation | 270 | 800 | 200 | 5.025 [4.805 ; 5.248] | +3.599 [+3.393 ; +3.806] | 10.3 % | +0.969 |
| orientation | 90 | 800 | 200 | 3.351 [3.168 ; 3.536] | -0.552 [-0.872 ; -0.242] | 10.8 % | +0.919 |
