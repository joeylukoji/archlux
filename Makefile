# Figures of results/ (PLAN.md phase 2). The runner is portable: on Windows, call
# `python scripts/results.py` directly with the same options.
PYTHON ?= python
# Empty when archlux is installed (pip install -e .); `make PYTHONPATH_SRC=PYTHONPATH=src`
# otherwise.
PYTHONPATH_SRC ?=

.PHONY: results check-results results-corpus check-complexity reproduce reconcile paper

# Every bench that runs without the restricted corpora (B1-B5, the selection protocols
# 6.4 included, and the ablations), then the reconciliation of the paper's numbers (B1-B9) with the
# raw files. Corpus benches (B6-B9): see docs/formulas/benchmark.md, "Reproduce".
reproduce: results
	$(PYTHONPATH_SRC) $(PYTHON) experiments/j5_selection.py results 400 10
	$(PYTHONPATH_SRC) $(PYTHON) experiments/p64_selection.py results 400 24
	$(PYTHONPATH_SRC) $(PYTHON) experiments/p67_robustness.py results
	$(PYTHONPATH_SRC) $(PYTHON) experiments/p68_decision_scenarios.py results
	$(PYTHONPATH_SRC) $(PYTHON) experiments/p65_repair_baselines.py results 90 40 5
	$(PYTHONPATH_SRC) $(PYTHON) experiments/ablations.py results 90 3
	$(PYTHONPATH_SRC) $(PYTHON) experiments/j5_coverage.py results 200
	$(PYTHONPATH_SRC) $(PYTHON) experiments/j5_coverage_summary.py results 200
	$(MAKE) reconcile

# Every number of the paper's tables from the raw files, in one command (PLAN.md
# phase 6 exit gate). Corpus benches still need `make results-corpus` first.
paper: reproduce
	@echo "paper tables: results/*.md and results/RECONCILIATION.md"

reconcile:
	$(PYTHONPATH_SRC) $(PYTHON) experiments/reconcile.py results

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
