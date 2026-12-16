# Figures of results/ (PLAN.md phase 2). The runner is portable: on Windows, call
# `python scripts/results.py` directly with the same options.
PYTHON ?= python
# Empty when archlux is installed (pip install -e .); `make PYTHONPATH_SRC=PYTHONPATH=src`
# otherwise.
PYTHONPATH_SRC ?=

.PHONY: results check-results results-corpus check-complexity reproduce reconcile paper lab

# Every bench that runs without the restricted corpora (B1-B5, the selection protocols
# 6.4 included, and the ablations), then the reconciliation of the paper's numbers (B1-B9) with the
# raw files. Corpus benches (B6-B9): see docs/formulas/benchmark.md, "Reproduce".
reproduce: results
	$(PYTHONPATH_SRC) $(PYTHON) experiments/j5_selection.py results 400 10
	$(PYTHONPATH_SRC) $(PYTHON) experiments/p64_selection.py results 400 24
	$(PYTHONPATH_SRC) $(PYTHON) experiments/ablations.py results 90 3
	$(PYTHONPATH_SRC) $(PYTHON) experiments/j5_coverage.py results 200
	$(PYTHONPATH_SRC) $(PYTHON) experiments/j5_coverage_summary.py results 200
	$(MAKE) reconcile

# Every number of the paper's tables from the raw files, in one command (PLAN.md
# phase 6 exit gate): `reproduce`, the phase-6 studies (6.1, 6.5, 6.6; 6.4 is in
# `reproduce`), the lab, then the reconciliation again. About 30 min on 4 cores.
# Corpus benches still need `make results-corpus` first. Optional inputs, outside the
# repository and not redistributed (provenance in paper/ARTIFACT.md):
#   make paper SD=/path/swiss-dwellings-v3.0.0.zip           6.3 (per-room surrogate)
#   make paper G2P=/path/graph2plan_320.json                  Graph2Plan, milestone 8
#   make paper DP=/path/DiffPlanner/output/output_json/b.json DiffPlanner, milestone 8
# The lab needs Node and Playwright (not in the Docker image): skipped, and said so,
# when they are missing.
HAS_PLAYWRIGHT := $(shell node -e "require('playwright')" >/dev/null 2>&1 && echo yes)

paper: reproduce
	$(if $(HAS_PLAYWRIGHT),$(MAKE) lab,@echo "lab skipped: needs Node and Playwright (make lab)")
	$(PYTHONPATH_SRC) $(PYTHON) experiments/p61_per_room.py results
	$(PYTHONPATH_SRC) $(PYTHON) experiments/p65_repair_baselines.py results 90 40 5
	$(PYTHONPATH_SRC) $(PYTHON) experiments/p66_active.py results 959
	$(if $(SD),$(PYTHONPATH_SRC) $(PYTHON) experiments/p63_baselines.py $(SD) results)
	$(if $(G2P),$(PYTHONPATH_SRC) $(PYTHON) lab/archlux_by_models/graph2plan_bench.py $(G2P))
	$(if $(DP),$(PYTHONPATH_SRC) $(PYTHON) lab/archlux_by_models/diffplanner_bench.py $(DP))
	$(MAKE) reconcile
	@echo "paper tables: results/*.md, lab/archlux_by_models/results/*.md, results/RECONCILIATION.md"

# The lab's benches on the 60 plans drawn in the repository (lab/archlux_by_models):
# each plan is rasterised by headless Chromium (Node and Playwright), read back,
# legalized and scored. About 11 min. The run on RPLAN apartments needs DiffPlanner's
# test set: python lab/archlux_by_models/run_lab.py --rplan <data_test.json>.
lab:
	$(PYTHONPATH_SRC) $(PYTHON) lab/archlux_by_models/defect_bench.py
	$(PYTHONPATH_SRC) $(PYTHON) lab/archlux_by_models/overlay_bench.py
	$(PYTHONPATH_SRC) $(PYTHON) lab/archlux_by_models/summary.py

# The reconciliation, then the paper draft rendered from it (paper/draft/PAPER.md).
reconcile:
	$(PYTHONPATH_SRC) $(PYTHON) experiments/reconcile.py results
	$(PYTHONPATH_SRC) $(PYTHON) experiments/paper_draft.py results

results:
	$(PYTHON) scripts/results.py

check-results:
	$(PYTHON) scripts/results.py --check

# make results-corpus MSD=/path/mds_V2_5.372k.csv HD=/path/j8_plans.jsonl LABEL=etoile
results-corpus:
	$(PYTHON) scripts/results.py $(if $(MSD),--msd $(MSD)) $(if $(HD),--hd $(HD) --label $(or $(LABEL),etoile))

# PLAN.md phase 4's exit gate: no function above cyclomatic complexity 10. `radon`
# itself always exits 0, so the failure comes from grep finding a violation line.
check-complexity:
	@out="$$($(PYTHON) -m radon cc src -n C)"; \
	if [ -n "$$out" ]; then echo "$$out"; echo "functions above CC 10 (split them into named helpers)"; exit 1; fi
	@echo "radon: no function above CC 10"
