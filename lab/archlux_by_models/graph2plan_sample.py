"""Sample Graph2Plan's raw boxes on its RPLAN test split, on CPU.

Usage (with a Python that has torch and torchvision, run with ``-I``)::

    python -I graph2plan_sample.py <Graph2plan clone> <Network/data/data_test.mat> out.json [n]

Graph2Plan ships no licence file: its code and weights are **not** in this repository.
This script only imports them from a clone given on the command line (see
``results/graph2plan.md`` for the commit and checksums). It follows the network test
of the clone's ``PostProcess/test.py``: boundary, layout graph and the coarse room
attributes of each test item in, then the network's refined boxes (``boxes_refine``)
out, **without** ``App.align`` (a Matlab aligner) or ``App.decorate``: archlux is the
only corrector. The output is the layout read by ``box_bench.py``.
"""

import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import scipy.io as sio
import torch

repo, mat, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
n_max = int(sys.argv[4]) if len(sys.argv) > 4 else 10**9
sys.path.insert(0, str(repo / "PostProcess"))
from g2p.box_utils import centers_to_extents  # noqa: E402
from g2p.floorplan import FloorPlan  # noqa: E402
from g2p.model import Model  # noqa: E402

torch.manual_seed(17)
torch.set_flush_denormal(True)  # denormals make the CPU convolutions about 30x slower
torch.set_num_threads(int(os.environ.get("G2P_THREADS", "2")))
model = Model()
model.load_state_dict(torch.load(repo / "Interface/model/model.pth", map_location="cpu"))
model.eval()


def to_pixels(boxes):
    """Centre-size boxes in [0, 1] to (x0, y0, x1, y1) in the 256-pixel frame."""
    return (centers_to_extents(boxes) * 255).reshape(-1, 4).cpu().numpy().tolist()


records, start = [], time.time()
for item in sio.loadmat(mat, squeeze_me=True, struct_as_record=False)["data"][:n_max]:
    item.box = np.concatenate([item.gtBoxNew, item.rType.reshape(-1, 1)], axis=-1)
    item.edge = item.rEdge
    boundary, inside_box, rooms, attrs, triples = FloorPlan(item).get_test_data()
    with torch.no_grad():
        _, _, refined = model(
            rooms,
            triples,
            boundary.unsqueeze(0),
            obj_to_img=None,
            attributes=attrs,
            boxes_gt=None,
            generate=True,
            refine=True,
            relative=True,
            inside_box=inside_box,
        )
    records.append(
        {
            "name": str(item.name),
            "boundary": np.asarray(item.boundary).reshape(-1, 4).tolist(),
            "rooms": [
                {"category": int(t), "box": b}
                for t, b in zip(np.atleast_1d(item.rType), to_pixels(refined), strict=True)
            ],
        }
    )
out.write_text(json.dumps(records), encoding="utf-8")
print(f"{len(records)} plans in {time.time() - start:.0f} s, torch {torch.__version__}")
