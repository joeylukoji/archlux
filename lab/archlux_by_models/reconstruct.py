"""Redraw a plan read and certified by archlux in the builder's style, next to the image.

``figure(rgb, reading, plan, path)`` writes an SVG: on the left the image read, on the
right the certified plan drawn like the source (grey exterior walls, light partitions,
red labels with the net area, dashed covered spaces with posts). The net area of a
redrawn room is its axis shape minus half of each wall around it.
"""

from __future__ import annotations

import base64
import io
from collections import defaultdict
from html import escape

import numpy as np
from PIL import Image
from shapely.affinity import translate
from shapely.geometry import Point, box
from shapely.ops import polylabel, unary_union

from archlux.data.plan_labels import EXTERIOR_TYPES, room_type_of

EXTERIOR_WALL, PARTITION = 0.24, 0.07
RED, BLUE = "#c8202a", "#2340d8"


def rooms_of(plan, origin):
    """Room id -> (shape in source metres, type); the rectangles of one room are fused."""
    shapes, types = defaultdict(list), {}
    for r in plan.rooms:
        rid = r.id.split("__")[0]
        shapes[rid].append(box(r.x, r.y, r.x + r.w, r.y + r.h))
        types[rid] = r.type
    return {
        rid: (translate(unary_union(parts), *origin), types[rid]) for rid, parts in shapes.items()
    }


def covered_of(reading):
    """Covered spaces as (name, box in source metres), from the reader's room raster."""
    out, s = [], reading.px_per_m
    height = reading.rooms_px.shape[0]
    for index, name in enumerate(reading.names, start=1):
        first = name.split(" | ")[0]
        if room_type_of(first) not in EXTERIOR_TYPES:
            continue
        rows, cols = np.nonzero(reading.rooms_px == index)
        out.append(
            (
                _title(first),
                box(
                    cols.min() / s,
                    (height - rows.max() - 1) / s,
                    (cols.max() + 1) / s,
                    (height - rows.min()) / s,
                ),
            )
        )
    return out


class Canvas:
    """Maps source metres (y up) to the pixels of a panel of the figure."""

    def __init__(self, s, height, dx=0.0):
        self.s, self.height, self.dx = s, height, dx

    def xy(self, x, y):
        return self.dx + x * self.s, self.height - y * self.s

    def path(self, geom):
        parts = []
        for poly in getattr(geom, "geoms", [geom]):
            if poly.is_empty or poly.geom_type != "Polygon":
                continue
            for ring in [poly.exterior, *poly.interiors]:
                pts = " ".join("{:.1f},{:.1f}".format(*self.xy(x, y)) for x, y in ring.coords)
                parts.append(f"M{pts}Z")
        return " ".join(parts)

    def label(self, title, area, point):
        x, y = self.xy(point.x, point.y)
        size = 0.13 * self.s
        text = f"{area:.2f}".replace(".", ",")
        style = f'font-size="{size:.1f}" fill="{RED}" text-anchor="middle" font-family="Liberation Sans"'
        return (
            f'<text x="{x:.1f}" y="{y:.1f}" {style}>{escape(title)}</text>'
            f'<text x="{x:.1f}" y="{y + 1.3 * size:.1f}" {style}>S {text} m2</text>'
        )


def _core(geom):
    return geom if geom.geom_type == "Polygon" else max(geom.geoms, key=lambda g: g.area)


def _title(name):
    return name.split(" | ")[0].split(" S ")[0] or "?"


def drawing(rooms, names, covered, canvas):
    """SVG elements of the certified plan, and the net area of each room."""
    # close the slits left between rooms that do not quite touch
    building = (
        unary_union([shape for shape, _ in rooms.values()])
        .buffer(0.1, join_style=2)
        .buffer(-0.1, join_style=2)
    )
    inner = building.buffer(-EXTERIOR_WALL / 2, join_style=2)
    outer = building.buffer(EXTERIOR_WALL / 2, join_style=2)
    body = [
        f'<path d="{canvas.path(outer)}" fill="#8f8f8f" stroke="#1a1a1a"/>',
        f'<path d="{canvas.path(inner)}" fill="#d9d9d9" stroke="#222" stroke-width="0.6"/>',
    ]
    nets = {}
    for rid, (shape, _) in rooms.items():
        net = shape.intersection(inner).buffer(-PARTITION / 2, join_style=2)
        nets[rid] = round(net.area, 2)
        body.append(
            f'<path d="{canvas.path(net)}" fill="#ffffff" stroke="#333" stroke-width="0.6"/>'
        )
        if not net.is_empty:
            body.append(
                canvas.label(_title(names.get(rid, rid)), net.area, polylabel(_core(net), 0.05))
            )
    for name, space in covered:
        pts = " ".join("{:.1f},{:.1f}".format(*canvas.xy(x, y)) for x, y in space.exterior.coords)
        dash = f"{0.25 * canvas.s:.0f},{0.12 * canvas.s:.0f}"
        body.append(
            f'<polyline points="{pts}" fill="none" stroke="{BLUE}" stroke-dasharray="{dash}"/>'
        )
        for x, y in space.exterior.coords[:-1]:
            if building.distance(Point(x, y)) > 0.3:
                px, py = canvas.xy(x, y)
                side = 0.22 * canvas.s
                body.append(
                    f'<rect x="{px - side / 2:.1f}" y="{py - side / 2:.1f}" width="{side:.1f}" height="{side:.1f}" fill="#111"/>'
                )
        free = space.difference(outer)
        if not free.is_empty:
            body.append(canvas.label(name, free.area, polylabel(_core(free), 0.05)))
            nets[name] = round(free.area, 2)
    return body, nets


def _crop(rgb, margin=20):
    ink = rgb.min(axis=-1) < 230
    rows, cols = np.nonzero(ink)
    r0, c0 = max(0, rows.min() - margin), max(0, cols.min() - margin)
    return r0, rows.max() + margin, c0, cols.max() + margin


def figure(rgb, reading, plan, path, caption=""):
    """Write the side-by-side SVG; return the net area of each redrawn room and space."""
    height = rgb.shape[0]
    r0, r1, c0, c1 = _crop(rgb)
    crop = rgb[r0:r1, c0:c1]
    h, w = crop.shape[:2]
    buffer = io.BytesIO()
    Image.fromarray(crop).save(buffer, "PNG")
    data = base64.b64encode(buffer.getvalue()).decode()
    rooms = rooms_of(plan, reading.drawn.origin)
    names = dict(reading.drawn.labels)
    canvas = Canvas(reading.px_per_m, height, dx=w + 20 - c0)
    body, nets = drawing(rooms, names, covered_of(reading), canvas)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{2 * w + 20}" height="{h + 40}">'
        '<rect width="100%" height="100%" fill="#ffffff"/>'
        f'<image href="data:image/png;base64,{data}" width="{w}" height="{h}"/>'
        f'<g transform="translate(0,{-r0})">' + "".join(body) + "</g>"
        f'<text x="10" y="{h + 28}" font-size="18" font-family="Liberation Sans">{escape(caption)}</text>'
        "</svg>"
    )
    path.write_text(svg, encoding="utf-8")
    return nets
