"""Debug run of the raster reader on the user's image: region map and legalization."""

import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
from PIL import Image

import archlux as ax
from archlux.data.raster_plans import read_raster

warnings.simplefilter("ignore")
HERE = "lab/archlux_by_models"
rgb = np.asarray(Image.open(f"{HERE}/plans/user_house.webp").convert("RGB"))
labels_text = Path(f"{HERE}/plans/user_house_labels.json").read_text(encoding="utf-8")
labels = [tuple(x) for x in json.loads(labels_text)["labels"]]
kw = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
t = time.time()
rd = read_raster(rgb, labels=labels, **kw)
print("scale px/m", round(rd.px_per_m, 2), "time", round(time.time() - t, 1))
d = rd.drawn
print("notes", d.notes)
print("exterior", d.exterior)
for rid, lab in d.labels:
    print(f"  {rid:40s} {d.room_area(rid):6.2f} m2  {lab}")
pal = np.random.default_rng(3).integers(60, 255, (int(rd.rooms_px.max()) + 1, 3))
pal[0] = 255
Image.fromarray(pal[rd.rooms_px].astype(np.uint8)).crop((440, 0, 1600, 1000)).save(
    "/tmp/claude-0/s/803225393776/scratchpad/img/rooms_px_c.png"
)
try:
    out = ax.legalize(d.plan, d.ctx, tiling=True, merges=d.merges)
    rep = out.certificate.report()
    print(
        "valid", out.certificate.geometry.valid, rep.split("Maximum displacement")[1].split("\n")[0]
    )
except Exception as e:
    print("FAIL", type(e).__name__, str(e)[:300])
