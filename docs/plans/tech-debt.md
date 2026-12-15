# Technical debt

Work deliberately deferred, with the measurement taken when it was deferred. Each item
names how to know it is paid off. Settle it before phase 7 (general review), at the
latest.

## Phase 4 exit gate (deferred 2026-10-07)

Phase 4 was closed with its exit gate partly unmet, by the maintainer's decision, so that
phase 5 could start. Measured on 2026-10-07, branch `phase4-block16-experiments`:

### D1. Modules over 400 lines (gate: none)

**Decided 2026-12-15: the rule counts code lines**, not docstrings, comments or blank
lines (rationale in `tests/test_module_size.py`, which enforces it as a ratchet). Raw
`wc -l` counted 32 modules over 400 lines; by code lines, 6 remain:

| Code lines | Raw lines | Module |
|--:|--:|---|
| 799 | 1471 | `certify/validation.py` |
| 633 | 1077 | `bench/reconcile.py` |
| 577 | 1228 | `data/loaders.py` |
| 526 | 1255 | `solve/frank_wolfe.py` |
| 508 | 1332 | `api.py` |
| 413 | 871 | `io/json_io.py` |

Paid off when `MAX_OVER` in `tests/test_module_size.py` is 0. **Paid off 2026-12-15**: the
six were split into private sibling modules re-exported by the public one, `MAX_OVER = 0`.

### D2. Functions over cyclomatic complexity 10 (gate: `radon cc src -n C` empty)

**Paid off 2026-12-15**: the 17 functions below were split, `MAX_VIOLATIONS = 0`, and CI
runs `make check-complexity`.

17 left, frozen by the ratchet `tests/test_complexity.py` (`MAX_VIOLATIONS = 17`): lower
the constant each time one is split.

- `geom/grid_repair.py`: `_consolidate` (24), `_repair_partition` (14)
- `light/validation.py`: `validate_gradient` (18)
- `geom/diagnostic.py`: `diagnose` (16)
- `data/loaders.py`: `split_by_site` (14), `_opening_from_window` (12), `_stitch` (11)
- `geom/tiling.py`: `tiling_constraints` (13)
- `uq/reliability.py`: `measure_coverage` (13)
- `geom/rectilinear.py`: `overlap_constraints` (12), `extend_merges` (12), `_cut_up` (11),
  `_detect_merges` (11), `minimum_area_shares` (11)
- `certify/proof.py`: `_interiors` (12), `_areas` (11)
- `geom/graph.py`: `_compatible_sides` (12)

### D3. Experiment scripts over 50 lines (`ARCHITECTURE.md` §11)

Recounted 2026-12-15 (`wc -l`): 18 scripts, up from 8, since the audit benches added
new ones: `j9_review.py` (699), `j7_msd_summary.py` (239), `j9_inputs.py` (207),
`j7_sd_labels.py` (185), `j8_visuals.py` (171), `j9_orientation.py` (168),
`j8_summary.py` (166), `j7_sd_per_room.py` (134), `j7_sd_groups.py` (118),
`j5_rooms.py` (85), `ablations.py` (82), `j4_reliability.py` (78),
`j7_msd_repair.py` (76), `j7_msd_idempotence.py` (68), `j5_coverage.py` (57),
`j3_orientation.py` (54), `j2_validity.py` (53), `j6_ifc.py` (52). Move their report code into the library, as
`archlux.bench.generation` did for `j8_generation.py`, and check the outputs
byte for byte against the real data (`D:/archlux-donnees`).

**Synthetic half paid off 2026-12-15**: the nine synthetic scripts over the limit
(`j7_sd_groups.py` 118 → 24 lines, `ablations.py` 88 → 16 lines, `j5_rooms.py` 83 → 21, `j4_reliability.py` 81 → 49,
`j5_coverage.py` 66 → 23, `j3_orientation.py` 62 → 35, `j6_active.py` 55 → 35,
`j2_validity.py` 53 → 20, `j6_ifc.py` 52 → 47) moved their code into `archlux.bench`
(`validity`, `orientation`, `gradient_reliability`, `coverage`, `active_campaign`,
`ablation_study`, `rooms_study`, `breakdown_study`; `data.synthetic.b1_context` gained `orientation` and
`min_areas`). Every output is byte-identical: `scripts/results.py --check` for the
fingerprinted ones, a run before and after for `ablations.py`, `j5_rooms.py` and `j7_sd_groups.py`.
`tests/test_experiment_size.py` names the 10 corpus scripts still over the limit
(`j7_*`, `j8_*`, `j9_*`) and fails on any new one. Paid off when that list is empty.

### D4. Not measured at closure

- Coverage, remeasured 2026-12-15 on `main` (`10811d8`): **95.1 % lines** (gate met),
  **84.8 % branches** (gate unmet), 93.0 % combined. **Paid off the same day**: tests for
  the untested Swiss Dwellings loaders, the decomposition refusals and horizontal cuts,
  the conformal, acquisition, registry, surrogate and run-report refusals bring it to
  **97.0 % lines, 90.2 % branches**; `fail_under = 95.5` (combined) and
  `scripts/check_coverage.py` (each gate on its own) run in CI.
- Coverage: gate ≥ 95 % lines and ≥ 90 % branches. Branch coverage was already
  measured, but only as the combined figure (`CHANGELOG.md`: "total branch coverage
  90.57 %", lines and branches together). Measured 2026-10-10 on this branch
  (`pytest --cov=archlux --cov-branch`, 2870 passed): **93.8 % lines** (5645/6021),
  **81.5 % branches** (1378/1690), 91.1 % combined. Both gates unmet; branches are the
  larger gap.
- Fresh `python-design-patterns` and `review-and-refactor` review: gate 0 Critical,
  0 Major; not run.

### D5. mypy on `experiments/`

`mypy src` is clean; `mypy src experiments` reports 29 errors in 10 files (all
pre-existing in the scripts). Recounted 2026-12-15: 79 errors in 17 files.
**Paid off 2026-12-15**: the scripts are annotated (type-only changes; every
reproducible output is still byte-identical, `scripts/results.py --check`), the
`bench.breakdown` and `bench.ensemble` signatures accept arrays as they already did at
run time, and CI runs `mypy src/ examples/ experiments/`.
