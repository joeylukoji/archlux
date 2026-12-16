"""Read realistic builder-style plan images back into archlux, against exact ground truth.

Usage: realistic_bench.py [--px 67] [--labels oracle|none|ocr] [--seeds 5] [--out name]

For every template of ``housegen`` and seed, the house is drawn by ``builder_style``,
rasterized by Chromium (``render_many.js``), read by ``read_raster`` and certified by
``legalize``. Each ground-truth room is matched to the read room of largest overlap
(pixel space) and scored.

Label modes: ``oracle`` gives the reader the text and position of every label (what a
person, or a vision model, reads on the plan); ``none`` gives no text at all, so types
come from the drawing alone; ``ocr`` reads them with ``plan_text.read_labels``.
"""

import argparse
import io
import json
import os
import statistics
import subprocess
import time
import warnings
from pathlib import Path

import builder_style
import housegen
import numpy as np
from PIL import Image, ImageDraw

import archlux as ax
from archlux.data.plan_labels import EXTERIOR_TYPES, room_type_of
from archlux.data.raster_plans import read_raster

HERE = Path(__file__).parent
WORK = Path("/tmp/archlux_realistic")
JS = HERE / "render_many.js"


def label_text(room):
    return f"{room.label} S {room.net_area:.2f} m2".replace(".", ",")


def oracle_labels(house, px):
    ox, oy, _, _ = builder_style.frame(house, px)
    out = []
    for r in house.rooms:
        if r.type == "storage" and r.poly.area < 1.0:
            continue
        p = housegen.label_point(r.poly)
        out.append(((p.x - ox) * px, (p.y - oy) * px, label_text(r)))
    return out


def render(houses, px):
    WORK.mkdir(exist_ok=True)
    args = []
    for house in houses:
        svg = WORK / f"{house.name}_{px}.svg"
        svg.write_text(builder_style.svg(house, px), encoding="utf-8")
        args += [str(svg), str(WORK / f"{house.name}_{px}.png")]
    npm_root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
    subprocess.run(["node", str(JS), *args], check=True, env={**os.environ, "NODE_PATH": npm_root})


def _mask(shape, polygon_px):
    img = Image.new("1", (shape[1], shape[0]), 0)
    ImageDraw.Draw(img).polygon([tuple(p) for p in polygon_px], fill=1)
    return np.asarray(img, bool)


def read_masks(reading, shape):
    """Read rooms as pixel masks, keyed by room id, with their type.

    Interior rooms come from the plan handed to ``legalize``; exterior spaces, which the
    plan sets aside, from the reader's room raster.
    """
    d, s, height = reading.drawn, reading.px_per_m, shape[0]
    out = {}
    for r in d.plan.rooms:
        x0, x1 = (r.x + d.origin[0]) * s, (r.x + r.w + d.origin[0]) * s
        y1, y0 = height - (r.y + d.origin[1]) * s, height - (r.y + r.h + d.origin[1]) * s
        rid = r.id.split("__")[0]
        m = _mask(shape, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
        old = out.get(rid, (np.zeros(shape, bool), r.type))[0]
        out[rid] = (old | m, r.type)
    for index, name in enumerate(reading.names, start=1):
        kind = room_type_of(name.split(" | ")[0]) if name else None
        if kind in EXTERIOR_TYPES:
            out[f"x{index}"] = (reading.rooms_px == index, kind)
    return out


def evaluate(house, reading, px, shape, certified):
    ox, oy, _, _ = builder_style.frame(house, px)
    read = read_masks(reading, shape)
    used, rows = set(), []
    for room in sorted(house.rooms, key=lambda r: -r.poly.area):
        if room.type == "storage" and room.poly.area < 1.0:
            continue
        gt = _mask(shape, [((x - ox) * px, (y - oy) * px) for x, y in room.poly.exterior.coords])
        best, best_iou = None, 0.0
        for rid, (m, _) in read.items():
            if rid in used:
                continue
            iou = (gt & m).sum() / max(1, (gt | m).sum())
            if iou > best_iou:
                best, best_iou = rid, iou
        hit = best is not None and best_iou >= 0.3
        if hit:
            used.add(best)
        kind = read[best][1] if hit else None
        rows.append(
            {
                "room": room.label,
                "type": room.type,
                "iou": round(float(best_iou), 3) if hit else 0.0,
                "read_type": kind,
                "type_ok": kind is not None and _same_type(kind, room.type),
            }
        )
    found = [r for r in rows if r["iou"] >= 0.5]
    m = {
        "plan": house.name,
        "rooms": len(rows),
        "found": len(found),
        "mean_iou": round(statistics.mean(r["iou"] for r in rows), 3),
        "types_ok": sum(r["type_ok"] for r in rows),
        "extra": len(read) - len(used),
        "valid": certified,
        "scale_err": round(reading.px_per_m / px - 1, 4),
        "detail": rows,
    }
    m["score"] = score(m)
    return m


def _same_type(read_type, true_type):
    if read_type == true_type:
        return True
    return {read_type, true_type} <= {"storage", "laundry", "shaft"} or {read_type, true_type} <= {
        "entry",
        "hallway",
    }


def score(m):
    n = m["rooms"]
    pts = 3.0 * m["found"] / n  # every room found (IoU >= 0.5)
    pts += 2.0 * min(1.0, max(0.0, (m["mean_iou"] - 0.5) / 0.4))  # mean IoU 0.5 -> 0, 0.9 -> 2
    pts += 2.0 * m["types_ok"] / n  # right type
    pts += 2.0 if m["valid"] else 0.0  # certified
    pts += 1.0 if m["extra"] == 0 else 0.5 if m["extra"] <= 1 else 0.0  # no phantom room
    return round(pts, 2)


def load(house, px, webp=0):
    """The rendered image; with ``webp``, re-encoded at that quality, as a plan sent by mail."""
    image = Image.open(WORK / f"{house.name}_{px}.png").convert("RGB")
    if webp:
        buffer = io.BytesIO()
        image.save(buffer, "WEBP", quality=webp)
        image = Image.open(buffer).convert("RGB")
    return np.asarray(image)


def read_case(house, px, mode, webp=0):
    rgb = load(house, px, webp)
    if mode == "oracle":
        labels = oracle_labels(house, px)
    elif mode == "ocr":
        from archlux.data.plan_text import read_labels

        labels = read_labels(rgb)
    else:
        labels = ()
    start = time.perf_counter()
    reading = read_raster(rgb, labels=labels, px_per_m=None if labels else px)
    try:
        out = ax.legalize(
            reading.drawn.plan, reading.drawn.ctx, tiling=True, merges=reading.drawn.merges
        )
        certified = out.certificate is not None and out.certificate.geometry.valid
    except Exception:
        certified = False
    m = evaluate(house, reading, px, rgb.shape[:2], certified)
    m["seconds"] = round(time.perf_counter() - start, 2)
    return m


def main():
    warnings.simplefilter("ignore")
    parser = argparse.ArgumentParser()
    parser.add_argument("--px", type=int, default=67)
    parser.add_argument("--labels", default="oracle")
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--only", default="")
    parser.add_argument("--out", default="")
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--webp", type=int, default=0)
    args = parser.parse_args()
    templates = [t for t in housegen.TEMPLATES if not args.only or t in args.only.split(",")]
    houses = [housegen.generate(t, s) for t in templates for s in range(args.seeds)]
    if not args.no_render:
        render(houses, args.px)
    results = []
    for house in houses:
        try:
            m = read_case(house, args.px, args.labels, args.webp)
        except Exception as exc:
            m = {"plan": house.name, "score": 0.0, "error": f"{type(exc).__name__}: {exc}"[:200]}
        results.append(m)
        print(
            f"{m['plan']:22} score={m['score']:5}  "
            + (
                f"found={m['found']}/{m['rooms']} iou={m['mean_iou']} types={m['types_ok']} "
                f"extra={m['extra']} valid={m['valid']} scale={m['scale_err']:+.3f} t={m['seconds']}s"
                if "error" not in m
                else m["error"]
            )
        )
    mean = statistics.mean(r["score"] for r in results)
    print(f"MEAN SCORE {mean:.2f} / 10 over {len(results)} plans")
    if args.out:
        (HERE / "results" / f"realistic_{args.out}.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
