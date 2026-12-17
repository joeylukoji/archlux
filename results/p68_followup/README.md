# P68: follow-up to the reviewer's requests

| Item | Script | Output | Status |
|---|---|---|---|
| Coverage under selection with the facade-aware oracle (B4c) | `lab/p68_followup/selection_facade.py` | `selection_facade.md`, `selection_facade_raw.csv`, `selection_facade_manifest.json` | Done: 400 sources x 4 azimuths, 24 draws |
| Decision scenarios, **simulated** designers (B15) | `lab/p68_followup/scenarios.py` | `scenarios.md`, `scenarios.json` | Done: read from the measured B8 rows; no human subject |
| Failure classes of the 740 HouseDiffusion plans (B8c) | none (read from `results/b8_failures.md`) | article table 6 | Done |
| Recent generators with box reading (B14) | `lab/archlux_by_models/` | `lab/archlux_by_models/REPORT.md` section 6 | Existing lab results, reported in the article |
| archlux against DiffPlanner's published aligner (B10b) | `lab/p68_followup/published_baseline.py` | `published_baseline.md`, `published_baseline_raw.csv` | Done: 90 + 40 cases of p65, DiffPlanner commit f5ea916 (not vendored, no licence file) |
| User-test protocol and questionnaire | — | `paper/evaluation/questionnaire_concepteurs.docx` | Ready; the test has not been run |

B4c model: the reference is `FacadeFluxOracle` on four fixed windows of the 12 m x
4.5 m two-room outline (two south, two north); the model is the same oracle with
misspecified facing weights `(1.0, 0.15, 0.10)`. The analytic surrogate cannot be the
model: its affine fit to this reference has a negative slope.

| procedure | coverage [95 % CI] | TOST p | width / sd |
|---|:--:|--:|--:|
| passive, exchangeable | 89.6 % [87.7 ; 91.5] | 0.0003 | 2.97 |
| passive on selected | 79.4 % [71.5 ; 87.3] | 0.95 | 2.39 |
| selection-adjusted | 90.4 % [89.0 ; 91.8] | < 0.0001 | 2.52 |

B10b (valid under all rules; geometry only = no overlap, no gap, every room kept):

| set | method | valid [Wilson 95 %] | geometry only |
|---|---|:--:|--:|
| two_by_two | archlux | 90/90 [95.9 ; 100.0] | 90/90 |
| two_by_two | DiffPlanner aligner | 7/90 [3.8 ; 15.2] | 71/90 |
| guillotine | archlux | 39/40 [87.1 ; 99.6] | 39/40 |
| guillotine | DiffPlanner aligner | 0/40 [0.0 ; 8.8] | 14/40 |

DiffPlanner's aligner is not designed to meet minimum areas, widths or load-bearing
walls; the geometry-only column is the fair reading of what it was built for.

B14b (`diffplanner_compare.py`): DiffPlanner's three stages re-sampled on CPU with its
official weights (seed 17, `support_boundary`, first 320 RPLAN test outlines). Each raw
output goes to DiffPlanner's own `post_processing.main` (outline given, threshold 18 px)
and to archlux (arbitrated reading, `legalize(tiling=True)`). Same polygon checks on the
interior rooms; paired exact McNemar test. The raw DiffPlanner outputs are not stored here
(no licence file in its repository); `diffplanner_compare_raw.csv` holds every check.

| check (320 plans) | archlux | DiffPlanner post-processing | McNemar p |
|---|:--:|:--:|--:|
| plan returned | 310 certified, 10 refused | 320, no guarantee | — |
| every interior room kept | 309 (96.6 %) | 296 (92.5 %) | 0.024 |
| one-piece tiling | 308 (96.2 %) | 292 (91.2 %) | 0.007 |
| width ≥ 0.50 m everywhere (opening) | 310 (96.9 %) | 194 (60.6 %) | 1e-32 |
| tiling and width | 308 (96.2 %) | 177 (55.3 %) | 2e-38 |
| median deviation from the true outline | 1.74 % | 2.05 % | — |

The first run of this comparison found certified L-shaped rooms with a 0.35 m notch:
the certificate checked the width of every rectangle and every seam of a fused room,
not of the room as a whole (archlux then: width 48.8 %, tiling and width 48.4 %). Two
changes followed. `geom.width.local_width` measures a fused room's width at every point,
exactly, and `verify_exactly` and `validate_plan` use it. `read_boxes` hands every part
of a room narrower than `min_width + cell_m` to the nearest other room before snapping.
Without that handover the strengthened certificate keeps 228 of 320 plans; with it,
310. Median room IoU with the generated boxes: 0.83 with the handover, 0.84 without.
B12 (`defect_bench.py`, 60/60) and the 96 houses of B13 (`results/p67_annual/corpus.pkl`)
stay certified under the strengthened check; B6 runs with `min_width = 0` and B8 has no
fused room.
