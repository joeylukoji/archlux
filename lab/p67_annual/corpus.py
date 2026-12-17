"""Corpus of realistic multi-room houses with their windows, for the annual study.

Each house comes from the B12 pipeline (``lab/archlux_by_models``): drawn by
``housegen`` and ``builder_style``, rasterised, read by ``read_raster``, corrected by
``legalize`` (tiling on) and certified. The windows read on the image are set again on
the corrected walls, exactly as ``reconstruct.house_of`` does, and stored as archlux
``Wall`` / ``Opening`` pairs: one wall per window, equal to the window segment, with an
opening covering it (``s = 0.5``, ``relative_width = 1``). Exterior walls do not move
under ``legalize`` (the outline is fixed), so these windows stay valid.

Usage: python lab/p67_annual/corpus.py OUT.pkl N
"""

from __future__ import annotations

import pickle
import sys
import warnings
from pathlib import Path

LAB = Path(__file__).resolve().parents[1] / "archlux_by_models"
sys.path.insert(0, str(LAB))

import defect_bench as db  # noqa: E402
import realistic_bench as rb  # noqa: E402
import reconstruct  # noqa: E402
from shapely.geometry import LineString  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

import archlux as ax  # noqa: E402
from archlux.data.plan_labels import french_house_regulation  # noqa: E402
from archlux.data.raster_plans import read_raster  # noqa: E402
from archlux.light.protocol import Glazing  # noqa: E402
from archlux.types import Opening, Wall  # noqa: E402


def windows(reading, plan) -> Glazing:
    """The windows read on the image, set on the corrected plan, in the plan frame."""
    source = reconstruct.rooms_of(plan, reading.drawn.origin)
    by_index = {}
    for rid in source:
        match = reconstruct._INDEX.match(rid)
        if match:
            by_index[int(match.group(1))] = rid
    shapes = {index: source[rid][0] for index, rid in by_index.items()}
    building = unary_union([shape for shape, _ in source.values()])
    closed = building.buffer(0.02, join_style=2).buffer(-0.02, join_style=2)
    outside = building.envelope.buffer(5).difference(closed)
    ox, oy = reading.drawn.origin
    walls, openings = [], []
    for _op, kind, ends in reconstruct._placed(reading.openings, shapes, outside):
        if kind != "window":
            continue
        (ax_, ay), (bx, by) = LineString(ends).coords
        a, b = (ax_ - ox, ay - oy), (bx - ox, by - oy)
        k = len(walls)
        walls.append(Wall(id=f"w{k}", a=a, b=b))
        openings.append(Opening(id=f"o{k}", wall_id=f"w{k}", s=0.5, relative_width=1.0))
    return Glazing(walls=tuple(walls), openings=tuple(openings))


def build(house) -> dict:
    """Read, correct and certify one house; return what the study needs."""
    rgb = rb.load(house, db.PX)
    labels = rb.oracle_labels(house, db.PX)
    reading = read_raster(rgb, labels=labels, regulation=french_house_regulation())
    drawn = reading.drawn
    plan = ax.legalize(drawn.plan, drawn.ctx, tiling=True, merges=drawn.merges)
    return {
        "name": house.name,
        "plan": plan,
        "ctx": drawn.ctx,
        "merges": drawn.merges,
        "glazing": windows(reading, plan),
        "certified": bool(plan.certificate and plan.certificate.geometry.valid),
    }


def main(out: str, n: int) -> None:
    """Build ``n`` houses (every template in turn) and pickle them."""
    warnings.filterwarnings("ignore")
    corpus = []
    houses = db.houses(n)
    rb.render(houses, db.PX)  # the images of houses past the cached ones
    for house in houses:
        try:
            corpus.append(build(house))
        except Exception as error:  # a house the reader cannot read is reported, not fatal
            print(house.name, "skipped:", type(error).__name__, error)
            continue
        item = corpus[-1]
        print(
            item["name"],
            len(item["plan"].rooms),
            "rooms",
            len(item["glazing"].openings),
            "windows",
            "certified" if item["certified"] else "NOT certified",
            flush=True,
        )
    Path(out).write_bytes(pickle.dumps(corpus))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
