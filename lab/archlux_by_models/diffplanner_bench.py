"""Score DiffPlanner's raw generated plans with the milestone-8 benchmark (HouseDiffusion).

Usage: diffplanner_bench.py <DiffPlanner>/output/output_json/b.json

The raw boxes of stage 3 (PartitioningDiff) are used as generated, before the
repository's own ``post_processing.py`` aligner, so archlux is the only corrector.
The protocols are shared with Graph2Plan (``box_bench.py``).
"""

import json
import sys
from pathlib import Path

from box_bench import run

TYPES = {0: "living_room", 1: "bedroom", 2: "kitchen", 3: "bathroom", 4: "balcony", 5: "storage"}
HEADER = (
    "DiffPlanner (IEEE TVCG 2025), official weights, raw stage-3 boxes, boundary-conditioned "
    "RPLAN test outlines. Outline below: the **bounding box** of the rooms (milestone-8 "
    "protocol, for comparison with HouseDiffusion)."
)

if __name__ == "__main__":
    entries = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    run(entries, TYPES, model="DiffPlanner", label="diffplanner", prefix="dp", header=HEADER)
