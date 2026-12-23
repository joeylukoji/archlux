# Journal des modifications

Format [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versionnement semantique.

> Regle propre au projet : tout changement de comportement de l'oracle (`lmo`) ou du
> certificat (`certify`) est une **version majeure**. Un certificat produit en `1.2.0`
> doit rester reproductible en `1.2.x`.

## [Non publie]

### Added — exact proofs for minimum areas and rectilinear outlines

- `certify.farkas.verify_infeasibility` accepts tangents of the minimum areas (`AreaTangent`), each rebuilt exactly from the regulation. `lmo.area_certificate` searches for them when the multipliers of the rows prove nothing. On 1,200 noisy plans, the 138 infeasible verdicts all verify, against 62 before. `Infeasible.area_tangents` carries them and `origins` names the rooms (`surface <id>`).
- `certify.proof.rational_tiling` and `validate_plan` compute the areas exactly on any outline with horizontal and vertical edges (`certify._outline`), not only on rectangles. Tolerances and verdicts are unchanged; GEOS is kept for oblique edges.

### Fixed — auxiliary problem of the Farkas certificate

- The cuts were added twice, once hard and once relaxed, so the auxiliary problem did not relax them as documented. They are now added once, relaxed (`lmo.solver.phase_one`).

### Added — physical validation in the paper draft (§7.8)

- `paper/draft/PAPER.template.md`: §7.8 "Physical validation", abstract, contributions, §8 and §9 updated with the 6.2 Radiance results; `PAPER.md` re-rendered. Five 6.2 claims in `bench._reconcile_phase6` (`_p62_optimisation`, `_p62_ranking`), recomputed from `results/p62_radiance/`, all `consistent`.
- `paper/OUTLINE.fr.md` and `paper/related_work/RELATED_WORK.md` no longer say the Radiance pipeline is postponed.

### Added — physical validation against Radiance (PLAN.md 6.2, point in time)

- `lab/p62_radiance/` (research scripts, outside CI, like the rest of `lab/`) and `results/p62_radiance/` (raw traces, tables, `summary.md`, own `SHA256SUMS`): 755 Radiance 6.1a traces through `RadianceReference`. `prepare` and every table are regenerated bit for bit from the branch's code; only `measure` needs the binaries. `tests/test_experiments_p62.py` checks the checksums and rebuilds every table from the raw runs.
- Frank-Wolfe gain measured by Radiance on 48 plans (CIE overcast): +2.93 % with the oracle as objective, +1.89 % to +2.05 % with the surrogates, p < 1e-6 for each; the oracle beats each surrogate on paired plans, the surrogates do not differ (the `04061bb` gradient fix brings no physical gain).
- Ranking of different plans: rho ~ 0 under the overcast sky, negative under sun (seasonal lit-fraction proxy -0.36 [-0.56, -0.08]); traced to the oracle's orientation sectors peaking 85-180° away from Radiance's preferred azimuth. Reference convergence: median 43 % gap against finer settings.
- The finite-difference gradient runs v1 and v2 are summarised (their raw files were lost). `PLAN.md` 6.2, `docs/limitations*.md`, `docs/data/ground-truth.md` updated; annual sDA/ASE and Honeybee remain to do.

### Fixed — review of the phase-6 reconciliation and of the draft

- `bench._reconcile_phase6._agree` now requires the printed numbers in the order of the recomputed text: two values swapped (a model's rho given to another) were marked `consistent`. The 6.5 printed cost is reworded to that order (`within 1 mm on 29/39`); every other verdict is unchanged.
- `bench._reconcile_paper._ablations` no longer divides by zero when no predicted gain is positive.
- `bench.paper_draft.hand_typed_numbers` also refuses counts typed by hand (`39/40`); the template has none.
- `bench.repro.record` writes file paths with `/` on every platform: a manifest written on Windows had `\` paths (`tests/unit/test_bench_active_study.py` failed there).
- The lab's generators (`defect_bench`, `overlay_bench`, `realistic_bench`, `reconstruct`, `run_lab`) end their JSON and SVG files with a newline, and the committed files are fixed, so the `end-of-file-fixer` hook of the CI's quality job passes; `paper/references.bib` loses its trailing blank line.

### Changed — refactor of the reconciliation

- Review of 6.2: the Radiance scripts move from `experiments/p62_radiance/` to `lab/p62_radiance/`. Like the rest of `lab/`, they drive external tools and stay outside the 50-line rule of `experiments/` and outside the `mypy` gate, where they had 91 errors. `results/p62_radiance/summary.md` names the new path and its checksum is updated; `prepare` ends `plans.json` with a newline (the `end-of-file-fixer` hook added it), and `SHA256SUMS` follows. `_p62_ranking` is split into `_seasonal` and `_convergence` (it was above CC 10), and the 6.2 claims pass `source` and `unit` by name (`mypy` refused the `**dict` unpacking). No 6.2 number changes.
- `_agree` and `_claim` move to `bench._reconcile_base`, so the paper claims no longer import from the phase-6 module. `_claim` takes typed keywords and an explicit `verdict` for `ambiguous` and `cannot_verify` claims, which were built positionally; `_valid` uses `_where`. No claim, verdict or rendered number changes.

### Added — paper draft rendered from the raw rows (outline item 10)

- `paper/draft/PAPER.md`, rendered from `paper/draft/PAPER.template.md` by `experiments/paper_draft.py` (now part of `make reconcile`): the nine sections of the outline in English, every number a `{{claim:...}}` or `{{table:...}}` placeholder filled with the value `bench.reconcile` recomputes from the raw rows. `bench.paper_draft.render` refuses an unknown claim and a claim without raw rows; `hand_typed_numbers` and `tests/unit/test_paper_draft.py` refuse a template that types a decimal or a percentage outside placeholders and code spans, and a committed draft that differs from a fresh render.
- `PLAN.md` §9.1 decided by the authors: the full article under the retained title, daylight presented with its measured limits.
- Not done: the reviewer-grid pass and an outside reader.

### Added — per-room surrogate against trivial baselines, measured (PLAN.md 6.3)

- `data.sd_rooms` (Swiss Dwellings geometry per room, without the MSD join), `light.room_features` and `light.room_model` (per-room descriptors with openings, perceptron, site-bootstrap ensemble), `bench.p63_study`, `bench.p63_report`, `experiments/p63_baselines.py`.
- `results/p63_baselines.{md,_raw.csv,_manifest.json}` on Swiss Dwellings v3.0.0 (`python experiments/p63_baselines.py donnees/swiss-dwellings-v3.0.0.zip results`, 3 min, byte-identical on a rerun). 12,024 test rooms on 48 held-out sites: Spearman ρ +0.711 [+0.645 ; +0.766] (perceptron with openings), +0.763 (ensemble), against +0.526 [+0.480 ; +0.575] for floor area alone. The preregistered criterion is **met**; deviations are listed in the results file. Daylight mode does not become "experimental".
- `docs/limitations(.fr).md`, `docs/data/swiss-dwellings.md` (file checksums), `paper/ARTIFACT.md`, `paper/OUTLINE.fr.md`: the result and how to rerun it.
### Added — `make paper` covers phase 6 and the lab (outline item 7)

- `make paper` now runs, after `make reproduce`: `make lab` (new target: the lab's defect and overlay benches on the 60 plans drawn in the repository, then its summary; needs Node and Playwright, skipped with a message otherwise, as in the Docker image), 6.1, 6.5, 6.6, and `make reconcile` again. Optional `SD=`, `G2P=`, `DP=` add 6.3 and the Graph2Plan and DiffPlanner benches. About 30 min on 4 cores (sum of measured steps). 6.1, 6.6 and the lab reproduce their committed files byte for byte.
- `bench.reconcile` also recomputes the phase-6 figures from their raw rows (`bench._reconcile_phase6`): 6.1, 6.4, 6.5, 6.6 and Graph2Plan's validity and repair rate, all consistent; Graph2Plan's arbitrated 317/320 has no raw row and stays `cannot_verify`.
- `paper/ARTIFACT.md`, `REPRODUCING.md`: the new `make paper`, its inputs and runtime.

### Added — repair baselines and ablations, measured (PLAN.md 6.5)

- `results/p65_repair_baselines.{md,_raw.csv,_manifest.json}` (`python experiments/p65_repair_baselines.py results 90 40 5`, 8 min on 4 cores), run after the MILP area-slack fix (56e2b85). Guillotine plans of 4 to 8 rooms: valid 39/40 (archlux), 27/40 (grid snapping), 40/40 (MILP); the fixed relative order costs +0.200 m of L1 displacement [0.072 ; 0.359] (+6.7 %) on the 39 shared cases, archlux within 1 mm of the MILP on 29/39. 2 x 2 plans: 90/90 for every method, archlux at the MILP optimum on all. Without tiling: 37/90 and 0/40.
- `docs/formulas/repair-baselines(.fr).md`: "Measured (6.5)" section; the page is in the site navigation and the formula catalogue.
- `paper/OUTLINE.fr.md`: "État (6.5)" note in the legalisation row.

### Fixed — stale ablation results: the bootstrap-ensemble pass is reproducible again

- Cause of the "known limit" found while timing `make paper`: not nondeterminism (two runs of `experiments/ablations.py` at the same commit are byte-identical), but stale files. Commit 04061bb ("Make the DenseSurrogate gradient trustworthy") changed `DenseSurrogate.fit` on purpose (frozen translation-dependent descriptors, weight decay, cosine step) and regenerated the gradient benches, but not `results/ablations*`; the commit before it reproduces the committed files byte for byte. The change was intended, so the files are regenerated rather than the training reverted.
- `results/ablations_ensemble_raw.csv`, `ablations.md` and `ablations_manifest.json` regenerated (`python experiments/ablations.py results 90 3`). Ensemble `q_hat` 2.028 → 7.280; `fw_ensemble`: median displacement 0.761 → 0.638 m, surrogate gain +0.7 → +0.3 %, reference gain +0.4 → +0.2 %, predicted gain contradicted 9.7 → 19.3 %, valid and confirmed 82.2 → 63.3 %; `fw_ensemble_no_penalty`: +0.9 → +1.2 %, +0.5 → +0.4 %, 16.7 → 22.2 %, 83.3 → 77.8 %. `ablations_raw.csv` and every other row (`fw_surrogate` +1.6 %, +0.7 %, 7.9 %) are unchanged; the paper cites none of the changed rows and `results/RECONCILIATION.md` does not depend on them.
- `bench.ablation_study.calibrated_ensemble`: the second pass's ensemble and its `q_hat`, so that `tests/unit/test_bench_studies.py` checks it against `results/ablations_manifest.json` (a change to the surrogate's training without a rerun now fails the tests) and that two runs give the same `q_hat`.
- `paper/ARTIFACT.md`: the known limit is replaced by its explanation.
- Same cause, same fix for `results/j7_sd_groups*` (B7 breakdown against the closed form, `python experiments/j7_sd_groups.py results 400`), also stale since 04061bb (the commit before it reproduces the committed files byte for byte): plan-level MAE of `dense` 0.838 → 1.890, of `ensemble` 0.783 → 1.908 (score units, all 800 test cases); `analytic_affine` and the room-level rows are unchanged. No document cites these numbers.
- Not yet checked: `results/j5_rooms*` also trains a bootstrap ensemble of `DenseSurrogate` and was last written before 04061bb, so its ensemble part (section 2, and the figures quoted from it in `docs/concepts/conformal-prediction.md`) is probably stale too; its per-room raw rows (`j5_rooms_raw.csv`) reproduce byte for byte. A full rerun (`python experiments/j5_rooms.py results 400 5`) takes over 30 minutes and was not completed here.

### Added — preregistration 6.6 run: active and random acquisition are equivalent

- `experiments/p66_active.py` and `archlux.bench.active_study`: the 959 paired campaigns of `docs/preregistration/6.6-active-learning.md`, campaign k on `derive(17, "6.6/<k>")` for both strategies (fresh seeds, not B5's `campaign/<k>`), paired bootstrap, Wilcoxon, TOST at ±0.528, verdict from the success criterion; `results/p66_active.md`, `_raw.csv`, `_manifest.json`.
- Result: mean `width_random − width_active` +0.026, 95 % [−0.275, +0.327], active narrower in 464/959, Wilcoxon p = 0.80, TOST p = 0.0006: **equivalent**, the hypothesis is not confirmed. No deviation from the protocol. Reported in `docs/formulas/active-learning.md` (+ `.fr.md`) and `paper/OUTLINE.fr.md` §3.

### Added — conformal coverage under selection (PLAN.md 6.4, `paper/OUTLINE.fr.md` §3 #5; certificate change: next major version)

- `uq.weighted`: weighted split conformal (Tibshirani et al. 2019) for plans kept by a randomized rule, the split-conformal case of feedback covariate shift (Fannjiang et al. 2022): `weighted_conformal_quantile`, `SoftSelection` (keep probability `min(1, exp(sharpness (y_hat - t) / s))`, all `> 0`), `WeightedCalibration` / `fit_weighted` (validated at construction, fingerprint covers the weights), `bound_weighted`, `effective_sample_size`. The covariate is the start plan and the score is taken at the frozen policy's output; the module docstring states when the coverage holds and when it does not.
- `solve.selection.select_randomized`: the seeded coins of the keep, through the `Surrogate` protocol only; the probability function is injected (`solve` imports no `uq`).
- New regime `"selection_adjusted"` on `PerformanceBound` (`coverage_guaranteed` true), in `REGIMES`, the JSON schema v2 and the report (banner and the assumptions). Only `bound_weighted` issues it: `uq.conformal.bound` and `ConformalCalibrator.bound` refuse it. The three earlier regimes are unchanged.
- `certify.bound.SelectionCalibration`, `calibrate_selection`, `bound_selection_adjusted` (`None`, i.e. `NOT EVALUABLE`, for an infinite weighted quantile or a bad sigma); `legalize(..., calibration=SelectionCalibration)` with the same policy-settings check as `PolicyCalibration`.
- `bench.selection_adjusted` and `experiments/p64_selection.py` (preregistration 6.4, `make reproduce`): 24 draws × 400 plans × 4 azimuths, `SplitFluxOracle` (Radiance 6.2 postponed). Exchangeable 88.9 % [86.5 ; 91.3] (TOST p = 0.011), selected 91.2 % [88.9 ; 93.5] (TOST p = 0.009), naive calibration on the same kept plans 72.3 %; width 1.60 target sd: the success criterion (< 1) is **not met** (`results/p64_selection.md`, deviations listed there).
- `docs/concepts/conformal-prediction.md` (and `.fr.md`): the four regimes and the selection-adjusted procedure.

### Added — per-room surrogate and explicit scalarisation (PLAN.md 6.1)

- `light.protocol.PerRoomGradientSurrogate` (`gradient_rooms`, the per-room Jacobian) and `room_jacobian`, its default adapter: finite differences of `evaluate_rooms` when a per-room surrogate has no `gradient_rooms`, so existing implementations keep working. `AnalyticSurrogate` and `SplitFluxOracle` return their exact block-diagonal Jacobian (`separable_room_jacobian`).
- `light.scalarisation` (`Scalarisation`, `scalarise`, `room_intensities`) and `Daylight(..., scalarisation=...)`, also `archlux.light.Scalarisation`: Frank-Wolfe maximises an explicit scalar of the room intensities, `"area_mean"` (area-weighted mean), `"soft_min"` (log-sum-exp smooth minimum) or `"share_above"` (sigmoid-smoothed share above a threshold). `types.ScalarisationKind`, `types.SCALARISATIONS`. Formulas: `docs/formulas/scalarisation.md`.
- `validation.validate_scalarisation`, called by `legalize`: refuses an unknown name, a non-positive temperature, `share_above` without a threshold, a surrogate without `evaluate_rooms` and a conformal margin mixed with a scalarisation (`InvalidInput`, field `scalarisation`, with the fix).
- `bench.stats.mcnemar_exact` and `bench.stats.holm_adjusted`.
- `experiments/p61_inputs.py` (the 148 published J8 HouseDiffusion sheets rebuilt into `results/p61_inputs.json`) and `experiments/p61_per_room.py` (`bench.per_room_study`, `bench.per_room_report`), following the frozen preregistration (40 plans x 8 azimuths): `results/p61_per_room.md`. Saturated variants (a room on `min_width` 0.90 m): plan-level 59.4 %, `area_mean` 59.4 %, `soft_min` 14.4 % (Holm p = 4e-32), `share_above` 41.9 % (Holm p = 6e-6); none reaches zero, so the success criterion is not met. `RoomAffineSurrogate.gradient_rooms`.

### Added — phase-6 preregistrations frozen (PLAN.md 6.0, `paper/OUTLINE.fr.md` §3 #1)

- `docs/preregistration/` 6.1, 6.3, 6.4 and 6.6 frozen on 2026-12-16, before any run: every template field filled, the scripts and results files each experiment will write (`experiments/p61_per_room.py`, `p63_baselines.py`, `p64_selection.py`, `p66_active.py` → `results/p6x_*.md`, `_raw.csv`, `_manifest.json`), the `SplitFluxOracle` as reference oracle until the Radiance pipeline (6.2) exists.
- `experiments/prereg_power.py`: the sample sizes from `bench.stats.power`, with effects and spreads taken from published results (B9, B7b, `j5_selection`, B5): 40 plans × 8 azimuths (6.1), at least 11,919 test rooms (6.3), 24 calibration draws (6.4), 959 paired campaigns (6.6).
- `tests/test_experiments_prereg.py`: each frozen file quotes the line the script prints, and fills every template field.

### Added — reproducibility artifact (paper outline item 9)

- `.zenodo.json`: Zenodo metadata for archiving GitHub releases (English title, software, creators, Apache-2.0, keywords, related identifiers). No DOI and no ORCID iD are invented; the account steps are listed in `paper/ARTIFACT.md`.
- `CITATION.cff`: the article (*Geometric legalization of generated floor plans…*) is the `preferred-citation`, of type `article`.
- `requirements-lock.txt`: exact versions of `archlux[dev,docs]` and their dependencies (CPython 3.13, Linux x86_64). The `Dockerfile` installs it on `python:3.13-slim`, installs `make` (absent from the slim image, so `CMD ["make", "check-results"]` could not run), and documents `docker run --rm archlux make paper`.
- `paper/ARTIFACT.md` and an "Artifact available" section in `REPRODUCING.md`: what is archived, how to rerun `make paper`, its runtime, how to obtain the restricted corpora (Swiss Dwellings, MSD, HouseDiffusion and DiffPlanner outputs).
- `.github/workflows/docs.yml`: the deploy job runs on `main` only, so a manual run on another branch builds the site without publishing it.
- Known limit found while timing `make paper` (439 s on four cores): a rerun at this commit reproduces `results/RECONCILIATION.md` and every synthetic raw file byte for byte, except the bootstrap-ensemble pass of the ablations (`ablations_ensemble_raw.csv`, `q_hat` and `fw_ensemble*` rows), which the paper does not cite; recorded in `paper/ARTIFACT.md`. (Since explained: the files were stale, see "stale ablation results" above.)

### Added — systematic bibliography of the paper (OUTLINE item 8)

- `paper/references.bib`: 70 entries (circuit legalization, floor-plan generators and datasets, layout optimization, daylight metrics and surrogates, Frank-Wolfe, Farkas and exact LP, conformal prediction under selection, intervals and tests), each checked against the arXiv API or a publisher or catalogue record; fields that could not be checked are omitted and flagged `unverified field: ...`.
- `paper/related_work/RELATED_WORK.md`: English draft of section 2, one paragraph per topic and a comparison table (exact certificate, daylight, validity under selection).
- `paper/related_work/PROTOCOL.md`: sources, queries with hit counts, inclusion and exclusion criteria, flow counts and the list of unverified fields.
- `tests/test_bibliography.py`: every `[@key]` of the draft resolves in the bibliography, every entry is cited, keys are unique.

### Added — third public generator in the lab (Graph2Plan)

- `lab/archlux_by_models/graph2plan_bench.py`: Graph2Plan (SIGGRAPH 2020, official weights) benchmarked on the raw boxes of its network, before its Matlab aligner, on the first 320 RPLAN test items: 0/320 valid as generated, 317/320 certified and 313/320 with every room kept (97.8 %, Wilson 95 % CI 95.6-98.9 %), median room IoU 0.82; 32.8 % [27.9, 38.1] with the milestone-8 protocol (`results/graph2plan.md`, `results/graph2plan_raw.csv`). `graph2plan_sample.py` samples the network on CPU from a clone given on the command line; Graph2Plan has no licence, so neither its code nor its weights are in the repository.
- `lab/archlux_by_models/box_bench.py`: the box-generator protocols, shared by the DiffPlanner and Graph2Plan benches (DiffPlanner's outputs unchanged, timings aside). `REPORT.md` §2 records the search for a third generator (GitHub, Hugging Face, Zenodo) and House-GAN++ as the next reachable candidate.

### Added — readers for raster plans and generated boxes

- `data.raster_plans.read_raster`: a builder's plan read from an image with `numpy`/`scipy` only (walls, doors, label-seeded rooms, wall-axis grid, scale from the declared areas), with `raster_marks` (door leaves and swings, dimension lines, dashed porches), `raster_typing` (an unlabelled room named from what it holds), `raster_shafts` (a box crossed by an X is a technical duct) and `raster_openings` (doors and windows read, then set again on the corrected walls by `place_opening`).
- `data.generated_boxes.read_boxes`: a generator's overlapping room boxes (HouseDiffusion, DiffPlanner) arbitrated on pixels into a tiling of the outline. Both pixel readers snap onto the grid of `data.raster_grid`.

### Added — readers for drawn plans: French labels, room polygons, SVG

- `data.plan_labels`: French and English room names to archlux types (`Cuisine / Salon / Séjour`, `Dgt`, `Cellier`, `Terrasse couverte`…), declared areas (`S 12,16 m2`), `french_house_regulation()`.
- `data.plan_polygons.assemble_drawn_plan`: room polygons to a `DrawnPlan` (plan, context, fused rooms for `legalize(..., merges=)`); exterior spaces stay out of the tiling unless the rooms enclose them (a patio).
- `data.svg_plans.read_svg` / `read_svg_text`: `rect`, `polygon`, `polyline` and M/L/H/V/Z paths, transforms, `data-unit`, labels from `data-label`, `<title>` or an inner `<text>`; curves are refused.

### Fixed — fused rectilinear rooms and recovered grids (certificate change: next major version)

Found by reading drawn plans (`lab/archlux_by_models`). The validator and the proof now accept plans they wrongly refused; per the project rule, this changes `certify` and belongs to the next major version.

- `geom.rectilinear.decompose(..., strategy="widest")` (new `geom/rectilinear_widest.py`): keeps the guillotine partition whose narrowest rectangle side or seam is the widest, so a T-shaped hallway is no longer cut into a 0.19 m sliver that `min_width` then widens on a valid plan. `"convention"` stays the default.
- `min_width` is a property of a room, not of the rectangles a decomposition cuts it into (new `geom/rectilinear_seams.py`, `seam_floor`, `member_bounds`): a rectangle of a fused room keeps as floor the smaller of `min_width` and its drawn side, a seam the smaller of `min_width` and its drawn length. `certify.validation` no longer checks the width of a fused room's rectangles; `certify.proof` uses the same seam floor.
- `geom.grid.deduce_grid`: when the grid fails to verify, strips thinner than `min_width` that no room owns are merged, narrowest first (0.10, 0.20, 0.40 m, then `min_width`), and only while the grid still fails (`grid_repair._merge_thin_strips`).

### Changed — every synthetic experiment script under 50 lines (tech-debt D3, synthetic half)

- The nine synthetic scripts over the `ARCHITECTURE.md` §11 limit move their code into `archlux.bench`, outputs byte-identical (`scripts/results.py --check`; a run before and after for `ablations.py`, `j5_rooms.py` and `j7_sd_groups.py`). Correction: for those three scripts, "byte-identical" compared the run before the move with the run after it, not with the committed `results/` files, which were already stale since 04061bb (see "stale ablation results" above):
  - `bench.validity` (`validity_rows`, `repair_check`) for `j2_validity.py`;
  - `bench.orientation` (`quad_plan`, `orientation_sweep`, `harmonic_summary`) for `j3_orientation.py`;
  - `bench.gradient_reliability` for `j4_reliability.py`;
  - `bench.coverage` (`coverage_rows`, `prediction_columns`, `selected_vectors`) for `j5_coverage.py`;
  - `bench.active_campaign.campaign_width` for `j6_active.py`;
  - `bench.ablation_study.run_ablation_study` and `bench.rooms_study.run_rooms_study` for `ablations.py` and `j5_rooms.py`;
  - `bench.breakdown_study.run_closed_form_breakdown` for `j7_sd_groups.py` (the B7 breakdown against the closed form).
- `data.synthetic.b1_context` takes `orientation` and `min_areas` keywords (defaults unchanged), which replace two copies of it in `ablations.py` and `j6_ifc.py`.
- New ratchet `tests/test_experiment_size.py`: it names the 10 corpus scripts still over the limit (`j7_*`, `j8_*`, `j9_*`, which must be checked against data not in this repository) and fails on any new one.

### Changed — `mypy` covers the experiment scripts (tech-debt D5 paid off)

- The 79 `mypy` errors of `experiments/` (17 scripts) are fixed with type-only changes: annotations, `MSDApartment`/`Surrogate`/`GradientReport` in place of `object`, explicit keyword arguments in place of untyped `**kwargs` dicts, renamed loop variables that were reused with two types, and asserts that `legalize` returned a certificate. No output changes: `scripts/results.py --check` reproduces every figure.
- `bench.breakdown.breakdown`, `bench.breakdown.write_breakdown_rows` and `bench.ensemble.fit_dense_ensemble` now declare that they accept a numpy array where they took `Sequence[float]` (they already did at run time).
- CI's type step is `mypy src/ examples/ experiments/`.

### Changed — no module over 400 code lines (tech-debt D1 paid off)

- The six modules over the limit are split, behaviour and import paths unchanged: each public module re-exports what moved (explicit `name as name`), so `from archlux.certify.validation import ConstraintSpec`, `archlux.data.loaders._grid` and every monkeypatch target (`archlux.api.verify_exactly`, `archlux.solve.frank_wolfe.solve`, …) still resolve where they did.
  - `certify/validation.py` (799 → 374 code lines) + `_validation_model.py` (specs, results, report) + `_validation_structure.py` (wall, opening and budget checks);
  - `bench/reconcile.py` (633 → 117) + `_reconcile_base.py`, `_reconcile_synthetic.py` (B1–B5), `_reconcile_corpus.py` (B6–B9, synthesis); `results/RECONCILIATION.md` regenerates byte for byte;
  - `data/loaders.py` (577 → 381) + `_msd_model.py`, `_msd_geometry.py`, `_sd_labels.py`;
  - `solve/frank_wolfe.py` (526 → 335) + `_fw_steps.py`, `_fw_checks.py` (every caller of `solve` stays in `frank_wolfe`);
  - `api.py` becomes the package `api/` (508 → 387 in `__init__.py`) + `_policy.py`, `_scope.py`; the layer is still `api`;
  - `io/json_io.py` (413 → 266) + `_json_certificate.py`.
- `tests/test_module_size.py`: `MAX_OVER` 6 → 0. The new modules join the language and identifier guards.
- `[tool.ruff.lint.isort] combine-as-imports = true`, so a re-export block is one statement; a few import blocks elsewhere are regrouped accordingly (no other change).

### Added — coverage gate met: 97.0 % lines, 90.2 % branches (tech-debt D4, coverage part)

- New tests for code that had none: `load_sd_labels`, `label` and `split_by_site` (`tests/unit/test_sd_labels.py`; the Swiss Dwellings loaders ran only on the real corpus); the refusals and the horizontal-cut fallback of the rectilinear decomposition (`test_rectilinear_edges.py`); every refusal of `uq.conformal` (`test_conformal_refusals.py`); `dominant_direction`, the acquisition strategies, outline pathologies and the validator on an empty plan (`test_input_refusals.py`); `Loop` settings and `run` inputs, the calibration registry, the untrained `DenseSurrogate` and its weight files, `RunReport` parsers.
- `fail_under` 92.5 → 95.5 (combined). New `scripts/check_coverage.py`, run in CI after the tests: lines ≥ 95 % and branches ≥ 90 %, each on its own, since the combined figure can hide a branch shortfall.

### Changed — no function above cyclomatic complexity 10 (tech-debt D2 paid off)

- The last 17 functions above CC 10 are split into named helpers, behaviour unchanged: `_consolidate`, `_repair_partition` (`geom/grid_repair.py`), `validate_gradient` (`light/validation.py`, NaN sign votes kept exactly as before), `diagnose` (`geom/diagnostic.py`), `split_by_site`, `_opening_from_window`, `_stitch` (`data/loaders.py`), `measure_coverage` (`uq/reliability.py`), `_areas`, `_interiors` (`certify/proof.py`), `overlap_constraints`, `extend_merges`, `_cut_up`, `_detect_merges`, `minimum_area_shares` (`geom/rectilinear.py`), `_compatible_sides` (`geom/graph.py`), `tiling_constraints` (`geom/tiling.py`).
- `tests/test_complexity.py`: `MAX_VIOLATIONS` 17 → 0. CI runs `make check-complexity` in the quality job.

### Changed — tooling and debt recount (2026-12-15)

- `ruff` 0.14.10 → 0.17.6 (`pyproject.toml` and the pre-commit rev, kept together). The new formatter also formats Python blocks in Markdown: 14 documentation pages reformatted, no content change (the unit comments of the `Room` example in `ARCHITECTURE.md` §6 put back on every field).
- New ratchet `tests/test_module_size.py`: the 400-line module rule counts **code lines** (docstrings, comments and blank lines excluded), which settles the open question of `docs/plans/tech-debt.md` D1. 6 modules are over, frozen as `MAX_OVER = 6`.
- `docs/plans/tech-debt.md` recounted on `main`: D1 by code lines (6 modules instead of 32 by raw lines), D3 18 experiment scripts over 50 lines, D4 95.1 % lines / 84.8 % branches, D5 79 mypy errors in `experiments/`.
- `docs/release-1.0.md` / `.fr.md`: the status table no longer says "89 % coverage", "WKT loader to write" and "`n = 18`"; it gives the measured figures and their sources.
- `docs/revues/index.md`: `resultats/` and `make resultats` replaced by `results/` and `make results`, the names since chantier E.

### Fixed — CI back to green

- `scripts/neutrality.py`: the certificate's `validation.plan_fingerprint` (added on 2026-10-25) hashes the exact coordinates, which the rounding of the neutrality fingerprint cannot reach; the last bit of the LP solution differs between Linux and Windows, so the Windows job failed from that day. The key is kept, its value is masked; the reference is re-recorded (geometry fingerprint unchanged: no behaviour change).
- Docstring coverage back above the 95 % gate (four private helpers documented).

### Changed — `DenseSurrogate.fit`: trustworthy gradient

- Descriptors that are constant in training or move when the whole plan is translated are frozen (infinite scale, kept by `save`/`load`); weight decay `WEIGHT_DECAY / n` per step (`WEIGHT_DECAY = 0.5`); cosine decay of the step from `lr` to 0. Cause found by diagnosis: the network fitted noise on absolute-position descriptors, giving a spurious slope along every room `x`, `y`, and a constant step left the last iterate noisy.
- Gradient: factorial study, 10 800 runs with independent seeds (4 plan families, `n` in {36, 100, 400}, epochs in {40, 150, 300}, `lr` in {0.03, 0.1, 0.2}, 100 seeds per cell), runs with sign agreement > 0.80 against `SplitFluxOracle` from 69.7 % to 99.7 %. B3 (dense): sign agreement 0.844 → 0.908, mean angle 33° → 23°.
- Optimization: realised Frank-Wolfe gain of `j4_reliability.py` over seeds 100–115, 4.53 % → 4.38 % (paired Wilcoxon p = 0.06, not significant). Seed 17, the published one, is the network's worst draw: 2.6 % → 1.5 % realised, but the announced gain falls from 9.1 % to 2.3 % and out-of-distribution outputs from 9 to 4. A decay of 1.0, chosen on gradient sign alone, cost a full point of realised gain; hence 0.5.
- Regenerated: `b3_gradient_continuous.csv`, `j4_gradient.csv` (test MAE 1.19 → 1.55 on its one-parameter family), `j4_reliability.csv`, `j4_before_after.csv`, `j6_active.csv`. The oracle is still a closed form: this says the learning chain is sound, nothing about daylight.
- Paper figures moved, updated in `bench/reconcile.py` and `results/RECONCILIATION.md` (the article text must follow): B3 dense azimuths at 0.80 1/4 → 2/4, MAE 1.19 vs 37.29 (factor 31) → 1.55 vs 37.29 (factor 24); B5 active vs random 16/30, medians 11.77 vs 11.04, p = 0.53 → 16/30, 10.86 vs 10.37, p = 0.67 (conclusion unchanged: no significant difference).

### Added — technical audit corrections (Audit_technique_ArchLux)

- **Gradient (2.1).** `GradientAgreement` carries `pearson`, `spearman`, `mean_angle_deg` and `median_norm_error`; `experiments/b3_gradient_continuous.py` scores 8 azimuths x 3 amplitudes and two typologies (`results/b3_gradient_continuous.csv`).
- **Physical check (2.2).** `archlux.light.three_states` (`compare_three_states`, `facade_glazing`) keeps each plan in three states — generated, classic legalization, archlux optimization — measured by one reference; `experiments/b9_three_states.py` uses Radiance when installed and the labelled closed form otherwise. Closed form on B9: median predicted gain 17.2 %, measured 9.8 %, sign contradicted on 2/48.
- **Outcomes and B8 failures (2.3).** `archlux.certify.outcome` maps a run to repaired / repaired with strong deformation / not repairable (failure class + advice) / invalid input / computation failure. `experiments/b8_failures.py` (`results/b8_failures.md`): 105 of the 145 B8 repairs move more than 25 % of the side.
- **Coverage (2.4).** `j5_coverage.py` takes a draw count; over 200 draws the selected regime covers 87.8 % [87.3 ; 88.4] against 90.1 % [89.7 ; 90.5], Wilcoxon p = 5.6e-13 (`results/j5_coverage_200.md`).
- **Functional checks (3).** `archlux.certify.functional.check_functional`: topology, required adjacencies, openings on facades, habitable rooms on a facade, program; reported apart from the certificate, with what it never checks. `archlux verify --functional`.
- **Reproducibility (4).** `REPRODUCING.md`; edge-case and determinism tests (`tests/unit/test_audit_corrections.py`).


### Added — scientific-review corrections (validator, Frank–Wolfe audit, surrogate reliability, conformal after selection)

- **Independent validator.** `archlux.certify.validate_plan` / `ValidationReport` re-check the final plan constraint by constraint from its coordinates alone (schema: id, hard/soft, severity, method, tolerance; `satisfied` / `violated` / `unknown` with measure and reason). A hard constraint violated or unknown refuses validity. Evidence is labelled `exact` (rational arithmetic against declared tolerances) or `numeric` (GEOS with tolerance); every report lists what it never establishes (building code, accessibility, fire safety, constructibility, daylight), is bound to the checked plan by fingerprint and round-trips through JSON. `legalize` now runs it on every plan it returns and raises `InvariantViolation` otherwise.
- **Run outcomes.** `archlux.certify.run_repair` / `RunReport` / `tally`: every attempt is `repaired`, `rejected`, `infeasible` or `computation_failure` ("no certified solution found"), with initial/final violations, objective, predicted bound, displacement, iterations, stop status and timing; `tally` counts outcomes over all input plans.
- **Frank–Wolfe audit.** The start point and every oracle vertex are checked against the domain (new status `oracle_inconsistent`, tolerance `tolerances.FW_FEASIBILITY_M`); opt-in stagnation stop (`stall_window`, status `stalled`); `FrankWolfeResult.converged`, `.objective`; `reference=` and `penalty=` (quadratic proximity penalty, the calibrated `value` stays the raw surrogate); `Trace.parameters`, `active_bounds`, `budget_active`, `displacements`, `objectives`. New `solve.displacement` (`measure_displacement`, `summarize`, `count_saturated`) and `solve.sweep` (iteration × displacement budget × penalty grids). Fixed-topology scope of the relative order documented. Defaults unchanged.
- **Surrogate vs reference.** `archlux.light.reference` (`Reference`, `ReferenceMeasure`, `ClosedFormReference`), `archlux.light.radiance` (`RadianceReference`, physical, needs the Radiance binaries), `archlux.light.evaluation` (`evaluate_surrogate` on held-out plans, `compare_before_after`: a gain is "confirmed" only when a physical reference measured it), `archlux.light.ood` (out-of-distribution flag), `archlux.light.card` (`SurrogateCard`), `archlux.light.trust` (`gradient_reliability`, `step_gain_audit`, `gradient_trust`, `GuardedSurrogate`, `FiniteDifferenceSurrogate`); `experiments/j4_reliability.py`.
- **Conformal after selection, data traceability, reproducibility.** `bench.reconcile` with `results/RECONCILIATION.md` (B1–B9 recomputed from raw files, verdict per number); `bench.stats.cluster_bootstrap_proportion`; `data.provenance` (ids per source plan / corruption / variant / run, split by source plan, leakage and near-duplicate checks, filter counts); `bench.selection` (passive, passive-on-selected and frozen-policy calibrations); `bench.ablation`; `bench.repro` run records; `make reproduce`, `make reconcile`.

### Changed

- `scripts/validate_gradient.py` checks all four azimuths (it checked south only) and now exits with an error: sign agreement is below 0.80 at 90° and 270°.
- The MSD loader drops an opening that overhangs an end of the wall it is snapped to (it was kept, centred at the wall's end).

### Measured

- A passive conformal calibration at 90 % covers 76.0 % [71.9 ; 80.0] of the plans Frank–Wolfe selected (synthetic, 400 plans × 4 azimuths, 10 repetitions); calibrating on the frozen policy's outputs restores 91.3 % with 21 % wider intervals.
- On 16 optimized plans, about 70 % of the predicted gain is the surrogate's own error against the closed-form oracle; predicted and realised gains share their sign on 55 % of Frank–Wolfe steps. No physical (Radiance) confirmation exists yet.

### Added — PLAN.md 5.1 (optional part): IFC import

- New `Plan.from_ifc(path, *, storey=None, default_type=None)` and `Structure.from_ifc(path, *, storey=None)`, over `archlux.io.ifc_io` (`load_ifc_plan`, `load_ifc_structure`), with the existing extra `bim` (ifcopenshell), imported at call time.
- No geometry kernel: a room is an `IfcSpace` whose `FootPrint` polyline, or whose vertical `Body` extrusion of a rectangle or straight closed profile, is an axis-aligned rectangle once placed; anything else is refused with the entity named. Type from `LongName`, else `ObjectType`; identifier from `Name` when all are distinct, else `<type>-<n>`. Walls from `IfcWall` `Axis` polylines, load-bearing per `Pset_WallCommon.LoadBearing` (a partition without an axis is skipped, a load-bearing one refused); columns from `IfcColumn` origins. Units from the project; a model with spaces on several storeys needs `storey`.
- `Plan.to_ifc` now writes `Pset_WallCommon.LoadBearing` on every wall, so an exported plan reads back with its structure. The golden IFC hash changes on purpose.
- The DXF readers are renamed `load_dxf_plan` / `load_dxf_structure` (unreleased), and the rectangle check they share with the IFC reader moves to `archlux.io._footprint`.
- Documented in the import tutorial (`docs/tutorials/dxf-import.md` / `.fr.md`, now "Import a DXF or IFC drawing"); `docs/installation` lists the extra `bim`. New `tests/unit/test_ifc_import.py`.

### Added — PLAN.md 5.6: 10-minute notebook

- New `examples/ten_minutes.ipynb`: the whole loop on a shipped example (read, preset, context, repair, room-by-room report in French, before/after drawing, JSON/DXF/IFC export). `tests/docs/test_notebook.py` runs its cells in order in a temporary directory, without a Jupyter dependency, and keeps it committed without outputs. Linked from the getting-started tutorial and both READMEs.

### Added — PLAN.md 5.5: a repair report an architect can read

- New `archlux.certify.render_repair` (also `Plan.repair_report(before, regulation, *, lang, not_checked)`), with `room_changes` / `RoomChange`: the verdict, then each room before and after (dimensions and area), its regulatory minimum, the margin left (never printed as `-0.00`) and how far its walls moved; the width check; what limited the repair (the dual diagnostic, still in English); what the regulation does not check (a preset's `not_checked`). English or French.
- Command line: `legalize --report` prints this report instead of the bare verdict, `--lang fr` in French, and `--compare-svg FILE` writes the plan before and after, side by side at the same scale (`archlux.export.compare_svg`). New `tests/unit/test_repair_report.py`.

### Added — PLAN.md 5.4: regulation presets

- New `archlux.regulations`: `ax.preset(name)` returns a `Preset` (its `regulation`, one `Source` per threshold with the text, the provision, a `verbatim` flag and a link, the `not_checked` rules of the same texts, and the `checked_on` date). An unknown name raises `InvalidInput` listing the known ones. Loaded lazily from the root package.
- First preset `fr/new-collective-housing`: living room ≥ 9 m² (décret n° 2002-120, art. 4), bedroom ≥ 7 m² (RSD type, art. 40.1), every room at least 0.90 m wide (arrêté du 24 décembre 2015, art. 11, interior circulations). Listed as not checked: ceiling height and volume, the 2 m rule on narrow parts, door widths, bed and shower-room clearances, area per occupant, a stricter departmental RSD. PLAN.md named it `fr/logement-collectif`; names are English, like the API.
- Sources were read on 2026-10-10 through search results: Légifrance itself was not reachable from the build environment. The decree's provision is quoted from Légifrance (`verbatim=True`); the RSD and the arrêté are summarized from secondary sources (`verbatim=False`) and must be checked against the original texts.
- Command line: `--preset NAME` for `legalize`, `verify` and `feasible`; `--min-width` and `--min-area` override it type by type. Without a preset, `--min-width` keeps its default (1.80 m).
- Documented: a new bilingual tutorial `docs/tutorials/regulation-presets.md` / `.fr.md`, run in CI. New `tests/unit/test_regulations.py`.

### Added — PLAN.md 5.1: DXF import

- New `Plan.from_dxf(path, room_layer="ROOMS", ...)` and `Structure.from_dxf(path, layer="LOAD_BEARING")`, over `archlux.io.dxf_io` (`load_dxf_plan`, `load_dxf_structure`). They need the new extra `cad` (`ezdxf>=1.3`), imported at call time: `import archlux` does not load it, and without it the error says `pip install "archlux[cad]"`.
- Conventions: a room is a closed, straight, axis-aligned rectangle (`LWPOLYLINE` or 2D `POLYLINE`) on the room layer; its type is the `TEXT`/`MTEXT` label inside it (`Living room` gives `living_room`), or `default_type`; rooms are named `<type>-<n>`, bottom to top then left to right. Walls are `LINE` entities and polyline sides (`wall_layer`, `load_bearing_layer`); columns are `POINT` entities and `CIRCLE` centers. The outline is the single closed polyline of `outline_layer`, else the rooms' bounding box. Layer names compare without case. Units come from `$INSUNITS` with exact factors (mm, cm, dm, m, inch, foot, yard; unitless reads as metres), `scale` overrides them.
- Refused rather than approximated: a non-rectangular, rotated or self-crossing room, an arc segment, an open polyline on the room layer, a room with no label (without `default_type`) or with two different ones, an exotic unit, a file that is not DXF. Each error names the entity handle and layer.
- The command line reads a `.dxf` plan directly, with the layers `ROOMS`, `WALLS` and `LOAD_BEARING`.
- `archlux.io` re-exports the JSON and DXF readers, and the layer exemption of the `types` facades names the package (one entry for both formats, still three in all; ADR-5 in the blueprint updated).
- Documented: a new bilingual tutorial `docs/tutorials/dxf-import.md` / `.fr.md`, run in CI; `docs/installation` lists the extra. New `tests/unit/test_dxf_import.py`.

### Added — PLAN.md phase 5, exit gate: CI on Windows and macOS, install from the wheel

- New CI job `tests-os`: the full suite on Windows and macOS (Python 3.12). Platform-dependent output, such as the IFC line endings fixed in #34, now fails CI instead of surfacing on a contributor's machine.
- New CI job `install-from-wheel` (Linux, Windows, macOS): builds the wheel, installs it in a fresh virtual environment and runs `scripts/smoke_install.py`, which refuses to run against `src/` and executes the README examples, `examples/legalize_examples.py` and the `archlux` console script on each example plan. This is the "pip install in a clean environment, then the README example" part of the phase-5 exit gate.
- PLAN.md: the tracking table is brought up to date (phases 3 to 5 and chantier E).

### Added — PLAN.md 5.3: examples

- New `examples/`: three plans (`t2.json`, a small overlap; `t3_load_bearing.json`, a load-bearing wall crossed and a gap; `generated.json`, boxes overlapping and leaving holes as a generative model outputs them) and `legalize_examples.py` (20 lines), which legalizes all three. CI type-checks `examples/` (`mypy src/ examples/`, and `files` in `[tool.mypy]`); the script guards `certificate is not None`, which mypy used to reject (PR #37 review).
- New `tests/docs/test_examples_dir.py` runs the script and the command line on each example in CI.

### Added — PLAN.md 5.2: command line

- New `archlux` command (`archlux.cli`, entry point in `pyproject.toml`): `legalize` (`--tiling`, `--repair-budget`, `-o`, `--svg`, `--report`), `verify` and `feasible`. A plan file has no context, so it is built from the plan (load-bearing walls, outline, room types) and the options `--min-width`, `--min-area TYPE=M2` (repeatable) and `--orientation`. Exit codes: 0 valid or feasible, 1 invalid or infeasible, 2 error. Names are English, like the API (PLAN.md wrote `verifier`, `faisable`, `--pavage`).
- `verify` and `legalize --report` also check widths: `verify_exactly` checks overlaps, gaps, areas and the structure only (the width rule is a polytope bound, enforced while legalizing), so the command line measures every rectangle of the plan, the sub-rectangles of a fused L room included, against `--min-width` (tolerance `SNAP_M`), names each narrow one and exits 1. The verdict now says `minimum areas met` and `minimum widths met` separately (it used to claim `areas and widths met` without checking widths). `verify_exactly` and the certificate are unchanged (PR #37 review).
- Options are validated alike by the three subcommands, as a message and exit code 2, never a traceback: `--min-width` and each `--min-area` value must be finite and non-negative; a `--min-area` type must be non-empty, given once (no more "first wins") and one of the plan's room types, case-sensitive (the message lists them); `--orientation` must be finite and is taken modulo 360, since it is an azimuth (PR #37 review).
- `legalize --report` prints an explicit line when the plan carries no certificate (it printed nothing). Errors name the file and the problem in plain words (`plan.json: missing field 'walls'`, `plan.json: no such file or directory`) instead of `invariant violated: invalid JSON structure: 'walls'` or a raw `[Errno 2]` (PR #37 review).
- Documented: a new bilingual tutorial page `docs/tutorials/command-line.md` / `.fr.md` (nav "Command line" / "Ligne de commande"), a command-line section in `README.fr.md` mirroring the English one. `src/archlux/cli.py`, its tests and `examples/legalize_examples.py` join the language guard (`tests/test_language.py`), `cli.py` the identifier guard (PR #37 review).
- New `tests/unit/test_cli.py`, which also covers `-o` overwriting the input file and an output path in a missing directory (exit 2).

### Docs — PLAN.md phase 4 closed

- Phase 4 is closed with its exit gate partly unmet; the remainder is recorded in the new `docs/plans/tech-debt.md` (modules over 400 lines, 17 functions over complexity 10, 8 experiment scripts over 50 lines, coverage and review not re-measured).

### Added — PLAN.md phase 4, block 16 (`experiments/`): `archlux.data.generated`

- New public module `archlux.data.generated` (`generated_boxes`, `generated_scale`, `generated_plan`, and the constants `TARGET_AREA_M2`, `MIN_SIDE_M`, `DEFAULT_MIN_WIDTH`): the loader of generated plans (HouseDiffusion JSONL → `Plan`, `Context`, `Diagnostic`), moved unchanged out of `experiments/j8_generation.py`.
- `experiments/j8_visuals.py` and `experiments/j9_orientation.py` no longer import private functions of another script (`ARCHITECTURE.md` §11); the three scripts use the library module.
- Verified against the real data (`j8_plans.jsonl`, `j8_plans_plausible.jsonl`, `j8_plans_divers.jsonl`): the 52 output files of `j8_generation`, `j8_visuals` and `j9_orientation` are byte-identical before and after, timings excluded (the `time_ms` column and the median times, which differ between two runs of the same code).
- New public module `archlux.bench.generation` (`evaluate_generated`, `summarize_generation`, `FIELDS`, `BUDGETS`, `WIDTHS`, `INTACT_SIDE_M`): the milestone-8 sweep and summary, moved out of `experiments/j8_generation.py`, which drops from 366 to 46 lines. `legalize` is a parameter (`bench` may not import `api`). Same 52 output files, byte-identical, timings excluded.
- Not done yet: `j8_visuals.py` (170) and `j9_orientation.py` (161) are still over 50 lines.
- PR #36 review fixes: the injected `legalize` is typed by a `Legalize` protocol (mypy now checks the call and the certificate access; a missing certificate raises `InvariantViolation`); `_header` reads `TARGET_AREA_M2` instead of a hard-coded 79.0 (same output); `j8_visuals.py` and `j9_orientation.py` take their budget from `BUDGETS[-1]`; new tests for the `Infeasible`, `GridNotRecoverable`, `InvariantViolation`/`GapNeedsTiling` statuses and the empty-union rejection, and an end-to-end run of `j8_generation.py` on a two-line JSONL; `ARCHITECTURE.md` §5 states the real `bench` rule (everything except `api`, `validation`, `feasibility`) and §11 lists the two new modules; the `data` package docstring no longer claims it never imports `geom`; both modules and their tests join the language and identifier ratchets; `tech-debt.md` D1 recounted and D4 records lines/branches coverage separately (93.8 % / 81.5 %, 2026-10-10).

### Added — PLAN.md phase 4, block 17, item 47: structured debug events

- New `archlux._log.event(logger, name, **fields)`: a structured event sent to the standard `logging` module at `DEBUG`, under `archlux.<package>`. Silent by default (loggers cached per name; a disabled event costs about a microsecond); records carry `event` and `fields` attributes for structured handlers; `level=` raises an event to `WARNING`. `structlog` is no longer used: unconfigured, it prints every event to stdout, and its import costs about 0.4 s. Its two remaining callers (`active.loop`, `lmo.cuts`) now go through `_log.event` at `WARNING` (`calibration.cycle_skipped`, formerly the French `calibration_cycle_ignoree`, and `cut.limit`), and **`structlog` is removed from the core dependencies**. ARCHITECTURE.md and the blueprint name the new mechanism.
- Events: `frank_wolfe.iteration` and `frank_wolfe.stop` (`solve`), `load.rejected` (`data.loaders`), `legalize.gap_needs_tiling` and `legalize.duals_fallback` (`api`), `export.refused` (`export.ifc`, `export.dxf`). No behaviour change.
- New `tests/unit/test_log_events.py`, including the `legalize.duals_fallback` path.

### Docs — PLAN.md phase 4, block 17, item 48: every callable documents its parameters and return

- 611 missing numpydoc ``Parameters``/``Returns`` sections are filled across ``src/archlux``; docstrings only, no code changed.
- New ``tests/test_docstrings.py`` runs ``numpydoc lint`` with ``[tool.numpydoc_validation] checks = ["PR01", "RT01"]`` (``pyproject.toml``), so a new undocumented parameter or return fails the suite and CI. The test fails if numpydoc crashes (it used to pass silently), and a second test requires a docstring on every public function, method and class (PR01/RT01 only inspect existing docstrings). ``numpydoc`` joins the ``dev`` extra. The other numpydoc categories (examples, extended summaries...) still have open findings and are not enforced.

### Fixed — IFC and DXF files differed between Windows and Linux

- `to_ifc` and `to_dxf` wrote in text mode, so `\n` became `\r\n` on Windows: the same plan gave two different files. Both now write `\n` on every platform, like `io.json_io` already did. This is why the golden IFC hash was pinned twice to two values (a71e909 re-pinned it from a Windows machine and turned CI red on Linux): the original value is restored and a test checks the writers pass `newline="\n"`. The golden test now certifies its plan with the exact proof instead of `legalize`, so it does not depend on the LP solver either.

### Added — PLAN.md phase 4, block 14 (`data`), item 43: `load_msd(impute_openings=)`

- `load_msd` gains a keyword-only `impute_openings: bool = False`. When true, each wall without an opening gets a centred one, via the existing `archlux.data.imputation.impute_openings`, which was previously unused by the library. Off by default: loaded plans are unchanged.
- New test in `tests/unit/test_loaders.py`.

### Tests — PLAN.md phase 4, block 15 (`bench`): `bench/stats.py` at 100 % branch coverage

- New `tests/unit/test_stats_edges.py`: the refusal paths of `paired_bootstrap`, `tost`, `holm` and `power`, and the zero-variance branch of `tost`. `bench/stats.py` goes from 77 % to 100 %; total branch coverage 90.57 %.

### Changed — PLAN.md phase 4, block 14 (`data`): `_convert` split into named stages

- `_convert` (`data/loaders.py`, was CC 36) split into `_parse_entities`, `_dominant_angle`, `_stitched_rooms`, `_decompose_rooms` and `_assemble`. Rejection reasons and their order are unchanged.
- Complexity ratchet moves from 18 to 17.
- Deferred (see the plan): splitting `loaders.py` into modules (985 lines, over the 400-line exit gate) and the `MSDSettings` parameter object.

### Added — bilingual documentation site (English / French)

- The site is built in English (default) and French with `mkdocs-static-i18n` (suffix structure): 48 user pages get a `.fr.md` translation — home, installation, gallery, tutorials, concepts, formulas, data, release, limitations, contributing, JSON schema. The French text starts from the French originals and is brought in line with the English reference; code blocks are identical in both languages.
- `tests/docs/test_examples.py`: the `.fr.md` pages are not run twice; new tests check that each translated page has its `.fr.md` and that both files have the same fenced code blocks. `tests/test_language.py` never scans `.fr.md` files.
- `docs/specification/DOCUMENTATION.md`: "Bilingual site" conventions (English reference, `.fr.md` translation, identical code blocks, both updated in the same commit).

### Fixed — three defects found during the English translation (chantier E)

- `data/loaders.py`: the MSD loader classified a room `decompose` refused by matching the French messages of before the rename, so every refusal was counted as "room not decomposable". `_decomposition_rejection` matches the current messages again ("room not axis-aligned", "room over-fragmented"); tested with real `decompose` refusals. **Behaviour change**: the rejection breakdown of a fresh MSD load differs from a run made after the rename and before this fix; the published j7 figures predate the rename and are unaffected.
- `active.Loop`: a third-party surrogate whose `fit` still takes the pre-rename epoch keyword got a `TypeError` once `Loop` passed `epochs=`. It is now retrained with a `DeprecationWarning` attributed to the caller of `run`.
- `docs/gallery/02`: the page printed `False` for "the north and south plans differ" while the code printed `True`. With two rooms side by side (a wall running north–south), both rooms keep the same share of each façade, so the optimum does not depend on orientation. The example now stacks the rooms along the north–south axis, where the plans do differ, and asserts it, so the documentation test checks the claim.

### Changed — English test suite (chantier E, wave 2)

- French test file names renamed to English (`test_acceptation_jalon*` → `test_milestone*_acceptance`, `test_dependances` → `test_dependencies`, `test_pavage` → `test_tiling`, `test_chargeurs` → `test_loaders`, ...); every reference follows.
- Test names, helpers, docstrings, comments and assertion messages translated; the same 2701 tests are collected, assertions unchanged. French strings that are data under test (deprecated aliases, v1 JSON keys, recorded labels) stay.
- 64 test files enrolled in the language guard (`tests/test_language.py`); `test_parameter_aliases.py` stays out, since it lists the deprecated French keywords on purpose.
### Changed — English experiments, scripts and results (chantier E, wave 4)

- **Renamed** (`git mv`, no content change in that commit): `scripts/preparer_donnees.py` → `prepare_data.py`, `simuler.py` → `simulate.py`, `valider_gradient.py` → `validate_gradient.py`; `experiments/j7_sd_etiquettes.py` → `j7_sd_labels.py`, `j7_sd_par_piece.py` → `j7_sd_per_room.py`, `j8_visuels.py` → `j8_visuals.py`; `results/j7_reparation{.md,_brut.csv}` → `j7_repair{.md,_raw.csv}`, `j7_sd_etiquettes.md` → `j7_sd_labels.md`, `j7_sd_par_piece.md` → `j7_sd_per_room.md`, `j8_<label>_brut.csv` → `j8_<label>_raw.csv`, `results/visuels/` → `results/visuals/` with outcome folders `repaired`, `proven-infeasible`, `unrecoverable-grid`. References in README, docs and `api.py` follow.
- **Translated**: prose, identifiers, CLI help and written text of every experiment and script. `j8_generation.py` writes English CSV columns (`program`, `graph`, `n_rooms`, `min_width`, `valid_before`, `valid_after`, `cells`, `gap_share_before`, ..., `status`); the published raw CSV headers are renamed accordingly (`j7_repair_raw.csv`: `fault`, `n_rooms`, `valid_before`, `valid_after`, `max_displacement_m`, `time_ms`, `status`). The scripts under `scripts/` call the English API instead of deprecated aliases.
- **Kept**: computations, seeds and published CSV values (`mode` `base`/`pavage`, `status` `infaisable`/`trame`/`invariant_viole`, fault modes, the `pavage` column of the MSD raw rows), and the dataset labels `etoile`, `plausible`, `divers`, `pilote`, `generation`.
- **Results**: synthetic results (milestones 2 to 6) were already English and `scripts/results.py --check` reproduces them unchanged. Corpus results (milestones 7 to 9, `orientation/`, `visuals/`) were translated **without re-running** (the data is not redistributed); every number is unchanged, checked digit by digit, and `results/README.md` lists what still reflects the original run.
- **Fixed**: `j8_generation.py` maps `GapNeedsTiling` (raised by plain `legalize` since phase 3) to the published `invariant_viole` status, and `j8_visuals.py` reads `Diagnostic.cells`: both had stopped running after the `src` renames.

### Changed — English prose and identifiers in src (chantier E, wave 1b)

- **Prose**: the remaining French docstrings, comments and error messages of `src/archlux` (the `light` package and four package headers) are English, meaning unchanged. Messages that changed: `DenseSurrogate` ("empty plan vector: no token", "forward pass on an untrained model", "saving an untrained model", "unknown indicator in the weights: …", "xs, ys and orientations must have the same length"), `LearnedSurrogate` ("weights fingerprint mismatch for …", "model too large: …", ".pt weights: the transformer is only served outside CI; use a dense npz"), `Daylight` ("q_hat must be ≥ 0"), `daylight_factor` ("wwr outside ]0, 1]: …"), `validate_gradient` ("relative error … > …", "sign agreement … < … — do not move on to milestone 5"). The structlog event of the area-cut cap is now `cut.limit` on logger `archlux.lmo.cuts` (was `coupe.limite` on `archlux.lmo.coupes`). `InvalidInput.field` names the new parameter (`order`, `harmonics`, `degrees`, `n_sectors`, `panels`).
- **Kept on purpose** (recorded data, not prose): the npz keys written by `DenseSurrogate.save` (`echelle_base`, `decalage_base`, `indicateur`), MSD rejection reasons and `LoadStatistics.summary()` lines (in `results/j7_msd_idempotence.md`), LP status values (`infaisable`, `non_borne`, `limite`), constraint labels (`ecart plus …`, `separation horizontale …`), corruption modes, pathology codes, JSON v1 keys, IFC annotation strings.
- **Modules**: `archlux.active.densite` → `archlux.active.density`, `archlux.export.survie` → `archlux.export.survival` (missed by wave 1a), with deprecated shims at the old paths, exactly like wave 1a.
- **Private and local identifiers** renamed to English across `src` (for instance `_consolider` → `_consolidate`, `_reparer_partition` → `_repair_partition`, `_couverture` → `_coverage`, `_retouches` → `_touch_ups`, `_calibrer` → `_calibrate`, `_largeur_moyenne` → `_mean_width`, `_empiler` → `_stack`, `en_cache` → `cached`); mechanical, each file proved by the inverse rename. No alias (private names).
- **Public parameters** renamed, old keywords accepted with a `DeprecationWarning` until 1.0.0 (`renamed_parameters`): `kernel_density(candidats=, bande=)` → `candidates=, bandwidth=`; `Loop.run(propositions=, reference_optimiseur=)` → `proposals=, optimizer_reference=`; `bench.report(n_secteurs=)` → `n_sectors=`; `corrupt(n_pieces=)` → `n_rooms=`; `load_msd(tolerance_calage=, tolerance_recollage=)` → `snap_tolerance=, stitch_tolerance=`; `svg.render(titre=)` → `title=`; `svg.compare(avant=, apres=, titres=)` → `before=, after=, titles=`; `svg.sheet(volets=, colonnes=)` → `panels=, columns=`; `build_graph(ordre=)`, `build_polytope(ordre=)`, `permute_rooms(ordre=)` → `order=`; `recompose`, `merge_constraints`, `overlap_constraints`, `extend_merges`, `area_cut` `(piece=)` → `room=`; `DenseSurrogate.fit(epoques=)` → `epochs=`; `DenseSurrogate.save/load(chemin=)` → `path=`; `validate_gradient(pas=, seuil_signe=)` → `step=, sign_threshold=`; `CacheLP.put(solveur=, contraintes=)` → `solver=, constraints=`; `encode`, `encode_orientation` `(harmoniques=)` → `harmonics=`; `circular_mean`, `concentration`, `circular_variance`, `rayleigh` `(degres=)` → `degrees=`; `dominant_direction(degres=, periode=)` → `degrees=, period=`; `stratify` and `stratify_by_orientation` `(degres=, n_secteurs=)` → `degrees=, n_sectors=`; `restrict_to_budget(centre=)` → `center=`; `ConformalCalibrator.fit(verites=, incertitudes=)` → `truths=, uncertainties=`; `ConformalCalibrator.bound(sens=)` → `sense=`; `measure_drift(verites=)` → `truths=`; `crps` and `reliability_diagram` `(verites=, incertitudes=[, niveaux=])` → `truths=, uncertainties=[, levels=]`; `open_calibration(racine=)` → `root=`.
- **Public fields, class constants and methods** renamed: `ActiveReport.largeur_intervalle_finale/historique_largeur/calibration_independante` → `final_interval_width/width_history/independent_calibration`; `Loop.simulateur/part_calibration` → `simulator/calibration_share`; acquisition strategies `selectionner` → `select`; `indicateur_vise` → `target_indicator` (every surrogate); `AnalyticSurrogate.FACTEUR_PROFONDEUR/HAUTEUR_LINTEAU/KAPPA_SUD/FACTEURS_SECTEUR` → `DEPTH_FACTOR/HEAD_HEIGHT/KAPPA_SOUTH/SECTOR_FACTORS`; `DenseSurrogate.largeur/echelle_base/decalage_base` → `width/base_scale/base_offset`; `LearnedSurrogate.chemin_poids/empreinte_poids/gele` → `weights_path/weights_fingerprint/frozen`; `Daylight.q_chapeau/pessimiste` → `q_hat/pessimistic`; `SplitFluxOracle.ECHELLE_DF` → `DF_SCALE`; `GradientReport.erreur_relative_max/cosinus_moyen/accord_de_signe/graine/conforme` → `max_relative_error/mean_cosine/sign_agreement/seed/passed`; `RegressionResult.residus` → `residuals`; `Calibration.empreinte_jeu` and `ConformalCalibrator.empreinte_jeu` → `data_fingerprint`; method `ConformalCalibrator.borne` → `bound`; `DriftDiagnostic.echangeable/statistique` → `exchangeable/statistic`; `DriftReport.derive_moyenne/tendance_pente/tendance_pvalue/n_echantillons` → `mean_drift/trend_slope/trend_pvalue/n_samples`; `DataManagement.racine` → `root`. **Departure from waves 3 and 5** (which renamed fields and methods without alias): the executed documentation pages still use several of these names and are translated in a parallel wave, so the old names stay readable — and accepted as constructor keywords — with a `DeprecationWarning`, through the new class decorator `archlux._deprecation.renamed_attributes`. None of these fields is serialized to JSON.
- **Module constants** renamed with deprecated module aliases: `light.analytic.FACTEURS_SECTEUR` → `SECTOR_FACTORS`, `light.base.FRACTION_SIGMA_RESIDUEL` → `RESIDUAL_SIGMA_FRACTION`, `light.base.SIGMA_PLANCHER` → `SIGMA_FLOOR`, `light.learned.MAX_PARAMETRES` → `MAX_PARAMETERS`, `arrays.VecteurF` → `FloatVector` (served by a hand-written `__getattr__`, since `arrays` is a leaf that imports nothing from archlux).
- **Behaviour note**: `Loop` now calls `fit(..., epochs=40)`; a surrogate that only has the legacy `ajuster` still gets `epoques=40`. A third-party surrogate whose `fit` still takes `epoques` must rename it.
- Results are byte-identical (`scripts/results.py --check`). Guards: the translated modules join `tests/test_language.py`, the modules free of glossary terms join `tests/test_identifiers.py`; new `tests/unit/test_attribute_aliases.py`, and `tests/unit/test_parameter_aliases.py` lists the new keywords. `docs/glossary.md` records every rename.

### Changed — English module names (chantier E, wave 1a)

- 26 French-named modules renamed to the English names fixed by `docs/glossary.md` (ADR 0001). Mechanical rename only (`git mv`, then every import and module reference updated; rule 4): no logic change, results byte-identical. Prose is not translated yet (wave 1b).
  - `archlux.active.boucle` → `archlux.active.loop`
  - `archlux.bench.graines` → `archlux.bench.seeds`
  - `archlux.bench.manifeste` → `archlux.bench.manifest`
  - `archlux.bench.protocole` → `archlux.bench.protocol`
  - `archlux.bench.rapport` → `archlux.bench.report`
  - `archlux.certify.borne` → `archlux.certify.bound`
  - `archlux.certify.rapport` → `archlux.certify.report`
  - `archlux.data.chargeurs` → `archlux.data.loaders`
  - `archlux.data.decoupage` → `archlux.data.splits`
  - `archlux.data.synthese` → `archlux.data.synthetic`
  - `archlux.export.pathologie` → `archlux.export.pathologies`
  - `archlux.geom.graphe` → `archlux.geom.graph`
  - `archlux.geom.pavage` → `archlux.geom.tiling`
  - `archlux.geom.rectilineaire` → `archlux.geom.rectilinear`
  - `archlux.light.analytique` → `archlux.light.analytic`
  - `archlux.light.appris` → `archlux.light.learned`
  - `archlux.light.jetons` → `archlux.light.tokens`
  - `archlux.light.objectif` → `archlux.light.objective`
  - `archlux.light.protocole` → `archlux.light.protocol`
  - `archlux.light.simulateur` → `archlux.light.split_flux`
  - `archlux.lmo.solveur` → `archlux.lmo.solver`
  - `archlux.orient.circulaire` → `archlux.orient.circular`
  - `archlux.uq.conforme` → `archlux.uq.conformal`
  - `archlux.uq.derive` → `archlux.uq.drift`
  - `archlux.uq.fiabilite` → `archlux.uq.reliability`
  - `archlux.uq.gestion` → `archlux.uq.registry`
- **Shim policy** (ADR 0001, rule 6): every old path stays importable until 1.0.0 as a deprecated shim built by `archlux._deprecation.module_shim`. Through it, each public name of the new module and each former French name the new module still serves (for instance `from archlux.geom.pavage import deduire_trame`) resolves to the same object and emits a `DeprecationWarning` naming the new path. Shims advertise nothing (`__all__ = []`) and nothing inside `src/archlux` imports them.
- **Pickles**: classes now report the new `__module__` (for instance `archlux.uq.registry.CalibrationToken`). A pickle written before the rename names the old path; it still loads, through the shim, with the same warning. Re-pickle to drop the warning before 1.0.0.
- New `tests/unit/test_module_shims.py` (old paths, former French names through them, an old pickle); the dependency guards (`tests/test_dependances.py`), the language and identifier ratchets and `docs/specification/ARCHITECTURE.md` (§5, §11) use the new paths.

### Changed — PLAN.md phase 4, block 13 (`export`): IFC entity split, diagnose under CC 10, SVG at 100% branch coverage

- `_ecrire_spf_minimal` (`export/ifc.py`, was CC 17) split into `_SpfWriter` (the shared STEP-entity buffer, now explicit state instead of closures) and one function per IFC entity block (`_write_header`, `_write_project`, `_write_spatial_hierarchy`, `_write_spaces`, `_write_walls`, `_write_openings`, `_write_certificate_annex`). Verified byte-identical output via a SHA-256 comparison before/after the split, on top of the strict ifcopenshell validation tests (`tests/unit/test_ifc_validation.py`, run in CI via the `dev` extra); now pinned by a golden test (`test_the_export_of_a_certified_plan_is_byte_identical`).
- `diagnose` (`export/pathologie.py`, was CC 19) split into `_room_pathologies`, `_wall_pathologies`, `_orphan_opening_pathologies`, `_outline_pathologies`, `_overlap_pathologies`. **Scoped down from the plan's own wording**: does not read overlaps from an attached `Plan.certificate` instead of recomputing them — nothing ties a certificate to having actually been computed from the plan it is attached to, and trusting it would reintroduce the "believe a prior computation on its word" pattern the project forbids for the solver, here for BIM export. See `docs/plans/phase-4-design-patterns.md`.
- `export/svg.py`'s branch coverage gap (98.1%, `_etendue`'s empty-extent fallback) closed with a new test; now 100%.
- The complexity ratchet (`tests/test_complexity.py::MAX_VIOLATIONS`) moves from 20 to 18.

### Changed — PLAN.md phase 4, block 12 (`active`): `Batch` value object, `Adjustable` protocol, `Loop.run` under CC 10

- `Batch(x, orientations)` (`active/boucle.py`): replaces the parallel `xs`/`orientations` lists `Loop` passed to its own helpers. Internal plumbing, not exported (`__all__` lists only `ActiveReport` and `Loop`): `Loop.run`'s public parameter list is unchanged, since merging it into `Batch` too would break every existing caller.
- `light.protocole.Adjustable` (`Surrogate` + `fit`, `@runtime_checkable`) documents the contract of a retrainable surrogate. `Loop`'s run-time test deliberately stays a callable `fit` attribute (`callable(getattr(surrogate, "fit", None))`, the pre-block behaviour): `isinstance(surrogate, Adjustable)` would also demand `gradient`, which `Loop` never calls, and on Python >= 3.12 ignores `__getattr__`, so a surrogate without `gradient` or a forwarding wrapper would silently stop being retrained. The legacy `ajuster` fallback (pre-English-rename surrogates) stays attribute-based, and its `DeprecationWarning` again points at the caller of `Loop.run` (`stacklevel=4` after the split).
- `Loop.run` (was CC 29) split into `_validate_run_inputs`, `_seed_calibration`, `_run_cycle`, `_fit_cycle`, `_recalibrate_cycle`; now CC 6. The lists a campaign grows in place travel in a private `_CampaignState` dataclass, so `_run_cycle` takes 7 parameters instead of 13. `Loop`'s own class-aggregate complexity drops from 11 to 5.
- **Found stale, not applicable**: deriving `active`'s seeds through `bench.graines.derive` — `active` may not import `bench`, and `bench.graines.derive` is itself a thin wrapper around `archlux.seeds.derive`, which `active` already calls directly.
- New tests in `tests/unit/test_actif.py`.
- The complexity ratchet (`tests/test_complexity.py::MAX_VIOLATIONS`) moves from 22 to 20.

### Changed — PLAN.md phase 4, block 10 (`feasibility`): business logic moved to `verdict.py`

- `FeasibilityCertificate`, `Verdict`, `is_feasible` and `_legalize_any_dimensions` moved from `feasibility/__init__.py` to `feasibility/verdict.py`; the package root is now a four-line re-export plus the existing deprecated-alias shim, the same shape as every other package. No import-cost change: `feasibility` is already imported lazily by the root package.
- New `tests/unit/test_feasibility_package.py`.
- **Found stale, not applicable**: item 30, sharing `_solve_l1` between `feasibility` and `api`. No such function, or any solving logic at all, exists in `feasibility` — `is_feasible` delegates entirely to `archlux.api.legalize`. Nothing to deduplicate.

### Changed — PLAN.md phase 4, block 11 (`api`): `legalize` as a pipeline; item 31 deferred

- Item 32: the private body of `legalize`/`legalize_trace` is now the planned pipeline `_plan_polytope` → `_legalize_l1` → `_optimize_light` → `_certify`. No public API change; results byte-identical; every function under CC 10.
- Item 31 (fold `tiling: bool` + `repair_budget: int` into `tiling: int | None`): deferred, not resolved. These keywords were just renamed in PR #17, and since `bool` is an `int` in Python, `tiling=True` would be ambiguous with a repair budget of 1.

### Changed — PLAN.md phase 4, block 9 (`certify`): three functions under CC 10

- `verify_infeasibility` (`certify/farkas.py`, was CC 20) split into `_accumulate` (the inequality/equality row-weighting loop, previously duplicated almost verbatim) and `_lowest_over_box`; now exactly CC 10 (rank B).
- `rational_tiling` (`certify/proof.py`, was CC 23) split into `_identified_boxes`, `_box_violations`, `_pairwise_overlaps`, `_coverage_violation`; now CC 5.
- `verify_exactly` (`certify/proof.py`, was CC 22) split into `_malformed_rooms` and `_overlap_and_gaps`; now CC 8.
- The complexity ratchet (`tests/test_complexity.py::MAX_VIOLATIONS`) moves from 25 to 22.
- **Skipped by design, confirmed with the maintainer first**: item 27, turning `GeometricProof`'s fixed boolean fields into a tuple of named predicates. No schema change this phase; `GeometricProof` and `io/json_io.py`'s migration machinery are unchanged. See `docs/plans/phase-4-design-patterns.md`.

### Fixed — PLAN.md phase 4, block 8 (`uq`), item 26: one silent `nan` in `reliability_diagram`

- `uq.fiabilite.reliability_diagram` caught every `InvariantViolation` from `conformal_quantile` and wrote `nan`, while documenting only the "level too demanding for `n`" case. A level outside `]0, 1[` (e.g. `1.5`) or a single `nan` truth (non-finite reference scores) therefore gave a silent `nan` row or grid. **Behaviour change**: both now raise `InvariantViolation`; the `nan` sentinel stays only for the documented too-small-`n` case, detected by comparing the conformal rank with `n` instead of catching the exception. Valid inputs give identical outputs.
- Audit of the remaining `nan`/`inf` sites in `uq`, `certify` and `light`: all explicit and documented (`certify/farkas.py`'s `nan` margin, reason "non-finite multiplier", and `-inf` for an unbounded variable; `certify/borne.py`'s `None` for a non-finite `σ̂`). See `docs/plans/phase-4-design-patterns.md` item 26.
- New tests in `tests/unit/test_jalon5_certificat.py`.

### Added — PLAN.md phase 4, block 7 (`orient`), item 24: shared `sector()`

- `orient.circulaire.sector(deg, n_sectors, *, center=True)`: the centered (compass-rose) or edge-aligned sector index of one or many azimuths, vectorized. `stratify` now calls it instead of repeating the formula; `light.analytique.sector_factor` calls it too (same result, now shared). `bench.rapport` already delegated to `stratify`.
- **Found infeasible, documented, not done**: `uq.fiabilite.stratify_by_orientation` keeps its own copy of the edge-aligned half of the formula, because `uq` may not import `orient` (`ARCHITECTURE.md` §5) and the exemption this would need exceeds the project's cap of 3, already spent. The two were already documented as intentionally different partitions (centered vs edge-aligned). See `docs/plans/phase-4-design-patterns.md`.
- New tests in `tests/unit/test_circulaire.py`.

### Added — PLAN.md phase 4, block 6 (`light`), item 23: `Fingerprintable` protocol

- `types.Fingerprintable` (`@runtime_checkable Protocol`, one property: `weights_fingerprint: str`), implemented on `DenseSurrogate`. `uq.gestion._model_fingerprint` already checked for this attribute before guessing at `W1`/`b1`/... by name; `DenseSurrogate` now takes that explicit path and survives an internal rename the guessing would silently miss. The guessing fallback stays for third-party models (e.g. a raw `torch` module) that cannot implement an archlux protocol.
- **Behaviour change**: freezing an *untrained* `DenseSurrogate` now raises `InvariantViolation` ("fingerprinting an untrained model"). Before, the guessing path hashed only `b3=0.0` and issued a token. Consequently `uq.gestion.DataManagement.for_calibration(token, model=untrained)` now raises `InvariantViolation` instead of `ModelModified`. Pinned by `test_freezing_an_untrained_dense_model_raises`.
- Lives in `types.py`, not `light/protocole.py`, because `uq` may import `types` but not `light`.
- **Skipped, found premature, item 22**: splitting `DenseSurrogate` into model/trainer/serializer objects. A cohesive class, one consumer, no caller blocked by the coupling; the split would move coupling around, not remove it. See `docs/plans/phase-4-design-patterns.md`.
- New tests in `tests/unit/test_substitut_dense.py`.

### Added — PLAN.md phase 4, block 6 (`light`), item 21: `INDICATOR_SENSE` registry

- `types.INDICATOR_SENSE` (`Indicator -> "<=" | ">="`) and `types.indicator_sign` (`-1.0`/`1.0`): replace five `indicator == "ASE"` sign flips (`light/analytique.py` x2, `light/simulateur.py` x2, `light/protocole.py` x1) and two comparison-direction branches (`certify/rapport.py`, `uq/conforme.py`), plus two spots that separately repeated the four-indicator-name list (`light/base.py`).
- Scoped down from the plan's own wording: no `unit`/`range` fields, since nothing in the codebase reads either today. Add them when a real caller needs one.
- New tests in `tests/unit/test_shared_types.py` cover the registry and grep `src` for any remaining `== "ASE"` outside `types.py`.

### Changed — PLAN.md phase 4, block 5 (`solve`): dead legacy path removed, `frank_wolfe` under CC 10, injectable step strategy

- Deleting the legacy cut path (see **Removed** below) brought `frank_wolfe` from CC 32 to CC 28 by deleting dead branches alone.
- `frank_wolfe` (`solve/frank_wolfe.py`) split into `_step_away`, `_line_search`, `_update_weights` and `_final_diagnostics`; now CC 9. Every function in the file is under CC 10.
- New `StepStrategy` protocol (one method, `propose`) and `AwayStepStrategy`, the built-in default: `frank_wolfe` gains an optional `strategy: StepStrategy | None = None` parameter, so a new step rule plugs in without editing `frank_wolfe` itself. The existing `away_steps` flag keeps working unchanged (`None` uses `AwayStepStrategy(enabled=away_steps)`).
- New tests in `tests/unit/test_frank_wolfe.py`: an injected `AwayStepStrategy` matches the `away_steps=` flag bit-for-bit, and a minimal custom strategy is consulted every iteration.
- The complexity ratchet (`tests/test_complexity.py::MAX_VIOLATIONS`) moves from 26 to 25.
- `frank_wolfe(strategy=..., away_steps=False)` emits a `UserWarning`: `away_steps` is ignored when a strategy is injected.
- New `tests/unit/test_frank_wolfe_steps.py`: `_step_away`, `_line_search` and `_update_weights` tested against `docs/formules/frank-wolfe.md`, which now states the away-step `gamma_max = w_a / (1 - w_a)` and the weight update.

### Removed — PLAN.md phase 4, block 5 (`solve`)

- **Breaking (public signature):** `frank_wolfe`'s keyword parameters `cuts`, `rooms` and `ctx` (and the private `_add_cuts` behind them) are removed, without deprecation alias; a call passing any of them now raises `TypeError`. Migration: bake the minimum-area constraints into the polytope beforehand with `archlux.lmo.cuts.inner_area_constraints` (what `archlux.api.legalize` already does) and pass that polytope as `poly`.
- Consequently `Iteration.n_cuts` is now always `0` in traces produced by `frank_wolfe` (the field stays in `Trace`'s schema).

### Changed — PLAN.md phase 4, block 4 (`lmo`): injectable cache, two functions at most CC 10

- `CacheLP` (new, `lmo/solveur.py`): replaces the module-global `_CACHE` dict (keyed by `id(poly)`, no locking) with an explicit, injectable object (`get`/`put`/`take`/`clear`; `maxsize < 1` raises `InvalidInput` (a `ValueError`)). Still keyed by `id(poly)`, safe because each entry holds a strong reference to its polytope. Thread-safety guarantee: `solve` checks the model out of the cache for the whole set-objective / `Solve()` / read-solution sequence and puts it back after, so no two threads ever share one OR-Tools model (a thread finding it checked out builds its own; same answer); concurrent `solve` calls on one shared cache are safe. `solve()` gains an optional `cache: CacheLP | None = None` parameter; a module-level `_DEFAULT_CACHE` keeps existing call sites and `clear_cache()` working unchanged.
- `solve` (`lmo/solveur.py`, was CC 16) split into `_cached_model`, `_solve_model` and `_infeasible_solution`; each at most CC 10 (rank B).
- `_solve_with_area_cuts` (`lmo/cuts.py`, was CC 12) split off `_tighten_if_short`; now under CC 10.
- New `tests/unit/test_cache_lp.py`: `CacheLP` in isolation (empty-start, put/get, clear, eviction beyond `maxsize`, two independent instances not seeing each other), `solve` giving the identical answer regardless of which cache serves it, a warm solve through an injected cache, and a `threading.Barrier`-based test of concurrent warm solves with different objectives on one shared cache (segfaulted before the check-out fix).
- The complexity ratchet (`tests/test_complexity.py::MAX_VIOLATIONS`) moves from 28 to 26.

### Changed — PLAN.md phase 4, block 3 (`geom`): five functions under CC 10, `pavage.py` split

- `deduce_grid` (`geom/pavage.py`, was CC 31) split into `_deduce_lines` (+ `_anchor_outline_vertices`), `_room_bounds`, `_verify_partition`; now an orchestrator, under CC 10.
- `deduce_order` (`geom/graphe.py`, was CC 33) split into `_pairwise_order`, `_outline_envelope`, `_wall_sides_and_groups` (itself split into `_assign_group_sides`, `_group_members`, `_bounding_hull`, `_assign_wall_side_for_group`); now under CC 10.
- `freeze_contacts` (`geom/polytope.py`, was CC 16) split off `_frozen_bounds`; now under CC 10.
- `_coupe_verticale`/`_coupe_horizontale` (`geom/rectilineaire.py`, were CC 14 each): their duplicated GEOS-geometry-type branch and collinear-piece-joining loop factored into shared `_line_pieces`/`_chord_through_pivot` helpers instead of split in place. Both now under CC 10.
- `geom/pavage.py` (745 lines) split by responsibility: `geom/grid.py` (`Grid`, `deduce_grid`, inference helpers) and `geom/grid_repair.py` (consolidation and bounded partition repair); `geom/pavage.py` keeps the tiling constraints and re-exports every public name it served, French deprecated aliases included. Pure move, `results/` byte-identical. Not yet at the exit gate: `_consolider` D(24), `_reparer_partition` C(14), `tiling_constraints` C(13) stay above CC 10 (as do other `geom` functions, e.g. `diagnose`, `overlap_constraints`), and `graphe.py` (625), `polytope.py` (629), `rectilineaire.py` (656 lines) stay above 400 lines — left for later.
- Unit tests for the extracted helpers `_chord_through_pivot` (both axes), `_line_pieces` (GeometryCollection branch) and `_verify_partition`.
- `.gitignore`: `/graphify-out/` becomes `graphify-out/`, ignoring the graphify output directory at any depth.
- The complexity ratchet (`tests/test_complexity.py::MAX_VIOLATIONS`) moves from 33 to 28.
- **Found infeasible, documented, not done**: moving `diagnostic.py` to `data/` (PLAN.md's own block-3 item) hits the same wall as block 2's `ModelTrace`/`Manifest` move — a deprecated shim would need `geom` to import `data`, the wrong direction, and the exemption this needs exceeds the project's cap of 3. See `docs/plans/phase-4-design-patterns.md`.

### Added — PLAN.md phase 4, block 2 (`types`): `legalize_trace`, `vectorize`

- `legalize_trace(plan, ctx, ...) -> (Plan, Trace | None)`: the Frank-Wolfe trace as a return value instead of `Plan.trace`. `legalize(..., trace=True)` still works, now deprecated (warns, points at `legalize_trace`); `None` in classic mode (no Frank-Wolfe pass).
- `archlux.types.vectorize(plan)` and `FIELDS_VECTOR`: the plain `(x, y, w, h)`-per-room encoding, no solver index needed, next to (not replacing) `geom.polytope.vectorize`. `light.jetons.plan_to_vector` now delegates to it instead of duplicating the computation.
- `legalize` and `legalize_trace` share a private body instead of `legalize_trace` filtering the deprecation warning with `warnings.catch_warnings()` (process-wide, not thread-safe); the room-type warning points at the caller of either entry point.
- Migrated four internal test call sites from `legalize(trace=True)` to `legalize_trace(...)`.
- **Found infeasible, documented, not done**: moving `ModelTrace`/`Manifest` into `bench` (PLAN.md's own block-2 item) would make `io.json_io` and `certify.rapport` import `bench`. `test_personne_n_importe_bench` rejects any such import (it never reads `EXEMPTIONS`, and its static check also sees `TYPE_CHECKING` imports), as does the dynamic no-`bench` check: the move needs a change to `bench`'s leaf rule (with an ADR), not exemption budget. See `docs/plans/phase-4-design-patterns.md`.

### Added — PLAN.md phase 4, block 1 (imports and layers): dynamic dependency check

- `tests/test_dependances.py` gets `test_a_fresh_import_loads_only_the_declared_layers`: for every top-level package, a fresh subprocess import is checked against `sys.modules`, a dynamic complement to the existing static AST walk (which cannot see a computed `importlib.import_module` call). Each fresh import also loads every submodule and every `__all__` name, so the lazy facades are actually exercised. A `FORBIDDEN` table encodes each `ARCHITECTURE.md` §5 rule (torch, `lmo`/`light`, `solve`/`active` protocol only, `export`, `data`) and is checked with no transitive closure; no package but `bench` loads `bench`, none loads `torch`. The transitive closure of `AUTORISE` remains only for the coarser declared-layers check.
- `ARCHITECTURE.md` §5 gains an `api ←` line (matching `AUTORISE["api"]`) and states the `feasibility` exception: it reaches `light.protocole` and `uq` only through `api` (`is_feasible` calls `legalize`), never directly, and loads nothing `api` does not.
- `__version__`'s import path confirmed already correct (`_version.py` is a genuine leaf); no change needed.
- This closes PLAN.md phase 4, block 1.

### Added — PLAN.md phase 4, block 1 (imports and layers): lazy certify and light facades

- `archlux.light` and `archlux.certify` are now lazy facades: asking for one name (e.g. `light.Daylight` or `certify.render`) imports only the module that defines it, not every sibling submodule. Verified empirically (`tests/unit/test_lazy_facades.py`, fresh-interpreter subprocess checks) — `light.Daylight` no longer loads `analytique`/`simulateur`; `certify.render` no longer loads `proof`/`borne`.
- `tests/test_dependances.py`'s leaf allow-list gets `importlib` for `_deprecation` (needed by the new lazy resolution, added below).

### Added — PLAN.md phase 4, block 0: complexity and coverage tooling

- `radon` added as a dev dependency; a ratchet test (`tests/test_complexity.py`) tracks the number of radon blocks above cyclomatic complexity 10 (33 today: 32 functions/methods plus the class `Loop`), and fails if it drops without the constant being lowered, lowered block by block until it reaches zero (phase 4's exit gate). Not wired into CI as a hard gate yet — that would fail on every commit until the whole phase is done.
- Branch coverage enabled (`--cov-branch`); the coverage ratchet floor moves from 87.9% to 88.8% (measured with branches counted).
- `docs/plans/phase-4-design-patterns.md`: the phase-4 refactor plan, block by block, with `graphify` (call-graph mapping before an extraction) and `ponytail` (`lite` intensity, a design-time check against over-applying a pattern) verified compatible and scoped for this phase; every block now also sweeps its own files for remaining French-named private helpers (19 found so far) ahead of its structural commits.

### Changed — old keyword names of public functions accepted again, deprecated

- **Renamed keyword parameters of public functions stay accepted** with a
  `DeprecationWarning` until 1.0.0 (ADR 0001 rule 6, applied to parameters; this closes
  the "open decision" of wave 5). Fifty-one functions renamed a keyword with no alias, and
  an old call failed with a bare `TypeError`: `to_ifc(plan, chemin=...)`,
  `verify_exactly(..., fusions=...)`, `snap_to_grid(plan, trame=...)`,
  `render_svg(plan, contour=...)`, `bench.run(..., repertoire=...)`, `holm(p_valeurs=...)`...
  The table was built by comparing every public signature of `b35a3c8` (before the
  rename) with the current one; `tests/unit/test_parameter_aliases.py` pins it. Passing
  the old and the new keyword together raises `TypeError`. Fields and methods of classes
  stay renamed without alias, as stated below. New helper:
  `archlux._deprecation.renamed_parameters`.
- **`legalize(fusions=, pavage=, budget_reparation=)` become `merges=`, `tiling=` and
  `repair_budget=`** (and `deduce_grid(budget_reparation=)` becomes `repair_budget=`),
  old names deprecated. `merges`, not the glossary's former `merged_rooms`: it is the name
  `verify_exactly` and `minimum_area_shares` already give the same tuple. The `pavage`
  column of the published raw CSVs is unchanged; `results/` is byte-identical.
  `InvalidInput.field` for a negative budget now reads `repair_budget`, whichever name the
  caller used.
- The `tiling grid` branch of `Infeasible.relaxable` is tested; `_Problem.minima` is
  read-only; about 200 references to French names in docstrings (Sphinx roles that no
  longer resolved, numpydoc parameter names) and in the current docs name the English
  objects; `CLAUDE.md` no longer lists the `agent-skills` rows both as "routed
  automatically" and "not auto-dispatched", and says the plugin is not in the repository.

### Fixed — review of the English-API stack (PRs #3 to #16)

- **CI was red on every PR of the stack**, and its `qualite` job stopped at mypy, hiding
  the later steps: the surrogates declared `indicator -> str` against the protocol's
  literal; numpy 2.5 changed the arguments of `NDArray[float64]`; the rename tool needs
  Python 3.12 (its tests now run on 3.12+ and check the refusal on 3.11); doctests and
  the guarantee benchmark still used renamed names; `scripts/neutrality.py` was not
  formatted; the identifier guard failed on the export batch. Fixed where each defect
  was introduced, and merged up the stack.
- **Calibration lock**: freezing a `LearnedSurrogate` raised "no hashable weights": the
  fingerprint looked up `weights_fingerprint` only; it also reads `empreinte_poids`.
- **Active learning**: the loop looked up `fit` only, so a surrogate that still defines
  `ajuster` was silently never retrained; it is now retrained, with a
  `DeprecationWarning`.
- `from archlux.export import diagnostiquer` works again (deprecated alias); 16 aliases
  that no test covered are now in `test_function_aliases.py`, and the old
  `archlux.lmo.coupes` module has its own test.
- A malformed schema v1 file raised a bare `TypeError` from the v1 upgrade; it raises
  `InvariantViolation` again, as before schema v2.
- `legalize` names the members to rename when given a surrogate with the pre-0.10 French
  ones (`evaluer -> evaluate`, ...): the protocol methods have no alias.
- Input door: a flat outline is an `InvalidInput`, no longer an internal error; a numpy
  integer is a valid `budget_reparation`; a non-numeric opening position is an
  `InvalidInput`; a `Context` built positionally (whose fields shifted) is refused with
  a hint.
- The non-strict `xfail` on `test_a_saturated_budget_is_not_an_internal_error` is
  removed: it passed everywhere (XPASS) and hid the test's result either way.
- **IFC GlobalIds are stable across renames**: their per-plan salt hashed `repr` of the
  dataclasses, so renaming a class or a field changed every GlobalId of the same plan;
  it now hashes the values only, and a test pins one GlobalId.
- `from archlux.bench import ModeleTrace` works again (deprecated alias).
- `experiments/j7_sd_etiquettes.py` and `j8_visuels.py` read fields renamed in wave 3
  (`plan.murs`, `certificat`, `Glazing.ouvertures`) and would have crashed on the
  corpus.
- The input door reports `regulation.min_width`, not the French field name.
- `json_io.__all__` listed `SCHEMA_VERSION` twice; `.gitignore` follows `results/`.
- **Behaviour change, documented**: the guarantee bench labels methods by class name,
  and derives its bootstrap seed from that label; the rename of the surrogate classes
  therefore changes the `method` column of `raw_results.csv` and the bootstrap
  intervals of `archlux.bench` (no published figure depends on them).
- `results/` regenerated after the renames (statuses `GapNeedsTiling`, English room
  types in the figures) and `SHA256SUMS` updated.

### Remediation — PLAN.md phase 3.9, wave 6 (final step): rename experiences/ and resultats/

- `experiences/` becomes `experiments/`, `resultats/` becomes `results/`; `scripts/resultats.py` becomes `scripts/results.py`, and the Makefile targets follow (`results`, `check-results`, `results-corpus`).
- `src/archlux/bench/run.py`'s output filename `resultats_bruts.csv` becomes `raw_results.csv` (not asserted by any test).
- Historical, dated documents (`AUDIT.md`, `PLAN.md`, `docs/revues/*.md`, `docs/specification/MILESTONE-2.md`, and the older `CHANGELOG.md` entries) keep their old path mentions, as a record of what was written at the time.
- `docs/plans/phase-3-9-english-api.md` marks waves 0–6 done; the parameter-alias question stays open.
- **This closes PLAN.md 3.9's wave 6 and the whole English-API rename plan** (waves 0 to 6). Phase 4 (the design-pattern restructuring) is next.

### Remediation — PLAN.md phase 3.9, wave 6: rename tests/unites and tests/proprietes

- `tests/unites` becomes `tests/unit` (the glossary's own documented target, not `tests/units`); `tests/proprietes` becomes `tests/properties`. Every Python import, doc reference and the `pyproject.toml` comment are updated. `tests/references` needs no rename: the name already reads correctly in English.
- Historical, dated documents (`AUDIT.md`, `PLAN.md`, `docs/revues/*.md`, `docs/specification/MILESTONE-2.md`) are left untouched, as agreed for those tracks.
- Found and fixed along the way: a stale `RapportExport` reference in `src/archlux/types.py` (predates this wave — batch 7 renamed the class but missed this cross-module forward reference), and two glossary table rows whose parenthetical asides put `Plan`/`Manifest`/`Corruption` in backticks in the French column, which made `test_identifiers.py` treat them as banned; reworded without backticks.

### Remediation — PLAN.md phase 3.9, wave 5, seventh batch: export, data and bench

- `archlux.export`, `archlux.data` and `archlux.bench` are English: `ExportReport`, `MSDApartment`, `LoadStatistics`, `Split`, `Corruption.corrupt`, `BenchReport`, `Result`, `Interval`... Old names stay importable with a `DeprecationWarning` until 1.0.0.
- `Corruption`'s Mode values keep their French names (`deplacer`/`elargir`/`retrecir`/`aplatir`): they are recorded in raw results and seeds, so renaming them would change published figures. `Split`'s and `Corruption`'s fields are renamed without alias (fields, not classes — ADR 0001 rule 6).
- Prose of all twenty modules is translated to English and enrolled in the language and identifier guards. `legalize`'s own `fusions`/`pavage`/`budget_reparation` parameters are untouched (still the open decision; since renamed, see above).

### Remediation — PLAN.md phase 3.9, wave 5, sixth batch: uncertainty, active learning and orientation

- `archlux.uq`, `archlux.active` and `archlux.orient.circulaire` are English: `ConformalCalibrator`, `DriftReport`, `DataManagement`, `CalibrationToken`, `ActiveReport`, `RandomStrategy`, `RegressionResult`, `dominant_direction`... Old names stay importable with a `DeprecationWarning` until 1.0.0.
- `CalibrationToken` fields (`empreinte_poids`, `horodatage_gel`) and its `verifier` method, and `DataManagement`'s `pour_entrainement`/`pour_test`/`pour_calibration` methods, are renamed without alias (fields and methods, not classes/functions — ADR 0001 rule 6).
- Prose (docstrings, comments, messages) of all eight modules is translated to English and enrolled in the language and identifier guards.

### Remediation — PLAN.md phase 3.9, wave 5, fifth batch: light modules (rename only)

- `SubstitutAnalytique`, `SubstitutAppris`, `SubstitutDense`, the token helpers, `facteur_lumiere_jour`, `valider_gradient`, `Indicateur`... are English (`AnalyticSurrogate`, `plan_to_tokens`, `daylight_factor`, `validate_gradient`, `Indicator`). Old names stay importable with a `DeprecationWarning` until 1.0.0. Methods `ajuster`, `sauver`, `n_parametres` become `fit`, `save`, `n_parameters` without alias.
- `test_a_saturated_budget_is_not_an_internal_error` is marked `xfail(strict=False)`: renaming inside it changed its derandomized seed and exposed a latent defect (a saturated budget can leave a 4e-9 m² overlap that the exact proof rejects after an earlier test warmed the LP cache). Not caused by the rename; to fix in phase 4.

### Remediation — PLAN.md phase 3.9, wave 5, fourth batch (part 2): English prose of geometry and LMO

- Docstrings, comments and messages of `geom.{graphe,polytope,pavage,rectilineaire,diagnostic}`, `lmo.solveur` and `lmo.cuts` are English, and the seven modules are enrolled in the language and identifier guards.
- `SolutionLP` becomes `LPSolution` (deprecated alias kept). Parameters `duaux`, `pieces` and `a_min` become `duals`, `rooms` and `min_area` in the solver and cut functions (no alias, as for fields; deprecated keyword aliases added since, see above).
- Runtime labels of the `origins` (`separation horizontale…`, `trame x#…`) stay French for now: `certify.dual` parses them.

### Remediation — PLAN.md phase 3.9, wave 5, fourth batch: geometry and LMO names (rename only)

- Public functions, classes and fields of `geom` (`graphe`, `polytope`, `pavage`, `rectilineaire`, `diagnostic`), `lmo.solveur`, `lmo.cuts` and `export.pathologie` are English (`solve`, `build_polytope`, `RelativeOrder`, `Cut`, `Polytope.bounds`, ...).
- The French function and class names stay importable with a `DeprecationWarning` until 1.0.0; `archlux.lmo.coupes` is a module shim for `archlux.lmo.cuts`. Fields are renamed without alias.
- The prose of these modules is translated in the next commit. Neutrality fingerprints are unchanged.

### Remediation — PLAN.md phase 3.9, wave 4, step 2: JSON schema v2

#### Changed — file format (pre-1.0)
- **`Plan.to_json` writes schema v2**: English keys (`outline`, `rooms`, `walls`,
  `openings`, `certificate`, `load_bearing`, `wall_id`, `relative_width`, `geometry`,
  `valid`, `gaps`, `duals`, `manifest`, `seed`...) and English room types.
  `SCHEMA_VERSION` is `"2"`. **A file written by this release cannot be read by an older
  one**: v1 files are still read, v2 files are not readable before this release.
- **`Plan.from_json` reads v1 and v2.** A v1 file is converted by the explicit
  `archlux.io.json_io.upgrade_v1` (keys and the six French room types), then read as v2;
  loading and saving a v1 file converts it. An unknown version is refused and the message
  says `'2'` or `'1'` are accepted.
- New `archlux/io/plan-v2.schema.json` (the v1 schema stays, for reading tests); the
  reference page `docs/reference/schema-json.md` is rewritten in English for v2, with the
  v1 to v2 key table. Reader error messages that named French keys now name the v2 keys.
- The `json` neutrality fingerprint was recorded again (the text changed on purpose); the
  `geometry` fingerprint did not move: the plans mean the same.

### Remediation — PLAN.md phase 3.9, wave 4, step 1: English room types

#### Changed — data values (pre-1.0)
- The room types are English in memory: `sejour` is `living_room`, `chambre` is `bedroom`,
  `cuisine` is `kitchen`, `sdb` is `bathroom`, `wc` is `toilet`, `couloir` is `corridor`.
  `Regulation.min_areas` keys, the surrogate token encoder, the synthetic corpus and the SVG
  palette follow. **Code that builds `Room(type="sejour")` or a `Regulation` keyed by the
  French names must change**: an unknown type gets no minimum area (a warning says so).
- Schema v1 files are unchanged: the reader maps the six French values to the English ones
  and any other type passes through, the writer maps them back, so the written JSON is
  byte-identical (neutrality fingerprints unchanged). Schema v2 comes in the next step.

### Remediation — PLAN.md phase 3.9, wave 5, third batch: the surrogate protocol and the JSON module

#### Changed — API (pre-1.0)
- **Surrogate protocol**, deprecated aliases until 1.0.0 for the classes: `Substitut` is
  `Surrogate`, `Baies` is `Glazing`, `SubstitutParPiece` is `PerRoomSurrogate`. **The
  methods and the keyword of the protocol change, with no alias**: `evaluer()` is
  `evaluate()`, `incertitude()` is `uncertainty()`, `indicateur` is `indicator`,
  `evaluer_pieces()` is `evaluate_rooms()`, the keyword `baies=` is `glazing=`,
  `Glazing.murs`, `ouvertures`, `vide` are `walls`, `openings`, `empty`, and
  `WrapsSurrogate.substitut` is `surrogate`. A user-written surrogate must rename its
  methods: `isinstance(x, Surrogate)` checks them, and `legalize` raises `TypeError` for an
  object that still has the French ones.
- **`archlux.io.json_io`**, aliases until 1.0.0: `charger` is `load`, `ecrire` is `write`,
  `vers_dict` is `to_dict`, `depuis_dict` is `from_dict`, `manifeste_vers_dict` is
  `manifest_to_dict`, `VERSION_SCHEMA` is `SCHEMA_VERSION`. The messages of the reader
  and the writer are in English.
- The JSON keys stay those of schema v1 and, deliberately, so does the key `indicateur`
  inside the `.npz` archives of saved surrogates: models saved before this change still
  load. (A token rename had changed it silently; a test caught it.)

### Remediation — PLAN.md phase 3.9, wave 5, second batch: English prose of the public core

#### Changed
- `types`, `api`, the package root, `feasibility`, `certify.rapport` and `certify.borne`
  are fully in English: docstrings, comments, error messages.
- **The text of the certificate report is in English**: `GEOMETRY`, `Overlap`, `Gaps`,
  `verified`, `NOT EVALUABLE`, `[PREDICTION: coverage 90 %]`, decimal point instead of
  decimal comma. Code that matches the French text of `Certificate.report()` must change;
  documentation and tests were updated.
- Parameters: `build_bound(value, calibration, drift, *, uncertainty, regime)` (was
  `valeur`, `derive`, `incertitude`), `is_feasible(program, ...)` (was `programme`),
  `Plan.to_svg(path, title=...)`, `translate_duals(..., threshold=...)`.
- `tests/test_doctests.py` runs the `>>>` examples of every module: six examples had
  rotted after the renames (`Piece(...)`, `pieces=`) and were repaired.

### Remediation — PLAN.md phase 3.9, wave 5, first batch: public methods and functions

#### Changed — API (pre-1.0)
- Functions and one class, deprecated aliases until 1.0.0: `rendre` is `render`,
  `construire_borne` is `build_bound`, `traduire_duaux` is `translate_duals`,
  `CertificatFaisabilite` is `FeasibilityCertificate` (method `expliquer()` is `explain()`,
  no alias).
- Methods and fields, **no alias**: `Room.aire` and `centre` are `area` and `center`,
  `Wall.longueur` is `length`, `Opening.segment_absolu()` is `absolute_segment()`,
  `Plan.ids_pieces` is `room_ids`, `Certificate.rapport()` is `report()`,
  `Verdict.faisable` and `certificat` are `feasible` and `certificate`, and
  `FeasibilityCertificate.origines`, `certificat_farkas` are `origins`, `farkas_certificate`.

### Review follow-ups (after waves 0 to 3)

#### Fixed
- `python -W error::DeprecationWarning` no longer crashes when importing `legalize`: the
  OR-Tools import, whose SWIG bindings emit their own `DeprecationWarning`s and crash the
  interpreter when they are errors, is shielded in `lmo.solveur`. archlux's own modules
  raise no `DeprecationWarning`.

#### Changed — internal, no behaviour change
- `legalize` (cyclomatic complexity 22, 69 statements) is split into a private `_Problem`
  (the plan, its context and its domain) and five steps: options check, problem building,
  refusal, classic result and light optimization. `legalize` itself is now a short pipeline
  (PLAN.md phase 4, block `api`, done early). The neutrality fingerprints are unchanged.

### Remediation — PLAN.md phase 3.9, wave 3: English field names (in progress, no alias)

#### Changed — API break (pre-1.0, clean break: no deprecated alias for fields)
- Batch 3a, the 16 field names that no other class shares: `Wall.porteur` is
  `load_bearing` and `epaisseur` is `thickness`; `Opening.mur_id`, `largeur_rel`,
  `hauteur_allege`, `hauteur_linteau` are `wall_id`, `relative_width`, `sill_height`,
  `head_height`; `Structure.murs_porteurs` and `poteaux` are `load_bearing_walls` and
  `columns`; `Regulation.aires_min` is `min_areas`; `GeometricProof.chevauchement`, `jours`,
  `surfaces_ok`, `structure_preservee`, `deplacement_max` are `overlap`, `gaps`,
  `areas_ok`, `structure_kept`, `max_displacement`; `PerformanceBound.borne_sup` is `upper`;
  `Certificate.geometrie` is `geometry`. Constructor keywords change with them.
- Batch 3b, type-guided (`scripts/rename_field.py`): `Plan.pieces`, `murs`, `ouvertures`,
  `contour`, `certificat` are `rooms`, `walls`, `openings`, `outline`, `certificate`;
  `Context.referentiel`, `programme`, `contour` are `regulation`, `program`, `outline`.
  `InvalidInput.field` labels follow (`rooms[a].w`, `context.outline`...).
- Batch 3c, type-guided: `Regulation.largeur_min` and `a_min()` are `min_width` and
  `min_area()`; `GeometricProof.valide` is `valid`; `PerformanceBound.indicateur`, `valeur`,
  `borne_inf`, `couverture` are `indicator`, `value`, `lower`, `coverage`;
  `Certificate.duaux`, `manifeste` are `duals`, `manifest`; `Manifest.horodatage`, `graine`,
  `empreinte_donnees`, `decoupage`, `environnement`, `parametres`, `modele` are
  `timestamp`, `seed`, `data_fingerprint`, `split`, `environment`, `parameters`, `model`;
  `ModelTrace.poids` is `weights_fingerprint` (also the key of `ModelTrace["..."]`).
  Wave 3 is complete: no French field name is left on the model types.
- The JSON files keep their schema v1 keys (`"porteur"`, `"jours"`...): only the Python
  names moved, so old files still load and the written JSON is byte-identical.

### Remediation — PLAN.md phase 3.9, wave 2: English model classes

#### Changed — API (pre-1.0; the old names keep working, deprecated until 1.0.0)
- `Piece` to `Room`, `Mur` to `Wall`, `Ouverture` to `Opening`, `Contexte` to `Context`,
  `Referentiel` to `Regulation`, `Certificat` to `Certificate`, `PreuveGeometrique` to
  `GeometricProof`, `BornePerformance` to `PerformanceBound`, `Manifeste` to `Manifest`,
  `ModeleTrace` to `ModelTrace`. The old names are the same objects, served with a
  `DeprecationWarning` by `archlux.types` and (for the eight it exports) by `archlux`.
- `archlux.bench.Manifest` was an alias of the manifest class: it is now that class itself
  under its new name, and the duplicate is gone.
- Fields keep their French names until wave 3 (`Plan.pieces`, `Wall.porteur`...).
- The output of `legalize` on the neutrality corpus is byte-identical to before.

### Remediation — PLAN.md phase 3.9, wave 1: English exceptions

#### Changed — API (pre-1.0; the old names keep working, deprecated until 1.0.0)
- Exception classes: `OrdreIncoherent` to `InconsistentOrder`, `SeparationManquante` to
  `MissingSeparation`, `Infaisable` to `Infeasible`, `InvariantViole` to
  `InvariantViolation`, `CalibrationVerrouillee` to `CalibrationLocked`, `ModeleModifie` to
  `ModelModified`, `SubstitutInvalide` to `InvalidSurrogate`. The old names are the same
  objects (`except Infaisable` still catches), served with a `DeprecationWarning` by
  `archlux` and `archlux.erreurs`.
- Module `archlux.erreurs` is now `archlux.errors`; the old path is a shim that forwards
  every name, old and new, with a warning.
- **Attributes, no alias** (clean break): `InconsistentOrder.axe` is `axis`,
  `MissingSeparation.paire` is `pair`, `Infeasible.certificat_farkas` is
  `farkas_certificate` and `Infeasible.origines` is `origins` (constructor keywords too).
- Exception messages and docstrings are in English (`invariant violated: ...`,
  `horizontal cycle: a -> b`, `no separation between a and b`).
- The output of `legalize` on the neutrality corpus is byte-identical to before.

### Remediation — PLAN.md phase 3.9, wave 0: tooling for the English API (no rename yet)

#### Added (development tooling, no change for library users)
- `archlux._deprecation.lazy_aliases`: one helper builds the lazy deprecated aliases of a
  module; the four hand-written copies (`certify`, `certify.preuve`, `light`,
  `light.simulateur`) use it, with unchanged messages and behaviour.
- `scripts/rename_identifiers.py`: renames identifiers by token (strings and comments
  untouched), refuses names several classes define, and proves each rename by swapping the
  names back and comparing the syntax trees.
- `scripts/neutrality.py` and `tests/test_neutrality.py`: 240 legalizations of a fixed
  corpus, fingerprinted (schema v1 JSON, and a name-free geometry fingerprint); a rename
  must keep them identical. Strict on the platform that recorded the reference.
- `tests/test_identifiers.py`: migrated modules contain no French identifier; the banned
  terms are read from `docs/glossary.md`.
- Glossary: exception names, the fields of the model types and three parameters.
- Plan: `docs/plans/phase-3-9-english-api.md`.

### Remediation — PLAN.md phase 3, slice G: keyword-only types and light defaults (3.6)

#### Changed — API break (pre-1.0)
- `Piece`, `Mur` and `Ouverture` are keyword-only: `Piece("a", "sejour", 0, 0, 6, 9)`
  swapped `x, y, w, h` without a word. Use `Piece(id="a", type="sejour", x=0, y=0, w=6,
  h=9)`. `Plan` keeps its positional order.
- `Contexte.contour` is keyword-only and optional. **Positional `Contexte(structure,
  orientation, contour, referentiel)` calls break**: `referentiel` is now the third
  positional field; pass `contour=` by keyword.

#### Added
- `Plan(pieces=...)` is enough: `murs`, `ouvertures` and `contour` default to `()`.
- The outline no longer has to be given twice: `legalize` uses `Contexte.contour`, or the
  plan's when the context has none (the context's wins when both are given). Neither:
  `InvalidInput` naming `contour` and saying to give `Contexte.contour` or `Plan.contour`.
- Migration: about 270 constructions in `src/`, tests, `experiences/` and the docs were
  named mechanically (an AST rewrite, then the full suite).

### Remediation — PLAN.md phase 3, slice F: shared types (3.8)

#### Added
- `archlux.types.Indicateur`: the `Literal["sDA", "ASE", "UDI", "vue"]` written in seven
  places, now defined once. `Substitut.indicateur` returns it instead of a bare `str`.
- `archlux.arrays.VecteurF` (`NDArray[np.float64]`), a leaf module, used in place of
  `np.ndarray` in the numerical core: `geom.polytope`, `lmo`, `solve`, `light.protocole`,
  `api`, `certify.dual` and `certify.farkas`. **Limit**: mypy 1.19 with numpy 2.4 does not
  compare dtypes, so it documents the intent and is enforced only by dtype-aware checkers.
  The other ~120 `np.ndarray` of `src/` are left as they are: converting them buys nothing
  until a checker enforces the alias.

#### Fixed
- Type checkers now see `archlux.light`, `archlux.feasibility` and `archlux.legalize`
  (`TYPE_CHECKING` imports in `archlux/__init__.py`); `archlux.bench` stays dynamic, because
  no module may import it (ARCHITECTURE.md §5). Since the lazy `legalize` (slice E),
  `archlux.__getattr__` was typed `object`, which made `ax.feasibility.is_feasible` a mypy
  error: this restores it.

### Remediation — PLAN.md phase 3, slice E2: readable dual diagnostic (3.12)

#### Changed — the DIAGNOSTIC section of the certificate (`Certificat.duaux`)
- The rows of the L1 epigraph (`ecart plus/moins ...`) are no longer reported: they are
  solver artefacts, not constraints of the brief.
- Labels are business wording (`load-bearing wall p1 at x = 6 m: room chambre stays to the
  right of it`) instead of internal ones (`load-bearing p1: chambre right of 6`); a label
  that is not recognised is shown unchanged.
- The price is given for a 10 cm relaxation, with its unit: metres of total displacement in
  classic mode; in performance mode (`objective=` given) a change of the **predicted**
  indicator, said to be a surrogate prediction and not a guarantee. `traduire_duaux` takes
  `objective` and `step_m`. The stored raw price and the JSON schema are unchanged.
- Known limit: the area cuts and the tiling equalities are still not dualised, so a price
  is never given in m² (AUDIT.md §3 n°9 asked for it): it needs those rows in the
  duals, which is a solver change.

### Remediation — PLAN.md phase 3, slice D2: no bare `ValueError` (3.3)

#### Changed — error types (behaviour change, refusals only)
- The remaining `ValueError`s raised by the library are `InvalidInput` (still catchable as
  `ValueError`), with the offending `field` and English messages: `orient.circulaire`
  (`encode`, `regression_circulaire_lineaire`, `stratifier`, empty orientation lists),
  `export.svg.planche`, `geom.diagnostic.diagnostiquer` and `light.jetons.permuter_pieces`.
- `data.chargeurs` no longer swallows every exception when reading a WKT: an unreadable
  WKT (`shapely.errors.ShapelyError`, `TypeError`) rejects the apartment, anything else
  is a bug and propagates.
- `tests/unit/test_typed_errors.py` fails on any new `raise ValueError`, `raise Exception`
  or `except Exception` in `src/archlux`.

### Remediation — PLAN.md phase 3, slice E: lazy `legalize` (3.13)

#### Changed — import time
- `import archlux` takes about 45 ms instead of 1.1 s: `archlux.legalize` is resolved on
  first use (module `__getattr__`, like `light`, `bench` and `feasibility`), so the import
  of `numpy`, `scipy.sparse`, `shapely` and `ortools` moves to the first `legalize` call or
  attribute access. `from archlux import legalize` and `archlux.legalize` are unchanged.
  The cost of *using* the library is the same; only merely importing it got cheaper.
  Covered by `tests/unit/test_import_cost.py` (no solver dependency loaded, under 0.5 s).

### Remediation — PLAN.md phase 3, slice D: exports on the model (3.11)

#### Added
- `Plan.to_dxf(path)`, `Plan.to_ifc(path, validate=True)` and `Plan.to_svg(path, titre=,
  walls=)`, taking `str` or `Path`. `archlux.export.render_svg` exposes the SVG renderer.
  ADR-9: a third nominal exemption for `types` (local import of `archlux.export`).

#### Fixed
- `export.to_dxf(plan, "a.dxf")` failed on a `str` (`'str' object has no attribute
  'write_text'`): the path is now coerced, as `to_ifc` already did.

### Remediation — PLAN.md phase 3, slice C (started): `is_feasible` and import time (3.10, 3.13)

#### Fixed
- `is_feasible` no longer raises on a feasible program whose proposal has a gap (it retries
  with the rooms forced to tile the outline, and answers with a `Verdict`); a malformed
  program raises `InvalidInput`. `CertificatFaisabilite.scope` carries the restrictions
  beyond the relative order (load-bearing sides, tiling grid), as `Infaisable.scope` does.

#### Changed — import time
- `import archlux` takes about 1.1 s instead of 2.8 s: `networkx`, `scipy.stats`,
  `scipy.special` and `structlog` are imported on first use. The remaining cost is
  `numpy`, `scipy.sparse`, `shapely` and `ortools`, moved out of the import by slice E.
- The OR-Tools `MPSOLVER_ABNORMAL` lines on stderr came from non-finite inputs reaching the
  LP; those are now refused at the door. An LP-infeasible probe (70 m² asked of a 108 m²
  outline split 8 + 8 m wide) printed nothing; other cases were not searched.

### Remediation — PLAN.md phase 3, slice B: coherent types (3.2, 3.7)

#### Changed — construction now refuses incoherent values (`InvalidInput`)
- `PreuveGeometrique`: `valide=True` with an overlap, a gap, a failed area or structure
  check or any violation; a negative or NaN `deplacement_max` (`inf` stays allowed).
- `Ouverture`: `s` outside `[0, 1]` or `largeur_rel` outside `]0, 1]`.
- Not in `Piece`, `Mur` or `Orientation`: they are built in loops of the solver, and the
  proof must be able to *report* a malformed room (ADR-6). Their values are checked once,
  at the door of `legalize`.
- The JSON reader checks ranges on the raw data before building, so a file with several
  out-of-range values still reports all of them together.
- `Plan.trace` is excluded from equality and hash: `hash(plan)` no longer fails on a
  traced plan, and two plans differing only by their trace are equal.

### Remediation — PLAN.md phase 3, slice A: the door of `legalize` (3.1, 3.3, 3.4, 3.5)

#### Added
- `InvalidInput` (subclass of `ArchluxError` and `ValueError`, exported by `archlux`):
  a malformed argument, with the offending `field` and a hint. New leaf module
  `archlux.validation.validate_inputs`, called once at the top of `legalize`.
- `UserWarning` when a room type is absent from `referentiel.aires_min` (only when the
  regulation lists thresholds): a typo such as `"sejuor"` silently removed the minimum
  area of the room.

#### Changed — error types (behaviour change, refusals only)
- Before, a negative or `nan` width, duplicate room ids, a plan without room, a negative
  or `nan` budget all surfaced as `InvariantViole` (an internal-bug exception) or as an
  LP status; a string coordinate raised a bare `TypeError`. All raise `InvalidInput`.
  A plan with a gap and `pavage=False` now raises `GapNeedsTiling` (subclass of
  `UnsupportedInput`, exported with `GridNotRecoverable`): its message says to rerun with
  `pavage=True`; the gap is read from the proof's flags, never from its text. Valid
  inputs are unaffected. The two `ValueError`s about `calibration` are now `InvalidInput`
  (still catchable as `ValueError`).

### Remediation — PLAN.md phase 2 (in progress): milestone reviews

#### Fixed — IFC export (export behaviour change)
- **No IFC reader had ever opened an exported file**, and ifcopenshell's validator
  rejected every one: GlobalIds written as 22 hexadecimal characters instead of IFC
  base 64, `IfcOwnerHistory` with `ChangeAction = ADDED` and no date, `Curve2D`
  footprints made of 3D points, openings voiding no element. `validate=True` only meant
  that archlux's own pathology check passed.
- **Every wall was drawn shifted by its first end** (placed at `a`, axis from `a` to
  `b` in that frame).
- All fixed: GUIDs are IFC base 64 (still deterministic, labels prefixed by entity kind
  so a room and a wall of the same id no longer share one), `IfcRelVoidsElement` links
  each opening to its wall, and an opening on a wall absent from the plan is a new
  pathology, `ouverture_orpheline`. 90 of 90 repaired plans pass ifcopenshell (0 of 90
  before). `ifcopenshell` joins the `dev` extra; `tests/unit/test_ifc_validation.py`.
- After review: GlobalIds are salted with the plan geometry, so two different plans
  never share one (labels alone gave two flats with the same room ids the same
  `IfcSpace` ids); one plan still always gets the same ids.

#### Fixed — correlated seeds in active learning (AUDIT.md Q-M5)
- `active.Loop` drew selection and training seeds as `seed + cycle`: the campaign of
  seed 17 at cycle 1 replayed the campaign of seed 18 at cycle 0. It now uses named
  sub-seeds (`selection/k`, `fit/k`, `split`). Campaign results change.
- New leaf module `archlux.seeds` (`derive`), importable by every layer;
  `bench.graines.deriver` and `data.synthese` use it (same derivation, same values).

#### Added — published JSON schema and library functions from the experiments
- `archlux/io/plan-v1.schema.json` (JSON Schema 2020-12), shipped in the wheel, tested
  against the writer and the reader; documented on the schema page.
- `geom.polytope.decision_vector`, `data.synthese.two_room_vectors` and
  `two_room_plan`, `uq.fiabilite.measure_coverage` and `CoverageReport` (AUDIT.md M12:
  code the experiment scripts had to repeat). A coverage comes with its Clopper-Pearson
  interval (`ARCHITECTURE.md` §7: never a bare scalar); inputs are validated up front.
- `SubstitutInvalide.report`: the failed `RapportGradient`, so a failed check is
  recorded instead of parsed from the message.

#### Changed — milestone reviews (docs/revues, ADR 0002)
- Nine reports, criterion as written → replayed → result → decision. Milestone 4's
  gradient checkpoint is **reopened** (it passed at south only, where it was measured);
  milestone 5 gets a width criterion it does not meet (4 to 5 target standard
  deviations); "enough for a first paper" (J2) and "active loses" (J6) are withdrawn;
  milestone 9 is suspended until phase 6.1. `MILESTONE-2` to `-6.md` point to them.
- Acceptance criteria replayed as written: `test_milestone2_as_written.py`,
  `test_milestone3_as_written.py`, and the milestone 4 checkpoint as a strict `xfail`.
- Experiments rewritten in English, under 50 lines, byte-stable (no timing column):
  `j2_validity`, `j3_orientation`, `j4_gradient`, `j5_coverage`, `j6_active`,
  `j6_ifc`, `j7_msd_repair`, `j7_msd_summary`, `j7_msd_idempotence`; the scripts and
  results they replace are removed. `make resultats` (or `python scripts/resultats.py`)
  regenerates the synthetic figures and `resultats/SHA256SUMS`; `make check-resultats`
  compares; `make resultats-corpus MSD=... HD=...` runs the corpora.
  `tests/test_experiments.py` runs every script.
- The published 93.9 % of milestone 7 falls back on plain `legalize` after **any**
  refusal of `pavage=True`; the rule its text described gives 93.5 %.
- The published milestone 4 MAEs (0.0175 and 6.4007) do not reproduce with the shipped
  code: the same script gives 0.3272 and 41.8926 today.
- Experiments derive every seed by name (`archlux.seeds.derive`), no more `seed + k`.
- The JSON schema no longer requires non-empty ids, as the reader does not (phase 3.1).

### Remediation — PLAN.md phase 1 (exit gate passed on 2026-09-25)

#### Fixed — final review of phase 1 (certificate behaviour change)
- **A refusal proved more than it said.** The Farkas certificate is about the domain
  `legalize` built, with the load-bearing sides, the fused-room seams, the tiling grid
  and the budget, not about the relative order alone. `Infaisable.scope` names these
  restrictions; `Infaisable.relaxable` names the tiling grid or the budget when
  `legalize` without it finds a plan that passes the exact proof for the same order.
  The message is now in English: "infeasible for this relative order with ...".
  After review, an optimal LP without the restriction is no longer enough: it could
  keep a gap or miss an area (70 false "without budget" claims in 134 refusals).
- `certify.proof.verify_exactly` establishes nothing on a room with a non-finite or
  non-positive dimension (every predicate reported as not holding, with the room
  named), and `max_displacement` returns `inf` when a difference is NaN: `max()`
  dropped it and a budget was reported kept against an undefined reference.
- `geom.graphe.deduire_ordre(..., groups=)`: each member of a fused room keeps its own
  side of a load-bearing wall unless two of them take opposite sides; only then does
  the group share the side of its bounding box (`OrdreRelatif.shared_sides`). Forcing
  the bounding-box side on every member moved a foot that did not touch the wall. A U
  wrapped around the end of a partial wall may still be refused, never accepted across.
- Lint, mypy (1.x and 2.x) and the `Substitut` protocol test pass on Python 3.11 to
  3.13 (`__protocol_attrs__` only exists from 3.12).

#### Added — phase 1 exit gate
- `ARCHLUX_GATE_EXAMPLES=2000` runs the guarantee properties on 2000 Hypothesis
  examples (60 by default); the central property also draws a budget and checks it
  with the independent checker. At 2000 examples, Frank-Wolfe closed the 1 cm step of
  an L: allowed by the non-strict order of `overlap_constraints`, the property now
  says so, and the case is pinned by a unit test.

#### Changed — documentation in English (batch 1.8, track E batch E3)
- `ARCHITECTURE.md`, `CONTRIBUTING.md`, `AGENTS.md` and `CLAUDE.md` translated; they
  join the English allowlist of `tests/test_language.py`.

#### Fixed — load-bearing walls (batch 1.1, certificate behaviour change)
- **The structure predicate verified nothing.** It compared each load-bearing wall with
  itself; walls are not decision variables, so it was always true and a room could
  cross a load-bearing wall under a certificate reading "structure preserved: yes"
  (benchmark baseline: 35 false certificates out of 200 in performance mode).
  `certify.preuve` now rejects any room whose interior contains a stretch of a
  load-bearing wall, oblique walls included.
- **The solver now keeps every room on its side of every load-bearing wall**, treated
  as a fixed obstacle: `deduire_ordre(plan, structure=...)` reads the side from the
  proposed plan (`OrdreRelatif.porteurs`, `WallSide`) and `construire_polytope` adds one
  linear row per room and wall. Classic, tiling and performance modes all inherit it.
- A plan no longer has to repeat the structure in `plan.murs`; a declared wall of the
  same id must still match it.
- After review: the side kept is the half-plane the room penetrates **least** among
  those with room before the outline. A room overflowing the end of a partial wall by
  1 cm is moved 1 cm past the end, no longer sent across the wall (false refusals:
  7 of 200 in the partial-wall benchmark mode). Zero-length walls are ignored and
  nearly axis-aligned walls (noise below 1e-7 m) are accepted.
- `export.svg.rendre/comparer/planche` take `walls=` to draw the load-bearing structure
  even when the plan does not repeat it.

#### Fixed — minimum areas in performance mode (batch 1.2)
- **Frank-Wolfe went below minimum areas.** It mixed a valid start with vertices of an
  *outer* approximation of `w h >= a` (tangent cuts), so iterates could break the
  minimum; `legalize` then raised `InvariantViole` (benchmark: 167 of 200 in
  performance mode). It now works on an **inner** polyhedral approximation
  (`lmo.coupes.inner_area_constraints`: chords of the hyperbola around the start),
  included in `{w h >= a}`: every iterate keeps every minimum area. Nodes follow
  1.1^k, k = -24..24 (width 0.10 to 9.85 times the start), so each chord asks for at
  most (r-1)^2/(4r) = 0.23 % of extra area. Against a 235-node reference grid on the
  200 benchmark scenarios: median 0.9985 of the reference gain, >= 0.95 of it in 96 %
  of scenarios, +4 ms median.
- After review: nodes are no longer filtered by the variable bounds, which froze the
  width of a room whose height a contact had fixed (no gain in 7 of 120 scenarios); a
  start below a minimum area by more than the proof tolerance is refused.
- Frank-Wolfe no longer needs tangent cuts, which disabled the LP warm start.
- New performance budget with tight minimum areas (15 rooms: about 50 ms of 500), and a
  scaling test at 15, 50 and 100 rooms (all used to raise `InvariantViole`).
- Property test: every Frank-Wolfe iterate passes the independent checker.
- `api._coupes_surface_plan` removed: no longer needed. The tangent-cut path of
  `frank_wolfe` has no caller left and is documented as legacy.

#### Fixed — infeasibility is named, checked, and never inferred from tightened bounds (batch 1.5c)
- The Farkas auxiliary problem relaxes the equalities of `A_eq` too, and every equality
  carries a label (`Polytope.origines_eq`): 68 of 200 noisy benchmark plans were
  refused with "origines non renseignees"; they now name their conflicting constraints
  (tiling rows, frozen contacts). New `SolutionLP.certificat_farkas_eq`.
- `certify.farkas.verify_infeasibility` checks a certificate in exact rational
  arithmetic; `Infaisable.verified` and `CertificatFaisabilite.verified` report it, and
  the messages say "infeasible for this relative order". 88 of 89 benchmark
  certificates verify; a forged or feasible one never does.
- The area cutting loop no longer concludes "infeasible" on bounds it tightened itself
  (8 benchmark cases); it solves the original domain first.
- Without a certificate, `legalize` no longer lists every constraint as conflicting.

#### Changed — typed refusal for an unrecoverable tiling grid (batch 1.5c)
- `deduire_trame` raises `GridNotRecoverable` (an `UnsupportedInput`) instead of
  `InvariantViole` when the plan is too far from a tiling: an input limit, not an
  internal error. Experiments classified it by reading the message text; they now
  catch the type. The benchmark separates `refused_unsupported` from
  `refused_invariant`.

#### Changed — documentation aligned with the code (batch 1.8, track E batch E2)
- `README.md` rewritten in English. Its first paragraph states the regime: 93.9 % of
  corrupted MSD plans repaired (`resultats/j7_reparation.md`), about 20 % of
  HouseDiffusion outputs (`resultats/j8_generation.md`), figures measured before batch
  1.1 and to be measured again. Every example uses the current API and is executed by
  `tests/docs/test_examples.py`; every README line of the AUDIT.md §5.8 table is fixed.
  The Pareto front and non-Manhattan geometry move to the roadmap. A short,
  non-normative `README.fr.md` is added.
- `ARCHITECTURE.md` §1, 2, 3, 9, 11 match the code (one relative order, shipped
  surrogates, deterministic but not pure layers, what the budget tests measure, current
  tree); false statements of `Project_Architecture_Blueprint.md` are fixed.
- `light.SimulateurExact` is renamed `light.SplitFluxOracle`: a frozen closed-form
  split-flux oracle, neither a simulation nor ground truth. `SimulateurExact` and
  `ExactSimulator` remain as deprecated aliases (`DeprecationWarning`) until 1.0.0.

#### Fixed — L-shaped rooms keep their shape and their area (batch 1.7)
- Fusion equalities used to glue only the shared edge line, so the sub-rectangles of
  an L could slide along it and the L could become a T, a Z, or split.
  `geom.rectilineaire.etendre_fusions` now also keeps, on the orthogonal axis, the
  order of the sub-rectangle ends (aligned ends stay aligned) and a minimum
  shared-edge length (`overlap_constraints`; `legalize` passes
  `referentiel.largeur_min`).
- The minimum area of a fused room applies to the union of its sub-rectangles, not to
  each of them: `certify.proof.verify_exactly(..., fusions=)` checks it on the
  edge-connected union, and the solver gives each sub-rectangle a proportional share of
  the room minimum (`minimum_area_shares`, new `minima=` keyword of
  `lmo.coupes.resoudre_avec_surfaces`, `surfaces_violees` and
  `inner_area_constraints`). The shares are conservative: a false refusal is possible,
  a false certificate is not. New keyword-only parameters, defaults unchanged.

#### Fixed — review of batches 1.7 and 1.8
- **A load-bearing wall on the seam of an L room was certified.** The proof and the
  checker tested each sub-rectangle alone, and the order gave each sub-rectangle its own
  side of every wall, so the solver could widen the bar of an L until its seam sat on
  the wall: the kitchen was cut in two under a valid certificate. The proof tests a
  fused room as one interior (union of its parts), the checker tests the seams, and
  `geom.graphe.deduire_ordre(..., groups=)` gives all the parts of a fused room the side
  of their bounding box (exact for the union; it may refuse an L wrapped around the end
  of a partial wall, never accept a crossing).
- The proof checks every recorded seam of a fused room with the solver's minimum
  contact (`largeur_min`), as the checker does; connectivity alone accepted a neck of
  1e-7 m or a foot that slid to another edge.
- `minimum_area_shares` adds the proof tolerance to every share (k parts could miss the
  minimum by k * 1e-9) and raises `UnsupportedInput` for a fused room without area.
- `from archlux.light import SimulateurExact` (and `certify.verifier_exactement`) warns
  once, not twice; the tiling refusal names the chained grouping of outline edges.

#### Fixed — tiling mode anchors its grid on the outline
- The outer grid lines are anchored exactly on the outline. They used to take the mean
  of the room edges grouped with them, so a few millimetres of noise left an uncovered
  strip that the proof rejected as `InvariantViole`. The relative order and the
  load-bearing sides are now read from the plan snapped onto its recovered grid (new
  `geom.pavage.snap_to_grid`), so they can no longer contradict the tiling equalities.
  Guarantee benchmark: `classic_noisy` 1 → 118 ok (the other 82 are
  `GridNotRecoverable`), `partial_one_fault` 198 → 200 ok, no false certificate.
- `deduire_trame` raises `UnsupportedInput` instead of `InvariantViole` for an empty
  plan, an empty or invalid outline, a degenerate grid, a room flat after grouping,
  and outline edges closer than the grouping tolerance.

#### Changed — a probabilistic bound states its regime (batch 1.6, breaking)
- `BornePerformance.regime` is mandatory: `"exchangeable"` (plan exchangeable with the
  calibration set, coverage guaranteed) or `"selected"` (plan chosen by the optimizer,
  coverage **not** guaranteed: winner's curse). New property `coverage_guaranteed`.
  An inverted interval (`borne_inf > borne_sup`) is refused.
- The report no longer prints `[PREDICTION — couverture 90 %]` for a selected plan;
  it prints `couverture NON garantie` and asks for a re-evaluation by the oracle.
- `legalize(..., objective=..., calibration=...)` fills `Certificat.performance`, in
  the selected regime, centred on the surrogate's prediction `mu` (not on the
  pessimistic objective `mu - q sigma`, which would subtract the margin twice; new
  `light.protocole.WrapsSurrogate` and `point_prediction`). Without `calibration`,
  `performance` stays `None`; a calibration without objective or of another
  indicator raises `ValueError`.
- `borner`, `construire_borne` and `CalibrateurConforme.borne` take `incertitude`
  (no more default of 1.0, wrong for normalized scores) and `regime` as mandatory
  keywords.
- `Calibration.empreinte_jeu` hashes the calibration **data set** (predictions,
  truths, uncertainties) with `uq.conforme.dataset_fingerprint`, not the scores: two
  data sets can share their scores.
- JSON: `performance.regime` is written, and a bound without it is refused on read;
  `couverture` is documented as nominal.
- Review of the batch: an ASE bound was published negative (`ASE <= -28,92`), because
  surrogates return ASE negated for maximization; `point_prediction` now gives it back
  positive and removes every wrapping layer. The calibration is checked before any
  solving (`certify.borne.check_calibration`); a surrogate without a positive `σ̂` at
  the returned plan gives `performance=None` instead of losing the proved plan.
  `ajuster` refuses negative or non-finite uncertainties and fingerprints the raw
  data. The `experiences/` scripts pass `regime="exchangeable"` (held-out plans).

#### Fixed — review of batch 1.5
- **Tight programs were refused.** The area margin of batch 1.5a (targets 1e-6 m²
  above the minimum) left no room when the minimum areas fill the outline exactly;
  `legalize` raised `InvariantViole` on 37 of 40 such programs. The cutting loop now
  retries at the exact minimum when the margin fails: 0 of 40 refused at any slack.
- `verify_exactly`: `jours` no longer contradicts the violations when rooms overlap.
- `verify_infeasibility` answers "not verified" on a NaN or infinite multiplier
  instead of raising `ValueError`.
- `certify.proof` imports its tolerances from `archlux.tolerances`.

#### Changed — the tiling is proved in exact rational arithmetic (batch 1.5b)
- For an axis-aligned rectangular outline, `verify_exactly` decides overlaps and gaps
  with `certify.proof.rational_tiling`: edges closer than `SNAP_M` (1e-7 m) are
  identified (the only tolerance, on lengths), then inclusion, pairwise disjoint
  interiors and the area sum are checked with `Fraction`, no tolerance. Theorem and
  proof in `docs/formules/preuve-exacte.md`. Other outlines keep the GEOS checks.
- The raw plan is then bounded as well (raw pairwise overlaps <= `OVERLAP_M2`, raw
  overhang and a Bonferroni bound of the raw uncovered area <= `GAP_M2`), so that edge
  identification cannot accept a plan the GEOS path or the checker rejects. Without
  this bound, batch 1.5b accepted a gap of 9e-6 m² along a 100 m edge and a 3e-8 m²
  sliver overlap (fixed in the review of batch 1.5). Certification of 15 rooms 0.8 ms
  instead of 1.5 ms.

#### Changed — `certify.preuve` migrated to English (track E, batch E10; same verdicts, messages now in English)
- New module `archlux.certify.proof`: `verify_exactly`, `GAP_TOLERANCE_M2`,
  `max_displacement`; violation messages in English (`overlap a|b: ...`,
  `gap: uncovered area ...`, `area r: ... < ...`, four decimals instead of two, which
  had displayed a real deficit as "10,35 m² < 10,35 m²").
- `archlux.certify.preuve.verifier_exactement`, `preuve.TOLERANCE_JOUR_M2` and
  `archlux.certify.verifier_exactement` remain as deprecated aliases until 1.0.0.
- `PreuveGeometrique` field names are unchanged (JSON schema, batch E5). Proof
  verdicts and legalized plans are identical (SHA-256 over 360 checks and 120 runs).

#### Fixed — the solver is never looser than the proof (batch 1.5a)
- The cutting-plane loop accepted a room 1e-6 m² short of its minimum area, the proof
  only 1e-9 m²: plans were refused with messages such as "surface r4 : 10,35 m² <
  10,35 m²" (3 of the 1,600 benchmark cases). The loop now accepts with the proof
  tolerance and, for a room found in deficit, aims `AREA_TARGET_MARGIN_M2` (1e-6 m²)
  above the minimum, beyond the LP noise. Rooms that meet their minimum are never
  pushed: outer tangents stay at the exact minimum.
- `tolerances.AREA_CUTS_M2` replaced by `AREA_TARGET_MARGIN_M2`; the strict xfail
  "the solver is never looser than the proof" now passes as a plain test.

#### Fixed — Frank-Wolfe reports what it achieved (batch 1.4)
- The gap started at 0, so a run whose first LP failed read as "optimum reached"; it
  now starts at infinity.
- On a run ending at `max_iter`, the gap described the previous point; it is now
  computed at the returned point (one extra LP, which also gives the duals).
- New `FrankWolfeResult.status` and `Trace.status`: `converged`, `line_search_failed`,
  `lp_not_optimal` or `max_iter`. `iterations` counts iterations, not the initial entry.
- The gap is documented as a stationarity measure: no shipped surrogate is concave, so
  it never bounds the distance to the optimum.
- **The displacement budget was spent twice**: the Frank-Wolfe box was centred on the
  L1 point, so the total move from the proposal reached up to twice the budget
  (measured: 0.55 m for 0.3 m). It is now centred on the proposed plan
  (`solve.frank_wolfe.restrict_to_budget`), and `verifier_exactement(..., budget=)`
  makes a plan moved beyond it invalid; `legalize` passes the budget to the proof.
- The certification budget of ARCHITECTURE.md §9 (5 ms, 15 rooms) is measured at last:
  about 1.5 ms.
- After review: the Frank-Wolfe budget box always contains the classic result, which a
  saturated budget meets only up to the LP tolerance (it raised `InvariantViole` in 15
  of 40 probes); a real budget conflict raises `Infaisable` naming the variable. The gap
  is `inf` whenever it is unknown (an LP failing after a step, or at the returned
  point); `Trace.final_gap` exposes the gap at the returned point; duals are computed
  once. `Iteration.valeur`, `pas`, `temps_lp_ms`, `n_coupes` are deprecated aliases too.
- **Breaking for direct construction only**: `Trace` now requires `status` and
  `final_gap` (it is built by `frank_wolfe`, not by users).

#### Changed — `solve` migrated to English (track E, batch E9; no behaviour change)
- `ResultatFW` -> `FrankWolfeResult` (`valeur` -> `value`, `duaux` -> `duals`);
  `frank_wolfe(poly, surrogate, orientation, start, ..., cuts=, rooms=, glazing=)`;
  `Iteration` fields `value`, `step`, `lp_ms`, `n_cuts`; `Trace.iterates`, `gaps`,
  `values`, `total_lp_ms`. The French names of `Trace` (reachable through
  `Plan.trace`) remain as deprecated aliases until 1.0.0. Outputs are byte-for-byte
  identical (SHA-256 over 200 Frank-Wolfe runs and all their iterates).

#### Fixed — `Daylight` objective (batch 1.3)
- `legalize(objective=Daylight(...))` raised `TypeError`: `Daylight` did not accept the
  `baies` keyword of the `Substitut` protocol, which Frank-Wolfe always passes, yet
  `isinstance(..., Substitut)` was true (it only checks method names). `Daylight` now
  accepts and forwards `baies` in `evaluer`, `gradient`, `incertitude`, `__call__` and
  the finite-difference gradient of the uncertainty; it is also frozen, like every
  type. A conformance test compares the signatures of all five surrogates with the
  protocol. Benchmark: 200 crashes out of 200 before.

#### Added
- `export.svg` draws walls: load-bearing walls thick and dark (class
  `wall-load-bearing`), other walls thin and grey (class `wall`). A room crossing a
  load-bearing wall is now visible. First tests of `export.svg` (it had none).
- `UnsupportedInput` (`ArchluxError`): raised for an oblique load-bearing wall instead of
  ignoring it.
- `tests/test_hygiene.py`: no invisible control character in tracked text files.
- `benchmarks/guarantees/`: a before/after benchmark of the exact guarantees, measured by
  the independent checker of `tests/checkers.py` on 200 deterministic scenarios and five
  modes; it counts false certificates (plans certified valid that break a guarantee).

### Remediation — PLAN.md phase 0 (new entries are written in English)

#### Changed
- **Development version `0.10.0.dev0`.** `1.0.0` (never published) is withdrawn: it
  promised a stable, usable API while the README quick start did not run and the
  performance mode failed on realistic plans (see `AUDIT.md`). `0.9.0` is not reused
  either, since it already names an earlier state. 1.0.0 will be tagged at the end of
  PLAN.md phase 5.
- **Single source of truth for the version**: `src/archlux/_version.py`, read by hatch
  (`dynamic = ["version"]`). The certificate header used installed metadata and could
  print a stale `0.0.0`; it now prints the source version.
- **English-first project** (ADR 0001, `docs/glossary.md`): new code is English; the
  existing French code is migrated batch by batch.

#### Fixed
- `export.ifc` and `bench.manifeste` imported the root package, which loaded the whole
  legalization chain; they now import `archlux._version`.
- `tests/test_dependances.py` ignored `from archlux import ...`; it now rejects it,
  rejects relative imports, and checks that the leaf modules import nothing.
- Seven `docs/donnees/` pages were never versioned (an unanchored ignore pattern);
  `mkdocs build --strict` failed on a clean checkout.
- Budget tests crashed under `--benchmark-disable`; an unmeasured budget is now skipped.

#### Added
- `LICENSE` (Apache-2.0), `.gitattributes` (LF), git history, pre-commit hooks.
- CI: `ruff format --check`, pre-commit hooks, coverage ratchet (84 %); ruff and
  hypothesis versions pinned.
- `archlux/tolerances.py`: registry of the numerical tolerances in use (usages are
  migrated in phase 1.5).
- Tests that execute the user-facing documentation examples (6 pages broken today,
  recorded as strict xfails).
- Property tests under realistic contexts (load-bearing wall, tight minimum areas)
  with an independent checker. They reproduce three audit defects, recorded as strict
  xfails: performance mode goes below minimum areas, crosses load-bearing walls
  unnoticed, and rejects `Daylight`.
- A strict xfail pinning an inconsistency found while building the registry: the
  cutting-plane loop tolerates 1e-6 m² under a minimum area, the proof only 1e-9 m².
- Language check on files already migrated to English.

### RUPTURE — le protocole `Substitut` recoit les baies

`evaluer`, `gradient` et `incertitude` prennent un argument **nomme et optionnel**
`baies: Baies | None = None`. Toute implementation tierce doit l'accepter : c'est une
rupture de contrat public, donc une **version 2.0** au sens de la regle du projet.

**Pourquoi.** Le vecteur de decision ne porte que `(x, y, w, h)` par piece. Il ne dit
rien des ouvertures — or ce sont elles qui determinent l'eclairement. Mesure sur 369
appartements suisses, cible = irradiance simulee par lancer de rayons, decoupage par
site : analytique `R2 = -0,000`, perceptron `R2 = -0,557`. Au niveau, ou sous, la
simple moyenne. Ce n'etait pas un defaut de capacite mais **un defaut d'entree** : le
tokeniseur produisait deja des jetons de baie que le protocole ne laissait pas passer.

`Baies` est volontairement pauvre — murs et ouvertures relatives — et **invariante
pendant l'optimisation** : seules les cloisons bougent sous Frank-Wolfe, les baies
suivent sans synchronisation. Elle se construit une fois et se transmet inchangee.

`None` signifie « information absente » : l'implementation se rabat sur son hypothese
par defaut, exactement comme avant. `SubstitutAnalytique` et `SimulateurExact`
l'ignorent d'ailleurs — leur WWR est une constante du modele.

### Ajoute

- `light.protocole.Baies`.
- `light.jetons.vecteur_vers_jetons(x, orientation, baies)` : les jetons de baie,
  jusqu'ici produits par `plan_vers_jetons` seulement, sont desormais accessibles
  depuis un vecteur de decision.
- `light.base.descripteurs(x, orientation, baies)` : six descripteurs de fenestration
  en fin de vecteur (82 -> 88 composantes). Les 82 premieres sont **inchangees**, et
  les six dernieres sont nulles sans baies : un modele entraine sans reste lisible.
- `SubstitutDense.ajuster(..., baies=...)`.
- `api.legalize` construit les `Baies` du plan corrige et les transmet a Frank-Wolfe.
- `data.chargeurs` : `charger_etiquettes_sd`, `etiqueter`, `decouper_par_site`,
  `COLONNE_SOLEIL_DEFAUT`. `AppartementMSD` porte `site_id` et `aires_sources`.
- `experiences/j7_sd_etiquettes.py`, `resultats/j7_sd_etiquettes.md`.

### Corrige

- `light.base.SubstitutDense` apprenait le residu a l'analytique **en supposant les
  deux a la meme echelle**. Vrai contre `SimulateurExact`, construit sur la meme base ;
  faux contre une simulation reelle, ou l'analytique rend ~300 en unites arbitraires
  quand la cible vaut ~0,7. Le reseau depensait sa capacite a annuler une constante.
  Recalage affine `y ~= a.f(x) + b` ajuste par moindres carres sur le train, persiste
  dans le `npz`. Des poids anterieurs se relisent avec `a = 1, b = 0`, comportement
  inchange. **MAE sur donnees reelles : 1810 -> 0,367.**

### Mesure — substitut contre simulations reelles

Cible `sun_201803211200_mean` (Swiss Dwellings v3.0.0, CC BY 4.0), moyenne ponderee
par surface. Decoupage **par site** — 133 / 44 / 45 sites disjoints, jamais par
appartement : deux logements d'un meme site partagent masque urbain et orientation.

| modele | MAE | MAE relative | R2 |
|---|--:|--:|--:|
| constante (moyenne du train) | 0,267 | 39,5 % | 0,000 |
| analytique recale | 0,268 | 39,6 % | **-0,000** |
| perceptron sans baies | 0,353 | 52,2 % | -0,557 |
| perceptron **avec baies** | 0,307 | 45,4 % | **-0,220** |

Conforme a alpha = 0,10 : **couverture mesuree 90,2 %** pour 90 % vises, largeur
moyenne 1,534, n_calibration 426.

Trois lectures. **L'analytique n'a aucun pouvoir predictif** : la pente du recalage
tombe a -0,0000, les moindres carres l'ecrasent en constante. La regle de profondeur
CIBSE et la table a huit secteurs n'expliquent rien de l'irradiance simulee.

**Les baies comblent 60 % de l'ecart** (R2 -0,557 -> -0,220) sans qu'aucun autre
parametre change : meme modele, memes hyperparametres, meme graine. L'entree etait
bien le goulot. Elle ne suffit pas : le masque urbain, que Swiss Dwellings simule et
qu'`archlux` ne represente pas, reste absent.

**La garantie conforme tient** — 90,2 % pour 90 % — et le dit honnetement par la
largeur : 1,534 pour une cible de moyenne 0,677, soit un intervalle 2,3 fois la
valeur. Quand le substitut ne sait rien, la borne le declare au lieu de pretendre.
C'est la validation empirique de la these du projet, obtenue par la negative.

### Limites

Une colonne sur 126, 2 000 appartements parcourus, une irradiance a instant fixe qui
**n'est pas un sDA**. Le champ `indicateur` doit se lire comme le nom de la cible
apprise, jamais comme la metrique IES.


### Ajoute — contrainte de pavage exact (jalon 7)

`geom.pavage` et `legalize(..., pavage=True)`. Defaut `False` : contrat 1.x inchange.

**Le probleme.** Les separations du polytope sont des inegalites : elles interdisent
le chevauchement, jamais le trou. Un plan troue est deja le point le plus proche de
lui-meme, donc l'optimum L1 le laisse tel quel et `certify.preuve` le rejette.
Mesure : 68,1 % de chevauchements repares contre **9,8 % de jours**.

**Le resultat.** Dans une dissection rectangulaire, tout bord est porte par une
ligne de trame ; la piece i s'ecrit `[v_l, v_r] x [h_b, h_t]` et couvre les cellules
`l <= a < r`, `b <= B < t`. **La condition de pavage ne porte que sur les indices**,
jamais sur les coordonnees : si ces familles partitionnent les cellules interieures
au contour, alors toute suite croissante de lignes donne un pavage exact. Il suffit
donc d'imposer « ces bords partagent une ligne » — des egalites affines dans les
variables existantes. Un jour cesse d'etre representable.

Deux proprietes en decoulent : le systeme **reste faisable** (les positions de trame
de reference sont toujours admissibles ; aucun LP infaisable observe), et la garantie
est structurelle, pas numerique.

**Recuperer la trame d'un plan fautif** se fait par le **support** d'une ligne — le
nombre de bords qu'elle porte — et non par une tolerance metrique, qui echoue dans
les deux sens (3,8 % de reparation). Une ligne orpheline est resorbee dans sa voisine,
sauf si cela ecrase une piece. Aucun seuil en metres : un jour de 2 m se rattrape
comme un jour de 5 cm, une cloison de 40 cm survit.

Fiche : `docs/formules/pavage.md`. Sources : Otten (1982), Lengauer (1990) ch. 10.

### Mesure — 3 597 corruptions de 300 appartements MSD reels

| Faute | `legalize` | `pavage=True` | repli |
|---|--:|--:|--:|
| jour | 10,0 % | 97,6 % | **98,0 %** |
| sous-dimension | 4,8 % | 96,0 % | **96,3 %** |
| chevauchement | 68,2 % | 90,3 % | **91,2 %** |
| decalage | 60,8 % | 88,1 % | **90,0 %** |
| **toutes** | **35,9 %** | 93,0 % | **93,9 %** [93,2 - 94,5] |

0,0 % de plans valides avant correction. Temps median 6,5 ms, sous le budget §9.
Par amplitude : 96,8 % a 10 cm, 96,9 % a 25 cm, 93,2 % a 50 cm, 88,6 % a 1 m.

**Reparation bornee de la partition.** Apres resorption des lignes orphelines, il
subsiste des defauts locaux — une cellule vide ou doublement couverte, cas dominant
sur MSD. On agrandit ou retrecit une piece **d'un cran**, ce qui la laisse
rectangulaire par construction, et seulement si les cellules concernees sont toutes
manquantes ou toutes en exces. Le budget (defaut 4) distingue la reparation de la
reconstruction ; il sature a 4 (recuperation de trame : 77,8 % a budget 0, 98,5 % a
2, 99,2 % a 4 et 8).

Consequence semantique documentee : fermer un jour, c'est agrandir quelqu'un. La
reparation peut **absorber une piece manquante dans sa voisine**, et le plan sort
avec une piece de moins que prevu. `budget_reparation=0` verifie sans retoucher.

### Corrige

- `geom.pavage._consolider` : la ligne voisine la plus proche pouvant se trouver de
  l'autre cote du bord deplace, tester l'egalite des indices ne suffisait pas. Une
  piece pouvait ressortir avec ses bords **inverses** (`gauche > droite`) et passer
  silencieusement en LP. Ordre strict exige, plus un filet final sur les incidences.
  Trouve par le test de propriete « toute trame rendue est une partition valide ».

### Ajoute — modele de corruption

`data.corruption.corrompre` : quatre familles de fautes (`deplacer`, `elargir`,
`retrecir`, `aplatir`), graine obligatoire, amplitude **reellement appliquee**
rapportee comme verite terrain. Ces perturbations ne modelisent aucun generateur
particulier : elles reproduisent les familles de fautes de la litterature sans en
calibrer les frequences, et doivent etre completees par un generateur public.


### Ajoute — corpus reel (jalon 7)

- `data.chargeurs.charger_msd` : CSV MSD (WKT) -> `Plan` + `Contexte`. Redressement
  par direction dominante, calage sur les axes, recollage sur trame commune,
  decomposition rectilineaire, baies projetees en relatif. Retention mesuree
  32,1 % sur MSD, mediane 10 sous-rectangles.
- `orient.circulaire.direction_dominante` : moyenne directionnelle d'ordre *p*
  pour donnees axiales (Mardia & Jupp §2.3.3), ponderee par les longueurs. Une
  moyenne circulaire ordinaire annule les axes a 90 deg les uns des autres.
- `geom.rectilineaire.MAX_RECTANGLES` et `decomposer(..., max_rectangles=)` :
  le plafond de 4 sous-rectangles devient un parametre. Defaut inchange.
- `ARCHITECTURE.md` §5 : `data` peut lire `geom` et `orient` (chargeurs de corpus
  uniquement), jamais `lmo`, `solve` ni `light`. Aucun cycle : `geom` et `orient`
  n'importent pas `data`.
- `uq.conforme.n_minimal_conforme(alpha)` : plus petite taille de calibration
  admissible, `n >= ceil(1/alpha) - 1`, soit 9 a 90 % et 19 a 95 %. Remplace un
  seuil `>= 8` code en dur qui echouait systematiquement au premier cycle.
- `active.boucle.Loop.run(..., calibration=)` : jeu de calibration **independant**.
  A defaut, `part_calibration` reserve une fraction des points acquis, qui n'entre
  jamais dans `ajuster`. `RapportActif.calibration_independante` dit si la
  couverture est publiable. Corrige l'anti-pattern §10 commis par le module.
- `experiences/j7_msd_idempotence.py` et `resultats/j7_msd_idempotence.md`.

### Corrige

- `geom.rectilineaire._coupe_verticale` : GEOS rend l'intersection en morceaux
  colineaires (arete de bord et corde interieure, jointives au sommet reflexe).
  Le premier morceau etait retenu, c'est-a-dire une arete du polygone, qui ne
  separe rien. **1 219 pieces MSD sur 4 456** echouaient sur ce seul defaut.
  Les morceaux touchant le pivot sont desormais reunis.
- `geom.rectilineaire._decouper` : repli sur coupe horizontale quand aucune
  verticale ne separe (U couche, T couche, Z). La convention verticale garde la
  priorite, donc les decompositions anterieures sont inchangees.
  **Taux de decomposition sur MSD : 44,8 % -> 80,8 %.**

### Mesure

Sur 400 appartements MSD reels (mediane 10 sous-rectangles, max 15) :
398/400 valides avant `legalize`, **400/400 apres**, 0 echec, deplacement maximal
median **0,000000 m** (idempotence), 7,1 ms median et 10,7 ms au p90 — sous le
budget de 20 ms du §9, sur geometrie reelle.

### Piege documente

`Referentiel.largeur_min` vaut 1,80 m par defaut et s'applique a **chaque
sous-rectangle**, y compris aux bandes issues d'une decomposition en L — or un
sous-rectangle est un artefact de decoupe, pas une piece. Herite en silence sur un
corpus sans reglementation, il fait sortir le plan de son propre polytope :
`legalize` elargit les bandes, le pavage se dechire, `certify.preuve` rejette pour
« jour ». Mesure : **87 % d'echecs avec le defaut, 0 % avec `largeur_min=0`**.
`charger_msd` neutralise donc le seuil par defaut.


Passe de revue et refactor (agents `review-and-refactor`), documentation technique et
mathematique mise a jour.

### Corrige (comportement du certificat)

> **Ces trois points changent ce que `certify` affirme.** Au sens de la regle du
> projet, la publication qui les embarque est une **version majeure** : un certificat
> emis avant ces correctifs n'est pas comparable a un certificat emis apres.

- `certify.preuve` : `_jours` comparait `aire(union) == aire(contour)`. L'egalite des
  aires est **necessaire mais pas suffisante** : un trou interieur de *a* m2 compense
  par une piece de *a* m2 situee entierement hors du contour laissait les aires egales
  et le test de chevauchement vide. Une piece flottant a 8 m du batiment etait
  certifiee `[EXACT]` valide. Les deux differences ensemblistes sont desormais testees
  separement (`aire non couverte`, `debord hors contour`).
- `uq.conforme` : `borner` et `CalibrateurConforme.borne` acceptaient une incertitude
  nulle ou negative, publiant un intervalle de largeur nulle assorti d'une couverture
  de 90 %, ou un intervalle inverse (`borne_inf > borne_sup`). Refuse desormais par
  `InvariantViole`.
- `lmo.solveur` : `_certificat_farkas` lisait les duaux du probleme auxiliaire sans
  verifier son statut. Quand l'infaisabilite venait des bornes ou de `A_eq`, un vecteur
  sans signification etait presente comme certificat de Farkas. Rend un vecteur nul.

### Corrige (autres)

- `geom.polytope` : une enveloppe plus etroite que `referentiel.largeur_min` produisait
  des bornes inversees, donc `InvariantViole` (« bogue interne ») au lieu d'`Infaisable`
  avec ses origines lisibles.
- `export.wilson` : en `p = 0` / `p = 1`, l'arrondi flottant sortait des bornes hors de
  `[0, taux]` (24 cas pour n <= 60). Extremites posees exactement.
- `export.ifc` : trois ecarts au schema IFC4, dont `IfcSpace` place dans
  `IfcRelContainedInSpatialStructure` (interdit) et des murs rattaches a aucune
  structure spatiale. Le champ `moteur` n'annonce plus `ifcopenshell` quand aucune ligne
  n'en provient (nouveau champ `ifcopenshell_disponible`).
- `light.base` : `sauver()` calculait l'empreinte d'un chemin sans suffixe alors que
  `numpy.savez` ecrit `.npz` — `FileNotFoundError` sur le chemin de reproductibilite.
  `assert` d'invariant remplace par `InvariantViole` (§7).
- `io.json_io`, `data.synthese`, `data.dedup`, `bench.protocole` : quatre exceptions
  nues (`UnicodeDecodeError`, `IndexError`, `ValueError`) et une mesure fabriquee sur
  corpus vide, toutes hors du contrat d'erreurs §7.
- `bench.rapport` : 199 replications bootstrap ecrasaient le defaut de 9 999 ; l'erreur
  Monte-Carlo dominait la largeur publiee. Porte a 2 000.
- `active.boucle.Loop` : `seed` avait une valeur par defaut, en violation du §7.

### Ajoute

- `light.analytique.facteur_secteur` et `light.analytique.FACTEURS_SECTEUR` : la table
  a 8 secteurs devient une fonction de module (elle etait atteinte depuis `simulateur`
  en construisant une instance jetable pour appeler une methode privee). L'alias
  `SubstitutAnalytique.FACTEURS_SECTEUR` est conserve : contrat public inchange.
- `bench.stats.holm` : correction de Holm-Bonferroni (FWER, sans hypothese
  d'independance). **Pas encore branchee** dans le pipeline de table.
- `uq.fiabilite.diagramme_fiabilite(..., scores_calibration=)` : permet de mesurer la
  couverture hors echantillon. Le mode par defaut est une tautologie et ne doit fonder
  aucune figure publiee.
- `data.synthese.TAILLE_MAX` : plafond explicite du generateur (90 coupes).
- `docs/donnees/verite-terrain.md` : d'ou viennent reellement les etiquettes
  d'eclairement, et les trois sources possibles.

### Documente (sans changement de comportement)

- `Certificat.duaux` est **structurellement vide en mode performantiel** :
  `figer_contacts` deplace les lignes saturees vers `A_eq`, dont les duaux ne sont
  jamais collectes. Le diagnostic dual ne fonctionne qu'en legalisation classique.
- `active.boucle.Loop` calibre le conforme **sur les points d'entrainement** : c'est
  l'anti-pattern `ARCHITECTURE.md` §10. La largeur d'intervalle rendue n'est pas
  publiable.
- `light.analytique.FACTEURS_SECTEUR` ne vient d'aucune source citee : CIBSE LG10 donne
  une profondeur limite independante de l'azimut, et le split-flux BRE travaille sous
  ciel couvert CIE, donc sans azimut. A presenter comme un a priori de modelisation.
- `light.simulateur` : `wwr` n'est pas un window-to-wall ratio (hauteur de bandeau
  comptee deux fois) ; `ECHELLE_DF = 100` annule exactement la division par 100 et
  n'est pas un reglage libre ; `theta = 65` est une hypothese d'obstruction non mesuree.
- `light.base.gradient` : differences finies, **18,4 ms par gradient a 15 pieces**, soit
  ~920 ms pour 50 iterations Frank-Wolfe contre un budget §9 de 500 ms. Le benchmark de
  CI passe parce qu'il cable `SubstitutAnalytique`, jamais le substitut appris.
- `light.appris._charger_torch` leve **inconditionnellement** : le transformeur du
  jalon 4 n'existe pas.
- `uq.gestion` : le verrou de calibration est une discipline avec somme de controle,
  pas une barriere cryptographique. Cinq contournements d'une ligne sont documentes.
- `lmo.coupes._resserrer_bornes` restreint le domaine : le statut `"optimal"` porte sur
  un domaine plus petit que le vrai.
- `data.decoupage` : l'empreinte couvre les identifiants et leur ordre, jamais la
  geometrie des plans.
- `feasibility` : le certificat de Farkas n'est jamais verifie contre les conditions du
  lemme ; c'est un certificat par confiance envers le solveur.

## [1.0.0] — 2026-09-09 — WITHDRAWN, never published

> Withdrawn on 2026-09-23: the README quick start did not run and several announced
> guarantees did not hold (AUDIT.md). The number is not reused; development continues
> as `0.10.0.dev0` and 1.0.0 will be a new release.

Gel de l'API publique (jalon 6, étape 7). Toute rupture devient `2.0`.

### Ajoute
- `archlux.feasibility.is_feasible` / `Verdict` / `CertificatFaisabilite`
  (Farkas exact, sans lumière).
- Exports paresseux : `ax.light`, `ax.bench`, `ax.feasibility`
  (`import archlux` ne charge toujours pas `torch`).
- `light` : `SubstitutAnalytique`, `SimulateurExact` (`ExactSimulator`),
  `Daylight`, `Substitut` — sans importer `appris`.
- `test_api_publique_stable` ; `CITATION.cff` ; `docs/publication-1.0.md`.

### Garanties
- Géométrie : exacte (inchangé).
- Performance : probabiliste / `NON EVALUABLE` (inchangé).

### Non inclus (processus)
- Tag Git / DOI Zenodo, upload PyPI, preuve d'usage tiers, historique ≥ 6 mois.

## [0.9.0] — 2026-09-09

Jalon 6, étape 5 : documentation complète (galerie, tutoriels, contribution).

### Ajoute
- `CONTRIBUTING.md` : dépendances `ARCHITECTURE.md`, gouvernance, revue, semver.
- `docs/tutoriels/premiers-pas.md` (remplace le stub).
- `docs/limites.md` enrichi (échangeabilité, NON EVALUABLE, hors périmètre auto).

### Change
- Tutoriel performantiel et galerie 01 : enveloppe corpus 12×9 m explicite.
- Checklist `MILESTONE-6.md` §6 cochée.

## [0.8.0] — 2026-09-09

Jalon 6, étape 4 : banc d'essai reproductible (manifeste, bruts, stats).

### Ajoute
- `types.ModeleTrace` (poids, calibration_n, alpha) sur `Manifeste.modele`.
- `bench.run` : manifeste puis `resultats_bruts.csv`, puis `Resultat`.
- `bench.report` : stratification par orientation imposée (8 secteurs).
- `bench.stats` : bootstrap apparié, TOST, analyse de puissance.
- `compare(..., evaluate_by=)` sans défaut (TypeError si omis).
- Tests `test_manifeste_complet`, `test_evaluate_by_obligatoire`.

### Change
- Sérialisation JSON du champ `modele` (rétrocompatible si absent).

## [0.7.0] — 2026-09-09

Jalon 6, étape 3 : export IFC / DXF et taux de survie (Wilson).

### Ajoute
- `export.pathologie` : taxonomie bloquante avant écriture.
- `export.to_ifc` : SPF IFC4 minimal (CI) ; extra `bim` optionnel.
- `export.to_dxf` : LWPOLYLINE ASCII sans dépendance.
- `export.survival_rate` / `intervalle_wilson`.
- Tests Hypothesis `plans_valides` → export valide ; Wilson dans `[0, 1]`.
- `docs/formules/export-bim.md`, `experiences/j6_survie_ifc.py`.

### Change
- `ARCHITECTURE.md` / `tests/test_dependances.py` : couche `export`
  ← `types`, `erreurs`.

## [0.6.0] — 2026-09-09

Jalon 6, étape 2 : apprentissage actif. Priorité = incertitude × densité
optimiseur (produit). Recalibrage conforme après chaque cycle.

### Ajoute
- `active.selection` : `UncertaintyTimesDensity`, `Aleatoire`.
- `active.densite.densite_noyau` (Scott).
- `active.boucle.Loop` / `RapportActif`.
- Tests : produit nul, actif bat l'aléatoire (oracle synthétique contrôlé).
- `docs/formules/apprentissage-actif.md`, `experiences/j6_actif.py`.

### Change
- `ARCHITECTURE.md` / `tests/test_dependances.py` : couche `active`
  ← `types`, `light.protocole`, `uq`.

## [0.5.0] — 2026-09-09

Jalon 6, étape 1 : géométries rectilinéaires (pièces en L). Convention de coupe
**verticale à gauche d'abord**, documentée et testée.

### Ajoute
- `geom.rectilineaire` : `decomposer`, `recomposer`, `etendre_fusions`,
  `PieceRectilineaire`.
- `legalize(..., fusions=)` : égalités de solidarisation dans ``A_eq``.
- `docs/formules/rectilineaire.md`.

### Garanties
- Géométrie : exacte (partition + fusions linéaires).
- Performance : inchangée (jalon 5).

## [0.4.0] — 2026-09-09

Garantie **probabiliste** sur l'oracle gelé (`SimulateurExact`, split-flux) :
quantile conforme à échantillon fini, certificat à deux natures, diagnostic dual.
(Radiance) reste hors chemin critique.

### Ajoute
- `uq.conforme` : `quantile_conforme` (rang \(\lceil(n+1)(1-\alpha)\rceil\)),
  `CalibrateurConforme`, `borner`.
- `uq.fiabilite` : CRPS gaussien, diagramme `(nominal, empirique)`, stratification
  à 8 orientations.
- `uq.derive` : test d'échangeabilité (permutation), `mesurer_derive` sur tableaux.
- `uq.gestion.geler_et_emettre` / `ModeleModifie` si les poids bougent après le gel.
- `light.objectif.Daylight` : \(J=\hat\mu-q̂\hat\sigma\), sans importer `uq`.
- `certify.borne.construire_borne` : `None` si la dérive invalide l'échangeabilité.
- `certify.dual.traduire_duaux` : phrases avec intervalle de validité locale.
- `certify.rapport.rendre` : `[EXACT]` / `[PREDICTION]`, `NON EVALUABLE` toujours présent.
- Docs : `concepts/deux-garanties.md`, `prediction-conforme.md`, galerie 04–05,
  tutoriel de calibration, `formules/statistique.md`.

### Change
- `BornePerformance` refuse `n_calibration < 1`.
- `legalize` traduit les duaux via `certify.dual` ; `performance` reste `None`
  (`api` n'importe pas `uq`).

### Garanties
- Géométrie : inchangée (exacte).
- Performance : couverture \(\ge 1-\alpha\) **sous échangeabilité** avec le jeu
  de calibration, contre l'oracle split-flux — pas un sDA LM-83.

## [0.3.1] — 2026-09-09

Oracle `SimulateurExact` : le terme d'aire \(\times\sin 2\theta\) (jouet) est
remplacé par un **facteur de lumière du jour split-flux** (BRE / Littlefair).
(Radiance) reste hors chemin critique.

### Ajoute
- `light.simulateur.facteur_lumiere_jour` : DF moyen, WWR sur la façade sud.
- Tests métier : profondeur, sud/nord, WWR ; pièce canonique 6 m × 4 m (1–5 %).
- `docs/formules/split-flux.md`.

### Change
- `SimulateurExact.evaluer` / `.gradient` : analytique CIBSE + \(\sum 100\cdot\mathrm{DF}\cdot\mathrm{aire}\).
- Champ `wwr` (défaut \(0{,}30\)), sans élargir le protocole `Substitut`.

## [0.3.0] — 2026-09-09

Substitut **appris** (perceptron numpy, transformeur derrière `torch` paresseux)
et **point de contrôle du gradient**. Vérité terrain = `SimulateurExact`
(forme fermée). (Radiance) est hors chemin critique : extra `sim` vide, jamais
exigé par la CI ni par les jalons 5–6.

### Ajoute
- `data` : dédup Hausdorff \(0{,}02\,\mathrm{m}\), corpus synthétique, imputation
  de baies, `splits/v1/` (54 / 18 / 18).
- `uq.gestion` : jeton de calibration après gel ; `GestionDonnees`.
- `light.jetons` : ensemble continu, test anti-image (2 cm).
- `light.simulateur.SimulateurExact` : déterministe, protocole `Substitut`.
- `light.base.SubstitutDense` : 3 couches, Huber, sans `torch`.
- `light.appris.SubstitutAppris` : `npz` dense ; `.pt` charge `torch` localement.
- `light.validation.valider_gradient` : accord de signe, seuil 0,80 bloquant.
- `bench.compare(..., evaluate_by=)` obligatoire.
- `scripts/{preparer_donnees,simuler,valider_gradient}.py`,
  `experiences/j4_gradient.py`, `docs/donnees/`,
  `docs/concepts/pourquoi-pas-une-image.md`.

### Garanties
- Géométrie : inchangée (exacte).
- Score du réseau : **sans couverture** jusqu'au jalon 5.
- Le jeu de calibration n'est pas lu à l'entraînement.

## [0.2.0] — 2026-09-09

Légalisation performantielle **sans apprentissage** : le même oracle LP, un autre \(c\).

### Ajoute
- `orient.circulaire` : harmoniques, moyenne / variance, Rayleigh, régression, 8 secteurs.
- `light.analytique.SubstitutAnalytique` : profondeur utile saturée, 8 secteurs, sud géographique.
- `solve.frank_wolfe` : `depart=x`, pas \(2/(k+2)\), écartement, gap, coupes Kelley, duaux.
- `geom.polytope.figer_contacts` : contacts L1 saturés → égalités, et collage
  \(x,y\) au contour ; les largeurs min restent libres.
- `api.legalize(..., objective=Substitut, trace=True)` ; `objective=None` inchangé.
  Sortie FW revérifiée : un itéré invalide lève `InvariantViole`, sans repli L1.
- Expérience `experiences/j3_orientation.py`, `resultats/j3_orientation.csv` / `.svg`.
- Fiches `docs/formules/{circulaire,substitut-analytique,frank-wolfe}.md`, galerie 02,
  `docs/concepts/oracle-partage.md`.

## [0.1.0] — 2026-09-09

Premier livrable publiable : un plan entre, un plan valide et sa preuve exacte sortent.

### Ajoute — jalon 2, etapes 4–7
- `lmo.coupes` : tangentes d'appui a `{wh ≥ a_min}` (Boyd–Vandenberghe §3.1.5–3.1.6,
  AM-GM Hardy–Littlewood–Polya th. 16, Kelley 1960). Projection sur l'hyperbole avant
  d'ecrire la coupe, sinon un point infaisable exclut des rectangles admissibles.
- `geom.polytope.etendre_ecarts_l1` : epigraphe de `‖x − x̂‖₁` (Bertsimas–Tsitsiklis §1.3).
  Les `x̂_i` sont dans les contraintes, `c = (0_n, 1_n)`.
- `certify.preuve.verifier_exactement` : chevauchement, jours, surfaces, structure —
  independant du solveur. `valide` est la conjonction, sans aucun champ probabiliste.
- `api.legalize` / `api.gradient_distance` : legalisation classique. `objective` non nul
  reste le jalon 3. Infaisabilite = `Infaisable` avec certificat de Farkas et origines.
- `experiences/j2_taux_validite.py` et `resultats/j2_brut.csv` : protocole de mesure.
- Galerie 01 et 03, `docs/concepts/polytope.md`.
- `docs/formules/` : énoncé, dérivation, source et cas d'usage de chaque résultat
  du jalon 2 (ordre, polytope, L1, coupes, Farkas, preuve).

### Ajoute — jalon 1
- `types.Referentiel.a_min` : seuil reglementaire par type de piece ; un type inconnu
  rend `0.0` plutot que de lever.
- `types.Ouverture.segment_absolu` : la position d'une baie est **derivee** de son mur.
  Une baie suit desormais sa cloison quand le solveur la deplace.
- `io.json_io` : schema JSON versionne (`VERSION_SCHEMA = "1"`), aller-retour sans perte
  certificat compris, ecriture deterministe (cles triees, UTF-8, fin de ligne `\n`).
- `bench.graines.deriver` : sous-graines nommees, stables d'une machine a l'autre
  (BLAKE2b, jamais `hash()` qui est randomise par processus). Valeurs epinglees par test.
- `bench.manifeste.emettre` : manifeste de reproductibilite, graine obligatoire.
- `tests/properties/strategies.py` : `plans_quelconques` operationnelle, partagee par
  les jalons suivants.
- `docs/reference/schema-json.md` : le format d'echange documente.

### Ajoute
- Squelette du projet : arborescence, configuration qualite, CI, contrats de modules.
- `tests/test_dependances.py` : les regles de dependance de `ARCHITECTURE.md` §5 sont
  verifiees automatiquement des le premier commit, `__init__.py` compris.
- `tests/unit/test_protocole_substitut.py` : verifie que chaque implementation de
  `Substitut` respecte le protocole, signatures comprises.

### Modifie
- API publique : le chargement et le rendu passent par `Plan.from_json`, `Plan.to_json`
  et `Certificat.rapport()`, conformement a `DOCUMENTATION.md` §3 et §5. Les fonctions
  libres `charger` / `ecrire` ne sont plus exportees (voir ADR-5 du blueprint).
- Les documents contraignants sont regroupes dans `docs/specification/` et publies avec
  le site. `AGENTS.md` et `CLAUDE.md` restent a la racine : les outils les y decouvrent.

### Ajoute — jalon 2, etape 3 : oracle lineaire
- `lmo.solveur.resoudre` : backend OR-Tools GLOP, signature du §4 respectee a la lettre
  (`depart`, `coupes`, `duaux`). Le module **ignore toujours d'ou vient `c`**.
- Demarrage a chaud par reutilisation du modele GLOP, indexee par le polytope. Mesure :
  **0,206 ms a chaud contre 0,746 ms a froid, soit x3,6** — le facteur annonce au §10.
- Certificat de Farkas par probleme auxiliaire, multiplicateurs rendus sous forme
  canonique positive. Sur un cas reel, il designe `separation horizontale A|B` et
  `contour droit B` : deux pieces de 2 m ne tiennent pas dans 3 m.
- Prix duaux extraits sur demande, dans l'ordre des lignes de `A` — c'est cet ordre qui
  les rend appariables avec `origines`.
- `lmo.solveur.vider_cache` : garantit un depart a froid pour les mesures.
- Budgets du §9 actives : LP a froid **0,75 ms** (budget 10 ms), a chaud **0,21 ms**
  (budget 3 ms).

### Corrige — GLOP confond « infaisable » et « non borne »
- GLOP rend le code `INFEASIBLE` pour un probleme non borne. `resoudre` aurait donc leve
  « le programme ne tient pas dans l'enveloppe » sur un domaine ouvert. Un LP de
  faisabilite a objectif nul tranche desormais : il ne peut pas etre non borne, donc s'il
  trouve un point, l'echec venait de l'objectif.
- Le probleme auxiliaire relache aussi les coupes. Sans cela, une coupe impossible le
  rendait lui-meme infaisable et ses duaux ne voulaient plus rien dire.
- `test_warm_start_est_plus_rapide` echouait environ une fois sur sept : une somme de
  mesures laissait un seul pic d'ordonnancement decider. Mesures desormais entrelacees et
  comparees par leur mediane. Un test instable est pire qu'un test qui echoue.

### Ajoute — jalon 2, etape 2 : polytope
- `geom.polytope.construire_polytope` : assemblage `A x <= b`, bornes, `index` et
  `origines`. Graphe **reduit transitivement** avant assemblage.
- `Polytope.contient` : verification naive et directe, independante de tout solveur.
- `geom.polytope.vectoriser` / `devectoriser` : les ouvertures traversent la
  devectorisation intactes, sans resynchronisation a ecrire.
- Premier budget du §9 active : construction du polytope **1,08 ms** pour 15 pieces,
  contre 5 ms autorisees.
- `A_eq` reste vide, de forme correcte — voir ADR-7, question ouverte.

### Corrige — `deduire_ordre` choisissait le mauvais axe
- L'axe retenu est desormais celui sur lequel les pieces sont **reellement disjointes**,
  et non celui du plus grand ecart entre centres. Deux pieces separees en x mais
  recouvrantes en y recevaient une contrainte verticale que le plan d'origine violait :
  `legalize` aurait deplace des murs sur un plan sans defaut. Defaut trouve par le test
  de propriete du polytope, pas par relecture.
- Tolerance de contact `1e-9 m` : `1.0 + 3.47` vaut `4.470000000000001`, si bien que deux
  pieces jointives passaient pour recouvrantes de 1e-16 et basculaient dans le cas
  degrade. Le cas survient des qu'un mur separe deux pieces adjacentes.

### Ajoute — jalon 2, etape 1 : graphe de contraintes
- `geom.graphe.deduire_ordre` : extrait l'ordre relatif d'un plan propose en comparant
  les centres, axe du plus grand ecart. **Acyclique par construction** — sur chaque axe
  l'arete suit l'ordre total de la cle `(coordonnee, identifiant)`.
- `geom.graphe.construire_graphe` : deux `DiGraph` valides, cycles rejetes par
  `OrdreIncoherent` (avec l'axe et le cycle), paires non separees par
  `SeparationManquante`.
- `geom.graphe.reduction_transitive` : retire les aretes impliquees, conserve les noeuds
  isoles que `networkx.transitive_reduction` laisse tomber.
- `GrapheContraintes.fermeture()` : information d'ordre reelle, qui permet de prouver que
  la reduction ne perd rien.
- `tests/properties/strategies.ordres_valides` : ordres construits **sans reutiliser**
  `deduire_ordre`, pour que les tests de propriete ne soient pas tautologiques.

### Ajoute — validation a la frontiere (ADR-6)
- `io.json_io.depuis_dict` verifie les plages de `ARCHITECTURE.md` §6 : `s` dans
  `[0, 1]`, `largeur_rel` dans `]0, 1]`, dimensions et epaisseurs strictement positives.
  **Toutes** les violations sont rapportees ensemble, pas seulement la premiere.
- Les valeurs non finies sont refusees a la lecture : `json.loads` accepte les litteraux
  `NaN` et `Infinity`, ce qui aurait injecte des `NaN` dans le solveur depuis un fichier
  produit par un autre outil.
- La validation reste **a la frontiere** : les constructeurs ne verifient rien, pour que
  `solve` puisse traverser des etats intermediaires sans payer une verification par
  construction dans une boucle de Frank-Wolfe.

### Corrige — revue du jalon 1
- `io.json_io.ecrire` laissait remonter un `ValueError` de la bibliotheque standard sur
  une valeur non finie ; il leve desormais `InvariantViole`, conformement a
  `ARCHITECTURE.md` §7. `NaN` est precisement ce que produit un solveur bogue.
- `tests/properties/strategies.py` ne generait jamais de `violations` non vides ni de
  `performance` non nulle : la moitie probabiliste de la serialisation du certificat
  n'etait **jamais executee**, malgre 200 exemples Hypothesis. Generateur elargi.
- Couverture des modules du jalon 1 portee a 100 % (`types`, `erreurs`, `io`, `bench`).

### Corrige
- `pyproject.toml` declarait `readme = "README.md"` alors que le fichier s'appelait
  `README (2).md` : le paquet ne se construisait pas du tout.
- `testpaths` omettait `benchmarks/` : le job « budgets » de la CI ne collectait aucun
  test et passait au vert sans rien mesurer.
- `python_version = "3.11"` cote mypy faisait echouer l'analyse sur les stubs de numpy
  avant d'atteindre le code du projet.
