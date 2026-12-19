"""Robustness of the clustered rates (priority 4).

Usage: python experiments/p67_robustness.py [RESULTS_DIR]. Reads the raw rows of B6 (unit:
dwelling) and B8 (unit: program, shared by the conditionings); writes p67_robustness.md.
"""

import csv
import sys
from pathlib import Path

from archlux.bench.robustness import cluster_difference, cluster_row

R = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
HEAD = ["| bench | quantity | rate | n | cluster CI | design effect |", "|---|---|--:|--:|---|--:|"]


def rows(name: str) -> list[dict[str, str]]:
    return list(csv.DictReader((R / name).open(encoding="utf-8")))


B8 = ("j8_etoile_raw.csv", "j8_plausible_raw.csv", "j8_divers_raw.csv")

cases: dict[tuple[str, str, str], dict[str, bool]] = {}
for r in rows("j7_repair_raw.csv"):
    key = (r["plan_id"], r["fault"], r["amplitude_m"])
    cases.setdefault(key, {})[r["pavage"]] = r["valid_after"] == "True"
keys = sorted(cases)
unit = [k[0] for k in keys]
til, leg = [cases[k]["True"] for k in keys], [cases[k]["False"] for k in keys]
d, lo, hi = cluster_difference(til, leg, unit, seed=17)
out = ["# Robustness of clustered rates (B6, B8)", "", *HEAD]
out += [cluster_row("B6", "tiling, unit dwelling", til, unit)]
out += [cluster_row("B6", "legalize, unit dwelling", leg, unit), ""]
out += [
    f"B6 tiling minus legalize: {d:+.1%} [{lo:+.1%} ; {hi:+.1%}] ({len(set(unit))} dwellings).",
    "",
    *HEAD,
]
b8 = [r for f in B8 for r in rows(f) if r["mode"] == "pavage" and r["min_width"] == "0.50"]
for b in ("0", "4", "8", "16"):
    sel = [r for r in b8 if r["budget"] == b]
    ok, prog = [r["valid_after"] == "True" for r in sel], [r["program"] for r in sel]
    out.append(cluster_row("B8", f"budget {b}, unit program", ok, prog))
(R / "p67_robustness.md").write_text("\n".join(out) + "\n", encoding="utf-8")
