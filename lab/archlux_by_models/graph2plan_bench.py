"""Score Graph2Plan's raw generated plans with the milestone-8 benchmark (HouseDiffusion).

Usage: graph2plan_bench.py <graph2plan_320.json>

The JSON is written by the vendor sampling script (outside the repository, see
``results/graph2plan.md``): for each of the first 320 RPLAN test items of Graph2Plan's
own split, the network's refined boxes (``boxes_refine``), **before** the Matlab
aligner of its ``PostProcess`` folder, so archlux is the only corrector. The protocols
are DiffPlanner's (``box_bench.py``).
"""

import json
import sys
from pathlib import Path

from box_bench import run

# Graph2Plan's 13 interior categories (PostProcess/g2p/utils.py, ``room_label``).
TYPES = {
    0: "living_room",  # LivingRoom
    1: "bedroom",  # MasterRoom
    2: "kitchen",
    3: "bathroom",
    4: "dining",  # DiningRoom
    5: "bedroom",  # ChildRoom
    6: "office",  # StudyRoom
    7: "bedroom",  # SecondRoom
    8: "bedroom",  # GuestRoom
    9: "balcony",
    10: "entry",  # Entrance
    11: "storage",
    12: "storage",  # Wall-in (closet)
}
HEADER = (
    "Graph2Plan (SIGGRAPH 2020), official weights `Interface/model/model.pth`, raw refined "
    "boxes before the Matlab aligner, RPLAN test split conditioned on boundary, layout "
    "graph and coarse room attributes. Outline below: the **bounding box** of the rooms "
    "(milestone-8 protocol, for comparison with HouseDiffusion)."
)

PROVENANCE = """
## Provenance

| | |
|---|---|
| Model | Graph2Plan: Hu, Huang, Tang, van Kaick, Zhang, Huang, *Graph2Plan: Learning Floorplan Generation from Layout Graphs*, ACM TOG 39(4), SIGGRAPH 2020 |
| Code and weights | <https://github.com/HanHan55/Graph2plan>, commit `3e53c474c770535c45eadea980a0e032fbcd6e11` (2023-03-24); weights `Interface/model/model.pth`, SHA-256 `08046c64b993d1c3382f5dbb37755095c372fff540f5c7502262b1abf7584140` |
| Licence | **none**: the repository has no licence file. Code and weights are used for this measurement only, downloaded to a scratch directory, and nothing of them is in this repository. |
| Test data | `Network/data/data_test.mat` of the release asset <https://github.com/HanHan55/Graph2plan/releases/download/data/Data.zip> (SHA-256 `e88f1c52eb065a4441f9675f6f5401e3e46add4b3ae6ad96f63fb527b6958cd3`; the `.mat` file: `0d5c5ab345cab5b7effed48d15bedc837e8db2aac9f74c85e0a85abeb672640b`): 12,110 RPLAN test items, the **first 320** used. RPLAN (Wu et al., SIGGRAPH Asia 2019) is distributed for research. 318 of these 320 outlines are those of the DiffPlanner bench, which uses the same preprocessed split. |
| Sampling | `graph2plan_sample.py` (this folder): the network test of `PostProcess/test.py` (boundary, layout graph and coarse attributes of each test item), CPU, torch 2.6.0, torchvision 0.21.0, Python 3.13, 2 threads, seed 17, denormals flushed (identical boxes, 30 times faster). 320 plans in 300 s on a shared 4-CPU machine. Output: `boxes_refine`, the network's last stage, **before** `App.align` (Matlab) and `App.decorate`. Output file SHA-256 `f650db89b96419233a6129641ea814511e19612bbc4e50e5741c5c374d6f2ca5`; two runs gave identical boxes. |
| Categories | 13 Graph2Plan categories mapped to archlux types (`TYPES` in `graph2plan_bench.py`): the four bedroom kinds → `bedroom`, study → `office`, dining → `dining`, entrance → `entry`, storage and wall-in → `storage`, balcony set aside as exterior. |

Commands:

```bash
git clone https://github.com/HanHan55/Graph2plan.git && git -C Graph2plan checkout 3e53c47
curl -LO https://github.com/HanHan55/Graph2plan/releases/download/data/Data.zip
unzip Data.zip Network/data/data_test.mat -d data
python -I lab/archlux_by_models/graph2plan_sample.py Graph2plan data/Network/data/data_test.mat graph2plan_320.json 320
python lab/archlux_by_models/graph2plan_bench.py graph2plan_320.json
```

**Conditioning, read before comparing.** Graph2Plan's network test feeds each room a
coarse attribute taken from the **ground-truth** test plan: its cell in a 5-by-5 grid of the
outline's bounding box and one of 10 area levels. In the interactive tool these come from
a retrieved training plan instead. DiffPlanner generates its rooms from the outline alone.
Graph2Plan therefore starts closer to a real plan; what is measured here is the same thing
as for DiffPlanner, how far archlux carries its raw boxes, not which model is better.
"""

if __name__ == "__main__":
    entries = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    run(
        entries,
        TYPES,
        model="Graph2Plan",
        label="graph2plan",
        prefix="g2p",
        header=HEADER,
        notes=PROVENANCE,
    )
