"""Within-plan Spearman restricted to rectangles that have a window (no zero-vs-lit gift).

Usage: python lab/p67_annual/lit_only.py LABEL_DIR OUT.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from validate import table, within_plan


def main(label_dir: str, out: str) -> None:
    """Score the closed forms on lit rectangles only, per climate."""
    t = table(Path(label_dir))
    lit = t["basis"][:, 0] > 0
    result = {"lit_share": float(lit.mean())}
    for climate in sorted(set(t["climate"])):
        m = lit & (t["climate"] == climate)
        result[climate] = {
            name: within_plan(t["plan"][m], t["sda"][m], t[name][m])
            for name in ("split_flux", "facade")
        }
        result[climate]["facade_lux"] = within_plan(t["plan"][m], t["mean_lux"][m], t["facade"][m])
    Path(out).write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
