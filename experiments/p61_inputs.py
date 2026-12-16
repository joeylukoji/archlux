"""PLAN.md 6.1 inputs: every generated plan the repository publishes, rebuilt from its sheet.

The HouseDiffusion outputs of J8 (`j8_plans_*.jsonl`) are not in the repository; their
published before/after sheets are. As `j9_inputs.py` did for the divers repaired sheets,
this rebuilds the **proposed** (generated) plan of every sheet of
`results/visuals/<conditioning>/<outcome>/` (three conditionings, three J8 outcomes),
to about 1 mm, with the size of `results/j8_<conditioning>_raw.csv`. Plan names are
`<conditioning>/<sheet>`. Output: `results/p61_inputs.json`, sheets fingerprinted.

Usage: p61_inputs.py
"""

import csv
import hashlib
import json
import runpy
from pathlib import Path

from archlux.io.json_io import to_dict

J9 = runpy.run_path("experiments/j9_inputs.py", run_name="j9_inputs")  # rebuild, _panels
OUT = Path("results/p61_inputs.json")
plans: dict[str, object] = {}
for conditioning in ("divers", "etoile", "plausible"):
    raw = Path(f"results/j8_{conditioning}_raw.csv")
    with raw.open(encoding="utf-8", newline="") as handle:
        sizes = {row["plan_id"]: float(row["size_m"]) for row in csv.DictReader(handle)}
    for sheet in sorted(Path(f"results/visuals/{conditioning}").glob("*/hd*.svg")):
        proposed = J9["rebuild"](J9["_panels"](sheet)[0], sizes[sheet.stem])
        plans[f"{conditioning}/{sheet.stem}"] = {
            "conditioning": conditioning,
            "j8_outcome": sheet.parent.name,
            "size_m": sizes[sheet.stem],
            "proposed": to_dict(proposed),
            "sources": {str(sheet): hashlib.sha256(sheet.read_bytes()).hexdigest()},
        }
note = (
    "HouseDiffusion plans rebuilt from the published J8 sheets to about 1 mm, outline at "
    "the origin; not the original generator output (j8_plans_*.jsonl is not available)."
)
document = {"note": note, "snap_mm": J9["SNAP_MM"], "plans": plans}
OUT.write_text(json.dumps(document, indent=1, sort_keys=True) + "\n", encoding="utf-8")
print(f"{len(plans)} plans -> {OUT}")
