"""Render the paper draft: paper/draft/PAPER.md from PAPER.template.md (PLAN.md 9.2).

Every number of the draft is a placeholder filled with the value archlux.bench.reconcile
recomputes from the raw rows of results/. Refuses a template that types a decimal or a
percentage by hand. Usage: paper_draft.py [RESULTS_DIR]. See archlux.bench.paper_draft.
"""

import sys
from pathlib import Path

from archlux.bench.paper_draft import hand_typed_numbers, render
from archlux.bench.reconcile import reconcile

RESULTS = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
DRAFT = Path("paper") / "draft"
template = (DRAFT / "PAPER.template.md").read_text(encoding="utf-8")
typed = hand_typed_numbers(template)
if typed:
    sys.exit(f"numbers typed by hand in the template: {typed}")
(DRAFT / "PAPER.md").write_text(render(template, reconcile(RESULTS)), encoding="utf-8")
