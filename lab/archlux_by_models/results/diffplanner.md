# Milestone 8: legalizing **actually generated** plans

DiffPlanner (IEEE TVCG 2025), official weights, raw stage-3 boxes, boundary-conditioned RPLAN test outlines. Outline below: the **bounding box** of the rooms (milestone-8 protocol, for comparison with HouseDiffusion). 16 plans, 114 rooms. Scale 0.065 m/unit, matched to the MSD median area (79.0 m²).

**0 plan(s) out of 16 are valid before correction.**

## State of the generator outputs

| | median | mean | p95 |
|---|--:|--:|--:|
| rooms overlapped per room | 1.55 | 1.53 | 2.25 |
| gap share of the envelope | 18.5% | 19.3% | 29.8% |
| of which **interior** holes | 0.0% | 0.0% | 0.0% |
| disjoint fragments of the union | 2 | 2.38 | 4 |
| cells of the implicit grid | 156 | 152 | 186 |

## Repair

Regulation `min_width = 0.50 m`.

| mode | budget | n | repaired | 95 % CI | median t | median displacement |
|---|--:|--:|--:|:--:|--:|--:|
| `legalize` alone | — | 16 | **0.0 %** | [0.0, 19.4] | 2.3 ms | — |
| `tiling=True` | 0 | 16 | **0.0 %** | [0.0, 19.4] | 0.7 ms | — |
| `tiling=True` | 4 | 16 | **6.2 %** | [1.1, 28.3] | 1.6 ms | 1.23 m (13% of the side) |
| `tiling=True` | 8 | 16 | **6.2 %** | [1.1, 28.3] | 1.8 ms | 1.23 m (13% of the side) |
| `tiling=True` | 16 | 16 | **12.5 %** | [3.5, 36.0] | 1.9 ms | 2.63 m (28% of the side) |

## What a floor on the width costs, and what it buys

| `min_width` | n | valid | **of which no room crushed** | smallest side | median displacement |
|--:|--:|--:|--:|--:|--:|
| 0.00 m | 16 | 12.5 % [3.5, 36.0] | **12.5 %** [3.5, 36.0] | 0.909 m | 28% |
| 0.25 m | 16 | 12.5 % [3.5, 36.0] | **12.5 %** [3.5, 36.0] | 0.909 m | 28% |
| 0.50 m *(nominal)* | 16 | 12.5 % [3.5, 36.0] | **12.5 %** [3.5, 36.0] | 0.909 m | 28% |
| 1.00 m | 16 | 25.0 % [10.2, 49.5] | **25.0 %** [10.2, 49.5] | 1.000 m | 43% |
| 1.80 m | 16 | 50.0 % [28.0, 72.0] | **50.0 %** [28.0, 72.0] | 1.800 m | 36% |

## Repair by program size

| rooms | n | repaired (budget 16) | median cells |
|--:|--:|--:|--:|
| 6 | 4 | 0.0 % | 116 |
| 7 | 6 | 16.7 % | 156 |
| 8 | 6 | 16.7 % | 181 |

## Repair by access-graph topology

| topology | n | repaired (budget 16) | median gap | median overlap | median fragments |
|---|--:|--:|--:|--:|--:|
| `etoile` | 16 | 12.5 % | 18.5% | 1.55 | 2 |

## Failures

{'base:invariant_viole': 16, 'pavage0:trame': 16, 'pavage4:trame': 15, 'pavage8:trame': 15, 'pavage16:trame': 62}

## Rejections at construction

none

## Against the true outline (the one the model was conditioned on)

| budget | n | valid | intact | median displacement | median t |
|--:|--:|--:|--:|--:|--:|
| 0 | 16 | 0 | 0 | — | 0.7 ms |
| 4 | 16 | 0 | 0 | — | 1.7 ms |
| 8 | 16 | 0 | 0 | — | 2.1 ms |
| 16 | 16 | 0 | 0 | — | 2.5 ms |

Arbitrated, given outline kept exactly: **9/16 certified.**

## Arbitrated by `read_boxes`, outline snapped to the grid, then legalized

Grid of 0.25 m, then 0.40 m if the first does not certify.

| plan | rooms | kept | valid | grid | room IoU median | room IoU min | time | error |
|---|--:|--:|:--:|--:|--:|--:|--:|---|
| 50962 | 6 | 6 | yes | 0.25 | 0.83 | 0.70 | 0.02 s |  |
| 11168 | 6 | 6 | yes | 0.25 | 0.84 | 0.56 | 0.09 s |  |
| 70911 | 7 | 7 | yes | 0.25 | 0.86 | 0.65 | 0.17 s |  |
| 3076 | 6 | 6 | yes | 0.25 | 0.93 | 0.54 | 0.86 s |  |
| 49529 | 8 | 8 | yes | 0.25 | 0.86 | 0.64 | 0.07 s |  |
| 38824 | 8 | 8 | yes | 0.4 | 0.78 | 0.64 | 0.45 s |  |
| 23632 | 8 | 8 | yes | 0.25 | 0.86 | 0.73 | 0.52 s |  |
| 17956 | 7 | 7 | yes | 0.25 | 0.80 | 0.71 | 0.05 s |  |
| 75447 | 6 | 6 | yes | 0.25 | 0.87 | 0.80 | 0.16 s |  |
| 50430 | 7 | 7 | yes | 0.25 | 0.89 | 0.76 | 0.10 s |  |
| 17294 | 7 | 7 | yes | 0.25 | 0.83 | 0.55 | 0.03 s |  |
| 80432 | 8 | 8 | yes | 0.4 | 0.74 | 0.54 | 0.12 s |  |
| 8244 | 7 | 7 | yes | 0.25 | 0.82 | 0.61 | 0.12 s |  |
| 64321 | 7 | 7 | yes | 0.25 | 0.86 | 0.63 | 0.03 s |  |
| 77416 | 8 | 8 | yes | 0.25 | 0.91 | 0.75 | 0.02 s |  |
| 21954 | 8 | 7 | no | — | — | — | 0.36 s | GridNotRecoverable |

**15/16 certified, 15 with every room kept; median room IoU 0.86.** Largest move of `legalize` after arbitration: 0.00 m.
