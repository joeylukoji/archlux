"""Redraw a plan read and corrected by archlux in the builder's style, next to the image.

``house_of(reading, plan)`` turns the certified plan back into a :class:`housegen.House`:
the corrected room shapes, the covered spaces, and every door and window the reader found,
set again on the corrected walls with :func:`archlux.data.raster_openings.place_opening`.
``figure(rgb, reading, plan, path)`` draws that house with :mod:`builder_style` (walls,
doors with their swing, windows, sanitary fixtures, kitchen counter, red labels with the
net area, overall dimensions) beside the image read, so both panels look alike.
"""

from __future__ import annotations

import base64
import io
import re
from collections import defaultdict
from html import escape

import builder_style
import housegen
import numpy as np
from PIL import Image
from shapely import set_precision
from shapely.affinity import scale, translate
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from archlux.data.plan_labels import EXTERIOR_TYPES, room_type_of
from archlux.data.raster_marks import blue_ink
from archlux.data.raster_openings import place_opening

_INDEX = re.compile(r"r(\d+)_")
REACH, ARM = 2.8, 0.8  # an L counter: 2.6 m and 1.8 m long, 0.6 m deep, from its corner


def rooms_of(plan, origin):
    """Room id -> (shape in source metres, type); the rectangles of one room are fused."""
    shapes, types = defaultdict(list), {}
    for r in plan.rooms:
        rid = r.id.split("__")[0]
        shapes[rid].append(box(r.x, r.y, r.x + r.w, r.y + r.h))
        types[rid] = r.type
    return {rid: (translate(_fused(parts), *origin), types[rid]) for rid, parts in shapes.items()}


def _fused(parts):
    """One shape from rectangles that touch: snapped first, so float noise leaves no gap."""
    return unary_union([set_precision(part, 1e-4) for part in parts])


def covered_of(reading):
    """Covered spaces as (name, type, box in source metres), from the room raster."""
    out, s = [], reading.px_per_m
    height = reading.rooms_px.shape[0]
    for index, name in enumerate(reading.names, start=1):
        first = name.split(" | ")[0]
        kind = room_type_of(first)
        if kind not in EXTERIOR_TYPES:
            continue
        rows, cols = np.nonzero(reading.rooms_px == index)
        space = box(
            cols.min() / s,
            (height - rows.max() - 1) / s,
            (cols.max() + 1) / s,
            (height - rows.min()) / s,
        )
        out.append((_title(first), kind, space))
    return out


def _core(geom):
    return geom if geom.geom_type == "Polygon" else max(geom.geoms, key=lambda g: g.area)


def _title(name):
    return name.split(" | ")[0].split(" S ")[0] or "?"


def house_of(reading, plan, rgb=None) -> housegen.House:
    """The corrected plan as a house in paper metres (y down), openings included.

    With the image ``rgb``, the kitchen counter is drawn in the corner where the image
    has it.
    """
    height = reading.rooms_px.shape[0] / reading.px_per_m

    def paper(geom):  # snapped to 0.1 mm, so rooms that touch share their edges exactly
        return set_precision(translate(scale(geom, 1, -1, origin=(0, 0)), 0, height), 1e-4)

    names = dict(reading.drawn.labels)
    source = rooms_of(plan, reading.drawn.origin)
    rooms, by_index = [], {}
    for rid, (shape, kind) in source.items():
        rooms.append(housegen.Room(rid, _title(names.get(rid, rid)), kind, False, paper(shape)))
        match = _INDEX.match(rid)
        if match:
            by_index[int(match.group(1))] = rid
    for k, (title, kind, space) in enumerate(covered_of(reading)):
        rooms.append(housegen.Room(f"covered_{k}", title, kind, True, paper(space)))
    house = housegen.House("reconstruction", rooms)
    if rgb is not None:
        house.counter_near = {
            rid: paper(corner) for rid, corner in _counter_corners(rgb, reading, by_index, source)
        }
    house.walls = housegen._walls(house)
    for room in house.rooms:
        room.net_area = housegen.net_area(room.poly, house.walls)
    building = unary_union([shape for shape, _ in source.values()])
    closed = building.buffer(0.02, join_style=2).buffer(-0.02, join_style=2)
    outside = building.envelope.buffer(5).difference(closed)
    shapes = {index: source[rid][0] for index, rid in by_index.items()}
    house.openings = [
        housegen.Opening(kind, paper(LineString(ends)), by_index.get(op.swing, ""))
        for op, kind, ends in _placed(reading.openings, shapes, outside)
    ]
    return house


def _counter_corners(rgb, reading, by_index, source):
    """(room id, corner in source metres) of each kitchen: the convex corner whose two
    counter arms hold the most blue ink, door swings being far fewer strokes."""
    blue = blue_ink(rgb)
    s, height = reading.px_per_m, rgb.shape[0]
    for index, rid in by_index.items():
        shape, kind = source[rid]
        if kind != "living_kitchen":
            continue
        rows, cols = np.nonzero(blue & (reading.rooms_px == index))
        if not len(rows):
            continue
        x, y = cols / s, (height - rows) / s

        def ink(corner, x=x, y=y):
            cx, cy, sx, sy = corner
            u, v = sx * (x - cx), sy * (y - cy)  # along the two walls of the corner
            arm = (u >= 0) & (v >= 0)
            return np.sum(arm & (((u <= REACH) & (v <= ARM)) | ((u <= ARM) & (v <= REACH))))

        corners = builder_style._convex_corners(_core(shape))
        if corners:
            cx, cy, _, _ = max(corners, key=ink)
            yield rid, Point(cx, cy)


def _placed(openings, shapes, outside):
    """(opening, kind, ends) of each opening set again on the corrected walls."""
    for op in openings:
        if any(i and i not in shapes for i in op.rooms):
            continue  # a room archlux dropped or merged
        sides = [shapes.get(i) for i in op.rooms]
        near, far = sides if sides[0] is not None else sides[::-1]
        if near is None:
            continue
        ends = place_opening(op, near, outside if far is None else far)
        if ends is not None:
            yield op, "entry" if op.kind == "door" and far is None else op.kind, ends


def _crop(rgb, margin=20):
    ink = rgb.min(axis=-1) < 230
    rows, cols = np.nonzero(ink)
    r0, c0 = max(0, rows.min() - margin), max(0, cols.min() - margin)
    return r0, rows.max() + margin, c0, cols.max() + margin


def _png(rgb) -> str:
    buffer = io.BytesIO()
    Image.fromarray(rgb).save(buffer, "WEBP", quality=82)
    return base64.b64encode(buffer.getvalue()).decode()


def figure(rgb, reading, plan, path, caption="", lines=()):
    """Write the side-by-side SVG; return the net area of each redrawn room and space.

    ``lines`` are extra caption lines, e.g. the corrections archlux made.
    """
    r0, r1, c0, c1 = _crop(rgb)
    crop = rgb[r0:r1, c0:c1]
    h, w = crop.shape[:2]
    house = house_of(reading, plan, rgb)
    drawing = builder_style.svg(house, reading.px_per_m)
    dw, dh = (int(v) for v in re.search(r'width="(\d+)" height="(\d+)"', drawing).groups())
    text = [t for t in (caption, *lines) if t]
    top = max(h, dh)
    captions = "".join(
        f'<text x="10" y="{top + 26 * (k + 1)}" font-size="18" '
        f'font-family="Liberation Sans">{escape(t)}</text>'
        for k, t in enumerate(text)
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w + dw + 20}" '
        f'height="{top + 26 * len(text) + 16}">'
        '<rect width="100%" height="100%" fill="#ffffff"/>'
        f'<image href="data:image/webp;base64,{_png(crop)}" width="{w}" height="{h}"/>'
        f'<g transform="translate({w + 20},0)">{drawing}</g>'
        f"{captions}</svg>"
    )
    path.write_text(svg + "\n", encoding="utf-8")
    return {r.label if r.exterior else r.id: r.net_area for r in house.rooms}
