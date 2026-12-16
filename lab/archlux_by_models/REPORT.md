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
| **Graph2Plan** (Hu et al.) | SIGGRAPH 2020 | [HanHan55/Graph2plan](https://github.com/HanHan55/Graph2plan) | in the repository (`Interface/model/model.pth`); RPLAN split as a GitHub release asset | **Third generator.** Network run on CPU on the first 320 test items of its own RPLAN split (318 of them DiffPlanner's outlines), 5 minutes. 313/320 raw outputs certified by archlux with every room kept (§6, `results/graph2plan.md`). No licence file: weights and code kept out of the repository. |
| **GSDiff** (Hu et al.) | AAAI 2025 | [SizheHu/GSDiff](https://github.com/SizheHu/GSDiff) | Google Drive | Code only: the session's network refuses Google Drive; no Hugging Face mirror found (2026-12-16). |
| **FloorPlan-Diffusion** | open-source, updated 2026 | [youssefzuaiter/FloorPlan-Diffusion](https://github.com/youssefzuaiter/FloorPlan-Diffusion) | Google Drive | Code only, same reasons. |
| House-GAN++ (Nauata et al.) | CVPR 2021 | [ennauata/houseganpp](https://github.com/ennauata/houseganpp) | in the repository (`checkpoints/pretrained.pth`, GPL-3.0, research only) | Reachable, not benchmarked: it ships 6 input graphs only (rooms *and* doors as nodes, RPLAN JSON with wall segments) and outputs 64×64 masks, so a fair run needs a door-graph builder and a mask vectorizer. Next candidate. |
| HouseDiffusion (reference) | CVPR 2023 | [aminshabani/house_diffusion](https://github.com/aminshabani/house_diffusion) | Google Drive | Already measured in `results/j8_generation.md`: about 20 % of plans certified *and* intact. |
| Floorplan-Diffusion (ICMR 2025), GreenPlanner, FloorplanMAE, the MLLM tokenization paper (arXiv 2603.11640), FloorOpt (arXiv 2612.15330) | 2025-2026 | no usable release found | — | Listed for completeness. |

DiffPlanner was the only recent model whose weights the sandbox could fetch. Once
github.com, huggingface.co, zenodo.org and export.arxiv.org were allowed, the search
for a third generator (2026-12-16) went as follows:

- **GitHub**: Graph2Plan and House-GAN++ ship their weights *inside* their
  repositories, and Graph2Plan's preprocessed RPLAN split is a release asset. Graph2Plan
  was chosen: like DiffPlanner it outputs one box per room on an RPLAN outline, so the
  same reader and the same protocols apply, plan for plan.
- **Hugging Face** (model and dataset search for `floorplan`, `floor-plan`, `rplan`,
  `housegan`, `house-diffusion`, `graph2plan`, `gsdiff`, `diffplanner`): no mirror of
  GSDiff, FloorPlan-Diffusion or HouseDiffusion. The floor-plan models found are
  Stable Diffusion fine-tunes and DDPM tutorials that draw images (no vector rooms), and
  four RPLAN fine-tunes of 4-8 B language models (`itsabdou/*-fine-tuned-rplan-*`,
  LoRA adapters with a template card, no evaluation and no downloads), too weak a
  provenance to report.
- **Zenodo**: the record search API answers 403 (Zenodo's own traffic restriction) to
  this session, so no deposit of generated plans could be searched.

The language-model fallback of PLAN 6.5 was therefore not needed.

DiffPlanner's copy of the RPLAN test set (the dataset all of these models train on) is
also used as the "model-style" input: real RPLAN plans have exactly the defects
generators reproduce (wall jogs, L-shaped living rooms, 0.3 m seams, balconies).

## 3. What was added to archlux

### Readers (`src/archlux/data/`)

| Module | Role |
|---|---|
| `plan_labels.py` | French and English room names → archlux types (`Cuisine / Salon / Séjour` → `living_kitchen`, `Dgt` → `hallway`, `Cellier`, `Porche`, `Terrasse couverte`…); reads `S 12,16 m2`; `french_house_regulation()`. |
| `plan_polygons.py` | Room polygons → plan. Straightens near-axis edges, keeps exterior spaces out of the tiling **unless the rooms enclose them** (a patio), cuts L/T rooms into rectangles fused by `RectilinearRoom`. |
| `svg_plans.py` | SVG reader: `rect`, `polygon`, `polyline`, `path` (M/L/H/V/Z), transforms, `data-unit`, labels from `data-label`, `<title>` or a `<text>` inside the shape. |
| `raster_plans.py` | Image reader in numpy/scipy only: ink masks, door bridging by ray extension of wall runs, label-seeded watershed, walls split between rooms, wall-axis grid, scale from the declared areas. |
| `raster_grid.py` | The wall-axis grid both pixel readers snap their room map onto. |
| `generated_boxes.py` | `read_boxes`: a generator's overlapping room boxes arbitrated on pixels (smallest box wins, gaps to the nearest room) into a tiling of the outline. |
| `raster_marks.py` | Marks of a builder's drawing: door leaves and swings (closed by a chord from the hinge), dimension lines, dashes, covered spaces (porch, terrace) outlined by dashes and posts. |
| `raster_typing.py` | Names an unlabelled room from what is drawn in it: counter, fixtures, garage door or car, doors to the outside, windows, shape. |
| `raster_shafts.py` | Technical ducts: a small box crossed by an X (found from the boxes the walls enclose, so a label over the X does not hide it) becomes its own `shaft` room, named `Gaine technique` when unlabelled. |
| `raster_openings.py` | Doors, garage doors and windows read from the drawing (`RasterReading.openings`: kind, the two rooms, the two ends, the hinge side), and `place_opening`, which sets each one again on the walls of the corrected plan. |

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

These were the first measurements; §7 fixes all three.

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

### Graph2Plan, generated plans (`graph2plan_bench.py`, `results/graph2plan.md`)

The third public generator. Graph2Plan's network (SIGGRAPH 2020, official weights) was
run on CPU on the first 320 items of its own RPLAN test split, in 5 minutes
(`graph2plan_sample.py`). 318 of the 320 outlines are DiffPlanner's. Its output is one
refined box per room, **before** the repository's Matlab aligner, so archlux is again
the only corrector. The protocols are DiffPlanner's, unchanged (`box_bench.py`, shared
by both benches). 320 plans, 2,169 rooms.

As for DiffPlanner, none of the 320 is valid as generated: a room overlaps 1.67 others
on median, the gap is 19.5 % of the bounding box, the union falls in 2 fragments.

| Pipeline | Certified | Every room kept | 95 % CI |
|---|--:|--:|:--:|
| Valid as generated | 0/320 | — | 0.0-1.2 % |
| Milestone-8 protocol (bounding-box outline), budget 16 | 105/320 (32.8 %) | 105/320 | 27.9-38.1 % |
| `legalize` alone against the true outline, budget 16 | 22/320 | 18/320 | — |
| `read_boxes` then `legalize`, true outline kept exactly | 235/320 (73.4 %) | — | 68.3-78.0 % |
| **`read_boxes` then `legalize`, outline snapped to the 0.25 m grid (0.40 m retry)** | **317/320** (97.3-99.7 %) | **313/320 (97.8 %)** | **95.6-98.9 %** |

- Median room IoU against the generated box (clipped to the outline): **0.82**; in one
  certified plan out of ten the worst room is below 0.51.
- 311 plans pass on the 0.25 m grid, 6 on the 0.40 m retry. The 3 refusals are
  `GridNotRecoverable`; no invalid certificate. 4 certified plans lost one room
  entirely covered by smaller boxes.
- Largest move of `legalize` after arbitration over the 320 plans: 2.55 m; median time
  0.06 s per plan, at most 1 s.
- **Not a model ranking.** Graph2Plan's network test feeds each room a coarse position
  (5×5 grid) and area level read from the ground-truth plan; DiffPlanner draws its rooms
  from the outline alone. The two rates measure how far archlux carries each model's
  raw boxes. On that question the three generators agree: about 20 % (HouseDiffusion),
  29 % (DiffPlanner) and 33 % (Graph2Plan) with the milestone-8 protocol; the two
  outline-conditioned models reach 97-98 % with every room kept once their boxes are
  arbitrated against the outline they were given (HouseDiffusion takes no outline, so
  this protocol does not apply to it).

Reproduce: the five commands at the end of `results/graph2plan.md` (clone at commit
`3e53c47`, release asset `Data.zip`, sampling, bench). Before/after figures:
`results/figures/graph2plan_*.svg`.

### Grades out of 10

| Test | Grade | Why |
|---|---|---|
| Plans drawn by Claude (SVG) | **9.5** | 4/4 certified, 3 untouched, 1 justified correction; robust up to 10 cm noise. |
| User's plan, vector transcription | **10** | Certified with no move; 11 rooms typed, including the L-shaped bedroom and hallway. |
| User's plan, read from the image | **9.5** | Certified; all 9 rooms, the porch and the covered terrace found, none extra; redrawn net areas within 3.2 % of the declared ones (median), every door and window redrawn; the porch is short (3.7 m² for 4.7: a dimension line cuts it). Labels still placed by hand (§8). |
| User's plan, read from the image without any text | **8** | Certified; garage, cellier, WC, SDB, three bedrooms, living room, porch and terrace found and named from the drawing alone; the `Dgt` is found but named a cellier. |
| Realistic builder plans drawn by Claude, read from the image | **9.9** | 10.00 clean, 9.96 after WebP compression (q50); 40/40 certified (§7). |
| Realistic builder plans, read without any text | **9.8** | 9.85 clean, 9.73 after WebP; 93 % of types right on clean images. |
| Sixty realistic plans with drafting defects: read, corrected, redrawn | **10** | 67 rooms under their legal minimum read, 0 after archlux; 982/982 doors and windows read and redrawn; 60/60 certified (§7). |
| Model outputs (RPLAN / DiffPlanner data) | **9** | 60/60 certified clean; 97 % at 5 cm noise, 90 % at 10 cm. |
| Robustness to heavy noise (≥ 20 cm) | **6** | 78 % at 20 cm, 37 % at 40 cm, with honest refusals. |
| Recent generative models (DiffPlanner, raw outputs) | **8.5** | 310/320 certified with every room kept (96.9 %, CI 94-98 %), room IoU 0.85; but the outline is snapped to 0.25 m (70.6 % on the exact outline), and the arbitration does most of the correcting. |
| Third public generator (Graph2Plan, raw outputs) | **8.5** | 313/320 certified with every room kept (97.8 %, CI 95.6-98.9 %), room IoU 0.82, no invalid certificate; same caveats as DiffPlanner (snapped outline: 73.4 % on the exact one; the arbitration does most of the correcting), and its input carries coarse ground-truth room attributes. |
| Recent generative models asked for the user's kind of plan | **3** | DiffPlanner on the user's outline: 11/16 certified, but never a garage, kitchen, hallway, cellier, porch or terrace (RPLAN has no such classes); program Jaccard 0.33-0.60 (§7). |
| Overlay of the corrected plan on the plan drawn | **10** | Footprint IoU 0.998; 362 rooms left alone sit on the drawing (IoU 0.991); 60/60 plans at 10 once the technical duct is read (§7). |
| **Overall** | **8.6** | Plain mean of the twelve grades (8.60). |

## 7. Realistic builder plans (like `plans/user_house.webp`)

**Question.** Can a model produce plans like the user's (garage, cellier, `Dgt`, WC,
porch, covered terrace, French labels with net areas), and can archlux read such a
plan from its image and rebuild it?

### The models cannot

DiffPlanner was run on 16 copies of the user's own outline (`user_house_models.py`,
`results/user_house_diffplanner.md`). It returns RPLAN's six classes only: never a
garage, kitchen, hallway, cellier, porch or terrace. The program it draws matches the
real one with a Jaccard index of 0.33-0.60; archlux certifies 11/16 after
`read_boxes`. Figures: `results/figures/user_house_vs_diffplanner_user_*.svg`. No 2025-2026
model with downloadable weights covers this kind of plan, so the plans were drawn by
Claude instead.

### Plans drawn by Claude

`housegen.py` draws eight single-storey templates after the user's house (`user`,
`rectangle`, `l_shape`, `small`, `garage_front`, `suite`, `office`, `compact`), with
every width jittered by up to 8 % and an optional mirror: 40 plans with exact room
polygons, doors and windows as ground truth.
`builder_style.py` draws them in the builder's style: grey hatched walls, green
windows and door leaves, blue door swings and dashed outlines of covered spaces with
posts, cyan sanitary fixtures kept clear of the door swings and labels, a blue kitchen
counter, red labels with the net area `S xx,xx m2` (inside the wall outlines), dimension
lines. `realistic_bench.py` renders each plan at 67 px/m (the
user's image is at 66.6), optionally compresses it to WebP, reads it with
`read_raster`, certifies it, and scores it out of 10:

| Criterion | Points |
|---|---|
| Rooms found (IoU ≥ 0.5), share of the ground truth | 3 |
| Mean IoU, from 0.5 (0 points) to 0.9 (full) | 2 |
| Types right, share of the ground truth | 2 |
| Certified valid | 2 |
| No extra region (0.5 for one) | 1 |

Two label modes: **labels given** (each name placed where the plan prints it, as an
OCR or the user would) and **no text** (archlux names the rooms from the drawing).
Reproduce with `realistic_bench.py --labels oracle|none [--webp 50]` then
`summary.py`; full table in `results/realistic.md`.

| Mode | Score /10 | Rooms found | Mean IoU | Types right | Certified | Extra |
|---|--:|--:|--:|--:|--:|--:|
| labels given, clean PNG | **10.00** | 440/440 | 0.984 | 440/440 | 40/40 | 0 |
| labels given, WebP q50 | **9.96** | 440/440 | 0.982 | 440/440 | 40/40 | 3 |
| no text, clean PNG | **9.85** | 436/440 | 0.978 | 411/440 | 40/40 | 0 |
| no text, WebP q50 | **9.73** | 432/440 | 0.966 | 402/440 | 40/40 | 3 |

The four technical ducts of the `user` plans count as rooms to find since they are read
(`raster_shafts.py`); before, they were left out of the ground truth.

The first run, before any of the changes below, scored **6.94** with labels given.

### What archlux learned to read

New modules `raster_marks.py` (marks drawn on the plan) and `raster_typing.py`
(naming a room from its drawing), used by `read_raster`:

- **Doors.** A green leaf is removed from the walls (it would be bridged across the
  hallway); the blue swing gives the hinge, and a chord from the hinge to the far
  jamb closes the door. The chord is carried past the hinge to the wall, since the
  hinge stands off the jamb by the leaf's thickness.
- **Dimension and leader lines** (walls thin everywhere) are dropped.
- **Covered spaces.** Blue or pale grey dashes, joined across their gaps, close a
  porch or a terrace against the facade; it is kept outside the tiling and named a
  porch when an outside door opens on it.
- **Room names without text:** a counter makes the living-kitchen, a bathtub the
  SDB, a single fixture the WC, a garage door or a drawn car the garage, an outside
  door the entry, three doors and no window the hallway, no window and under 7 m²
  the cellier; otherwise a bedroom, and the largest room is the living room.
- **Faint ink.** Thin strokes are anti-aliased and compressed to pale blue-grey or
  green-grey; the colour tests accept them without taking the pale rim of a blue
  swing for a grey wall or a cyan fixture.
- **Corridor fragments.** A hallway narrower than a door can be cut by the door
  bridging; the piece cut off joins the smallest labelled region beyond the cut.
- **Rooms on the wall axes.** A room stops at the axis of an exterior wall, not at
  its outer face (areas were 5 % too large), and the reading grid is 0.15 m, so two
  axes 0.19 m apart are no longer merged.
- **Doors and windows** (`raster_openings.py`). A door is its swing: hinge, leaf,
  the two rooms it joins, the side it opens to. A window is a green frame in an
  exterior wall, its two thin lines joined across the wall only, so two windows at a
  corner stay two; a long frame in a garage is the garage door. A swing whose leaf
  stops short of a wall no longer closes a phantom closet: only the side without the
  leaf is closed.
- `reconstruct.py` redraws the certified plan in the builder's style next to the
  image: walls, net areas, covered spaces with their posts, every door (hinge, leaf,
  swing) and window set again on the corrected walls, fixtures and the kitchen counter
  in the corner where the image has it.

### The user's own plan

`figures.py` reads `plans/user_house.webp` and draws
`results/figures/user_house_reconstruction.svg` (labels given) and
`user_house_reconstruction_no_text.svg` (no text). Both readings are certified valid.

| Room | Declared net | Redrawn net, labels given |
|---|--:|--:|
| Garage | 30.27 | 29.72 |
| Cellier | 4.15 | 3.59 |
| Cuisine / Salon / Séjour | 53.64 | 54.56 |
| WC | 1.92 | 1.79 |
| Dgt | 3.23 | 2.78 |
| Chambre 1 / 2 / 3 | 12.16 / 12.12 / 12.08 | 12.75 / 12.51 / 12.39 |
| SDB | 5.83 | 5.93 |
| Gaine technique (no label on the plan) | — | 0.68 |
| Porche | 4.68 | 3.73 |
| Terrasse couverte | 11.24 | 11.11 |

The redrawn net areas of the rooms are within 3.2 % of the declared ones (median;
before the axis and scale fixes, 11 %). The technical duct, crossed by an X and
without a label, is now read as its own room and redrawn with its X; the `Dgt` and the
cellier, which used to share it out, are 14 % short of their declared areas. The porch is
short because a dimension line crosses it. All 8 doors (the entry included), the garage door and the
10 windows of the image are redrawn, with the kitchen counter in the top-right corner.

Without any text, the garage (found by the car drawn in it), cellier, WC, SDB, the
three bedrooms, the living room, the porch and the terrace are found and named
correctly. The `Dgt` is found as a region but named a cellier: it has no window and
is under 7 m², and its four doors are not enough to call it a hallway.

### Sixty plans with drafting defects (`defect_bench.py`, `results/defects.md`)

Sixty plans from the eight templates, each drawn with the defects a draughtsman
makes (wall-axis areas): a bedroom drawn at 8.3 m² instead of 9, a bathroom under 3 m², a WC under
1 m², an office under 6 m², a garage under 12 m², alone or two at a time (`defects.py`
moves one wall of the room and gives the strip to its neighbours, never to a wet
room). Eight plans have no defect, to check that archlux leaves them alone. Each plan
is rendered like the user's image, read from the image, legalized with the French
minimum areas, certified and redrawn with its doors and windows. Grade out of 10:
0.3 x the reading grade, 2 x the F1 score of the doors and windows read, 3 if no room
is left under its minimum, 1 if certified, 1 x the share of openings redrawn.

| Defects injected | Plans |
|---|--:|
| bedroom too small | 31 |
| bathroom too small | 14 |
| WC too small | 7 |
| office too small | 4 |
| garage too small | 4 |
| none | 8 |

- Mean grade: **10.00 / 10**.
- Rooms under their legal minimum: 67 read from the images, 0 after archlux.
- Doors and windows: 982/982 read, 982/982 redrawn on the corrected walls.
- Certified: 60/60.

One figure per plan in `results/figures/defects/`: the image on the left, archlux's
certified correction on the right in the same style, and under them the defects
injected and every room whose area changed (for example `Chambre 3: 8.24 -> 9.00 m2
(minimum 9)`, its neighbours giving up the 0.76 m²).

### Overlay test (`overlay_bench.py`, `results/overlay.md`)

The same 60 plans, with archlux's corrected plan laid over the plan drawn (the
generator's rooms, in the same metres). A good correction leaves the drawing where it
is and moves only the rooms it must. Grade: 5 x the footprint IoU and 5 x the mean IoU
of the rooms left alone, each scaled from 0.90 (0) to 0.98 (full).

- Mean grade **10.00 / 10**; 60 plans at 10.
- Footprint IoU 0.998 on average, 0.996 at worst: no correction changes the house.
- 362 rooms left alone: mean IoU 0.991 with the room drawn.
- 202 rooms changed (the small room and the neighbours giving it a strip): mean IoU
  0.934. They still overlap the room drawn, moved by the correction alone.
- The first run scored 9.76: the 8 plans of the `user` template lost points (6.5 to
  9.6) because their technical duct (0.86 m², no label) was shared out between the
  cellier and the entrance. The generator now draws the duct as builders do, crossed
  by an X and without a door, and `raster_shafts.py` reads it as its own room (0.86 m²
  read for 0.86 drawn).

Figures in `results/figures/overlay/`: the image faded, the rooms drawn in black
dashes, the corrected rooms over them, green when left alone and orange when changed.

Problems found by this benchmark and fixed, in order: a door set across a wall corner
(diagonal leaf); fixtures inside a door swing or under a label; rooms reaching the
outer face of the exterior wall; a scale 1.6 % low (net areas measured inside the
wall outlines); two axes 0.19 m apart merged; a leaf ending near a wall closing a
phantom closet; float noise dropping partitions and splitting a room in two in the
redrawing; two touching swings read as one; a window drawn as two thin lines missed,
then two windows meeting at a corner read as one; the kitchen counter moving to
another corner. Before this work the same reading found 6 regions and called the garage a
living room.

## 8. Limitations and next steps

- **DiffPlanner**: 320 of the 12,002 test outlines, one sample each. Next: a
  comparison with DiffPlanner's own `post_processing.py`, and the exact outline
  (70.6 %) instead of the snapped one. GSDiff and FloorPlan-Diffusion need their
  weights, which are on Google Drive.
- **OCR**: Tesseract (French) read none of the 7 px labels of the image; the label
  anchors were placed by reading the picture. A raster plan needs either a larger
  scan or a vision model for the labels; without them, names come from the drawing
  (§7), which cannot tell a laundry from a bedroom when neither is furnished.
- **Raster reader**: a room without a label and without a drawn sign (an X for a
  duct) is shared out between its neighbours; a small hallway without text is named a cellier; a
  porch crossed by a dimension line is read short.
- **Redrawing**: fixtures are drawn by rule (bathtub or shower tray, basin, WC,
  counter), not traced; only the counter's corner is taken from the image. The realistic plans are drawn by Claude in one builder's style; other
  styles (black swings, hatched fills, scans) are untested.
- **Net and axis areas**: legalization works on wall-axis areas, so a bedroom
  legalized at 9 m² has about 8.5 m² net; a net-area regulation would need the wall
  thicknesses in the core.
- `min_width` is global; a per-type width (hallway 0.90 m, WC 0.80 m) would fit the
  French rules better.
