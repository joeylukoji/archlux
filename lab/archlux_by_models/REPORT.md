# archlux by models: reading, generating and correcting drawn plans

Lab branch `test/archlux_by_models`. Every number below is reproduced by

```bash
python lab/archlux_by_models/run_lab.py --rplan <DiffPlanner>/dataset/dataset_json/data_test.json --rplan-count 60
```

which writes `results/cases.json`, `results/stress.csv` and one before/after figure per
case in `results/figures/`.

## 1. Question

Can archlux take a floor plan that was *not* built for it (a 2025-2026 generative
model's output, a plan drawn by an LLM, or a French builder's brochure plan like
`plans/user_house.webp`), understand it, and return a certified correction?

## 2. Generative models surveyed (2025-2026)

| Model | Venue | Code | Weights | Status here |
|---|---|---|---|---|
| **DiffPlanner** (Wang & Pajarola) | IEEE TVCG 2025 | [shidong-wang/DiffPlanner](https://github.com/shidong-wang/DiffPlanner) | GitHub release | Code, weights and RPLAN test set downloaded; 60 RPLAN test plans imported and benchmarked. Sampling patched for CPU; all three stages run on the first 320 RPLAN test outlines (about 7 min on 4 CPUs). 310/320 raw outputs certified by archlux with every room kept (§6). |
| **GSDiff** (Hu et al.) | AAAI 2025 | [SizheHu/GSDiff](https://github.com/SizheHu/GSDiff) | Google Drive | Code only: the session's network refuses Google Drive. |
| **FloorPlan-Diffusion** | open-source, updated 2026 | [youssefzuaiter/FloorPlan-Diffusion](https://github.com/youssefzuaiter/FloorPlan-Diffusion) | Google Drive | Code only, same reason. |
| HouseDiffusion (reference) | CVPR 2023 | [aminshabani/house_diffusion](https://github.com/aminshabani/house_diffusion) | Google Drive | Already measured in `results/j8_generation.md`: about 20 % of plans certified *and* intact. |
| Floorplan-Diffusion (ICMR 2025), GreenPlanner, FloorplanMAE, the MLLM tokenization paper (arXiv 2603.11640), FloorOpt (arXiv 2612.15330) | 2025-2026 | no usable release found | — | Listed for completeness. |

DiffPlanner was the only recent model whose weights the sandbox could fetch. Its test
set (RPLAN, the dataset all of these models train on) is used as the "model-style"
input: real RPLAN plans have exactly the defects generators reproduce (wall jogs,
L-shaped living rooms, 0.3 m seams, balconies).

## 3. What was added to archlux

### Readers (`src/archlux/data/`)

| Module | Role |
|---|---|
| `plan_labels.py` | French and English room names → archlux types (`Cuisine / Salon / Séjour` → `living_kitchen`, `Dgt` → `hallway`, `Cellier`, `Porche`, `Terrasse couverte`…); reads `S 12,16 m2`; `french_house_regulation()`. |
| `plan_polygons.py` | Room polygons → plan. Straightens near-axis edges, keeps exterior spaces out of the tiling **unless the rooms enclose them** (a patio), cuts L/T rooms into rectangles fused by `RectilinearRoom`. |
| `svg_plans.py` | SVG reader: `rect`, `polygon`, `polyline`, `path` (M/L/H/V/Z), transforms, `data-unit`, labels from `data-label`, `<title>` or a `<text>` inside the shape. |
| `raster_plans.py` | Image reader in numpy/scipy only: ink masks, door bridging by ray extension of wall runs, label-seeded watershed, walls split between rooms, wall-axis grid, scale from the declared areas. Also `read_boxes`: a generator's overlapping room boxes arbitrated on pixels (smallest box wins, gaps to the nearest room) into a tiling of the outline. |

### Correctness fixes in the core, found by these inputs

1. **Widest decomposition** (`geom/rectilinear_widest.py`). The fixed cut convention
   could cut a 0.19 m sliver out of a T-shaped hallway; `min_width` then moved a
   *valid* plan by 0.39 m. The new strategy keeps the guillotine partition whose
   narrowest rectangle side or seam is the widest.
2. **Width floors of fused rooms** (`geom/rectilinear_seams.py`, `certify/validation.py`).
   `min_width` is a property of a room, not of the rectangles a decomposition cuts it
   into. A 0.55 m wall jog, or an L whose arm meets the body along 0.28 m, made sound
   RPLAN plans infeasible. Sub-rectangles and seams now keep the smaller of the floor
   and their drawn size. The proof (`certify/proof.py`) uses the same floor.
3. **Thin-strip grid repair** (`geom/grid_repair.py`, `geom/grid.py`). Two
   well-supported lines 5 cm apart left an uncovered strip that no repair could fill
   (Claude's T3 apartment). Strips thinner than the minimum width that no room owns
   are merged, **narrowest first** (0.10, 0.20, 0.40 m, then `min_width`), and only
   while the grid still fails to verify. The graduated version was measured against
   a one-shot merge at `min_width`; it raises RPLAN validity at 5 cm noise from 90.5 %
   to 96.7 %, and divides the median recovery error by 3.
4. **Enclosed exterior spaces** stay in the tiling; without this, rooms were
   stretched by 8 m to fill a patio.

No certificate logic was loosened: every "valid" below is the independent validator
of `certify/validation.py`.

## 4. Inputs

| Source | Cases | Description |
|---|---|---|
| `claude` | 4 | Plans I drew as SVG in one pass, no iteration on the drawing: T3 apartment, modern house, loft studio, patio villa (`plans/claude_*.svg`). |
| `transcription` | 1 | The user's house, transcribed by hand on wall axes from the image (`plans/user_house_transcription.svg`). |
| `raster` | 1 | The user's image itself (`plans/user_house.webp`) read by `read_raster`, with the 11 labels placed by visual reading (`plans/user_house_labels.json`; OCR could not read 7 px text). |
| `rplan` | 60 | RPLAN test plans from the DiffPlanner release, random sample (seed 17), scaled to a 79 m² median. |

## 5. Scoring (out of 10)

| Criterion | Points |
|---|---|
| Every room typed (0.5 if ≥ 80 %) | 1 |
| Median error on declared areas ≤ 25 % (0.5 if ≤ 50 %; full if none declared) | 1 |
| Certified valid | 4 |
| Largest move ≤ 0.10 m / ≤ 0.30 m / ≤ 0.60 m / more | 2 / 1.5 / 1 / 0.5 |
| Intact: every room kept, ≥ half its area, free rectangles ≥ `min_width` | 1 |
| Time < 10 s (0.5 if < 60 s) | 1 |

## 6. Results

### Clean inputs

| Case | Rooms | Valid | Largest move | Score |
|---|---|---|---|---|
| claude_modern_house | 14 | yes | 0.00 m | **10** |
| claude_patio_villa | 11 | yes | 0.00 m | **10** |
| claude_t3_apartment | 10 | yes | 0.05 m | **10** |
| claude_loft_studio | 7 | yes | 0.63 m | **8.5** |
| user_house_transcription | 11 | yes | 0.00 m | **10** |
| user_house_raster | 10 | yes | 0.00 m | **9** |
| RPLAN (60 plans) | 5-8 | 60/60 | 0.00 m | **10** (all 60) |

**Average over the 66 cases: 9.96 / 10.**

- The loft loses points because I drew a bathroom below the regulatory minimum area;
  archlux enlarged it by 0.63 m. That is the correction working, but the score
  counts the move.
- The raster reading loses one point: an unlabelled 3.1 m² region (part of the
  hallway) stays untyped.

**Raster reading of the user's plan.** Scale estimated at 65.9 px/m (≈ 67.7 from the
dimensions on the plan). The areas read are about 1.25× the declared ones for every
well-read room (Garage 38.6/30.3, Chambre 1 15.3/12.2, Chambre 3 15.4/12.1, SDB
7.3/5.8). That is the convention, not an error: archlux tiles to wall axes, while the
plan states net floor areas. The real reading errors:

- the WC absorbed part of the hallway (5.2 m² for 1.9 m²);
- the `Dgt` is too small (1.35 m² for 3.2 m²);
- the porch and the covered terrace are open on two sides, so they are read as
  outside.

### Stress test (correction of corrupted plans)

Each room edge moves by Gaussian noise of σ; 10 seeds per case and σ. *Valid* is the
certified share; *recovery* is the median largest distance between the corrected
plan and the clean original.

| Source | σ = 0.05 m | 0.10 m | 0.20 m | 0.40 m |
|---|---|---|---|---|
| claude | 100 % | 100 % | 95 % | 48 % |
| transcription | 100 % | 100 % | 60 % | 0 % |
| raster | 100 % | 100 % | 70 % | 10 % |
| rplan (600 runs per σ) | 96.7 % | 90.2 % | 78.0 % | 37.0 % |
| median recovery, rplan | 0.07 m | 0.15 m | 0.26 m | 0.53 m |
| median time | < 0.02 s | < 0.02 s | < 0.02 s | < 0.01 s |

Failures are refusals (`GridNotRecoverable`, `Infeasible`, or an
`InvariantViolation` raised by the safety net), never an invalid certificate. At
σ = 0.40 m an edge moves by up to a metre: the plan no longer has a recoverable grid,
and refusing is the correct answer.

### DiffPlanner, generated plans (`diffplanner_bench.py`, `results/diffplanner.md`)

The three stages of DiffPlanner (NodeDiff → AdjacencyDiff → PartitioningDiff) were
run on CPU on the first 320 outlines of the RPLAN test set (the size of each
HouseDiffusion set of milestone 8), batches of 64, about 7 minutes in all. Its output
is one box per room, **before** the repository's own `post_processing.py` aligner, so
archlux is the only corrector. 320 plans, 2,139 rooms.

The raw boxes are far from a plan: none of the 320 is valid as generated; a room
overlaps 1.7 others on median, and the gap is 18 % of the bounding box.

| Pipeline | Certified | Every room kept | 95 % CI (kept) |
|---|--:|--:|:--:|
| Milestone-8 protocol (outline = bounding box of the rooms, as for HouseDiffusion), budget 16 | 94/320 (29.4 %) | 94/320 | 24.7-34.6 % |
| `legalize` alone against the true outline, budget 16 | 29/320 | 18/320 | — |
| `read_boxes` then `legalize`, true outline kept exactly | 226/320 (70.6 %) | — | — |
| **`read_boxes` then `legalize`, outline snapped to the 0.25 m grid (0.40 m retry)** | **313/320** | **310/320 (96.9 %)** | **94.3-98.3 %** |

- On certified plans the median room IoU against the generated box (clipped to the
  outline) is **0.85**. In one plan out of ten, the worst room is below 0.47: the
  layout the model drew is kept, but crowded rooms lose a real share of their box
  to their neighbours.
- 306 plans pass on the 0.25 m grid, 7 more on the 0.40 m retry. The 7 refusals are
  5 `GridNotRecoverable` and 2 `Infeasible`; no invalid certificate.
- 3 certified plans lost a room entirely covered by smaller boxes.
- After arbitration `legalize` usually moves nothing; its largest move over the 320
  plans is 3.15 m.
- The milestone-8 protocol is unfair to a boundary-conditioned model: most of its
  "gap" is the difference between an L-shaped outline and its bounding box. Even so,
  DiffPlanner reaches 29.4 % there, against about 20 % for HouseDiffusion.
- The outlines carry jogs of a wall thickness (6 to 30 cm) that no room follows,
  hence the snapped outline. Kept exactly, the rate drops to 70.6 %.
- Balconies are set aside as exterior spaces, as for every other reader.

Reproduce with `python lab/archlux_by_models/diffplanner_bench.py <DiffPlanner>/output/output_json/b.json`
after the three sampling commands of DiffPlanner's README (`--num_samples 320
--batch_size 64`). Before/after figures: `results/figures/diffplanner_*.svg`.

### Grades out of 10

| Test | Grade | Why |
|---|---|---|
| Plans drawn by Claude (SVG) | **9.5** | 4/4 certified, 3 untouched, 1 justified correction; robust up to 10 cm noise. |
| User's plan, vector transcription | **10** | Certified with no move; 11 rooms typed, including the L-shaped bedroom and hallway. |
| User's plan, read from the image | **7** | Certified and fast (1.2 s), right scale, 9/10 rooms named; WC/hallway split wrong, porch and terrace missed, labels placed by hand. |
| Model outputs (RPLAN / DiffPlanner data) | **9** | 60/60 certified clean; 97 % at 5 cm noise, 90 % at 10 cm. |
| Robustness to heavy noise (≥ 20 cm) | **6** | 78 % at 20 cm, 37 % at 40 cm, with honest refusals. |
| Recent generative models (DiffPlanner, raw outputs) | **8.5** | 310/320 certified with every room kept (96.9 %, CI 94-98 %), room IoU 0.85; but one model only, the outline is snapped to 0.25 m (70.6 % on the exact outline), and the arbitration does most of the correcting. |
| **Overall** | **8.3** | Plain mean of the six grades. |

## 7. Limitations and next steps

- **DiffPlanner**: 320 of the 12,002 test outlines, one sample each. Next: a
  comparison with DiffPlanner's own `post_processing.py`, and the exact outline
  (70.6 %) instead of the snapped one. GSDiff and FloorPlan-Diffusion need their
  weights, which are on Google Drive.
- **OCR**: Tesseract (French) read none of the 7 px labels of the image; the label
  anchors were placed by reading the picture. A raster plan needs either a larger
  scan or a vision model for the labels.
- **Raster reader**: rooms that are open on two sides (porch, terrace) are lost, and a
  door-less WC can merge with the hallway. Doors drawn as arcs are ignored, not used
  as evidence.
- **Net and axis areas**: the declared-area criterion compares net areas with
  wall-axis areas; a wall-thickness correction would remove the systematic 25 %.
- `min_width` is global; a per-type width (hallway 0.90 m, WC 0.80 m) would fit the
  French rules better.
