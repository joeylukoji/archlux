"""B15: simulated designer on the measured B8 outcomes (budget 16, min width 0.50 m).

Usage: python experiments/p68_decision_scenarios.py [RESULTS_DIR]. Writes p68_decision_scenarios.md.
"""

import csv
import sys
from collections import defaultdict
from pathlib import Path

from archlux.bench.designer_simulation import Outcome, simulate_designer

R = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
programs: dict[str, list[Outcome]] = defaultdict(list)
for name in ("j8_etoile_raw.csv", "j8_plausible_raw.csv", "j8_divers_raw.csv"):
    for r in csv.DictReader((R / name).open(encoding="utf-8")):
        if r["mode"] == "pavage" and r["budget"] == "16" and r["min_width"] == "0.50":
            ok = r["status"] == "ok"
            rel = float(r["relative_displacement"]) if ok else 0.0
            programs[r["program"]].append(Outcome(ok, rel, float(r["time_ms"])))
out = [f"# B15: simulated designer ({len(programs)} programs, 2000 draws each)", ""]
out += [
    "| tolerance | requests | success | mean requests | mean time (ms) |",
    "|---|--:|--:|--:|--:|",
]
for tol in (None, 0.3, 0.2, 0.1):
    for k in (1, 3, 5):
        s = simulate_designer(programs, max_requests=k, tolerance=tol)
        out.append(
            f"| {tol or 'none'} | {k} | {s.success:.1%} | {s.requests:.1f} | {s.time_ms:.1f} |"
        )
(R / "p68_decision_scenarios.md").write_text("\n".join(out) + "\n", encoding="utf-8")
