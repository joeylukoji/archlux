"""Draw a house like a French builder's plan: grey walls, green windows, door swings, red labels.

The look copies ``plans/user_house.webp``: thick grey exterior walls with a dark edge,
thin double-line partitions, green window frames marked ``VR``, blue door swings, cyan
sanitary fixtures, a blue kitchen counter, red two-line labels ``Name`` / ``S 12,16 m2``,
dimension chains outside, porches and covered terraces in dashed blue with black posts.

``svg(house, px_per_m)`` returns the drawing; ``frame(house, px_per_m)`` maps plan
metres (y down) to image pixels, so the ground truth can be compared with a reading.
"""

from __future__ import annotations

import math
from xml.sax.saxutils import escape

from housegen import EXTERIOR_WALL, House, label_point
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

MARGIN_M = 2.2
RED, GREEN, BLUE, CYAN, DOOR = "#c8202a", "#1f9a3c", "#2340d8", "#22a6a0", "#1b2a80"


def frame(house: House, px_per_m: float):
    """(offset_x, offset_y, width_px, height_px): pixel = (x - ox) * s, (y - oy) * s."""
    minx, miny, maxx, maxy = unary_union([r.poly for r in house.rooms]).bounds
    ox, oy = minx - MARGIN_M, miny - MARGIN_M
    w = (maxx - minx + 2 * MARGIN_M) * px_per_m
    h = (maxy - miny + 2 * MARGIN_M) * px_per_m
    return ox, oy, int(math.ceil(w)), int(math.ceil(h))


def _path(geom) -> str:
    parts = []
    for poly in getattr(geom, "geoms", [geom]):
        if poly.is_empty or poly.geom_type != "Polygon":
            continue
        for ring in [poly.exterior, *poly.interiors]:
            pts = " ".join(f"{x:.3f},{y:.3f}" for x, y in ring.coords)
            parts.append(f"M{pts}Z")
    return " ".join(parts)


def _normal(edge: LineString):
    (x0, y0), (x1, y1) = edge.coords[0], edge.coords[-1]
    length = math.hypot(x1 - x0, y1 - y0)
    return (x1 - x0) / length, (y1 - y0) / length, -(y1 - y0) / length, (x1 - x0) / length


def _cut(edge: LineString, depth: float) -> Polygon:
    return edge.buffer(depth / 2, cap_style=2)


def _door(op, rooms) -> list[str]:
    ux, uy, nx, ny = _normal(op.edge)
    (x0, y0), (x1, y1) = op.edge.coords[0], op.edge.coords[-1]
    width = op.edge.length
    into = rooms.get(op.into)
    # swing towards the room the door opens into
    mid = op.edge.interpolate(0.5, normalized=True)
    if into is not None and not into.poly.contains(type(mid)(mid.x + nx * 0.3, mid.y + ny * 0.3)):
        nx, ny = -nx, -ny
    hx, hy, fx, fy = (x0, y0, x1, y1) if op.hinge_at_start else (x1, y1, x0, y0)
    lx, ly = hx + nx * width, hy + ny * width
    sweep = 0 if (fx - hx) * ny - (fy - hy) * nx > 0 else 1
    return [
        f'<line x1="{hx:.3f}" y1="{hy:.3f}" x2="{lx:.3f}" y2="{ly:.3f}" stroke="{GREEN}" stroke-width="0.04"/>',
        f'<path d="M{lx:.3f},{ly:.3f} A{width:.3f},{width:.3f} 0 0 {sweep} {fx:.3f},{fy:.3f}" '
        f'fill="none" stroke="{DOOR}" stroke-width="0.025"/>',
    ]


def _window(op) -> list[str]:
    frame_poly = _cut(op.edge, EXTERIOR_WALL)
    ux, uy, nx, ny = _normal(op.edge)
    mid = op.edge.interpolate(0.5, normalized=True)
    out = [f'<path d="{_path(frame_poly)}" fill="#ffffff" stroke="{GREEN}" stroke-width="0.035"/>']
    for k in (-0.03, 0.03):
        a = op.edge.parallel_offset(k) if hasattr(op.edge, "parallel_offset") else op.edge
        (ax_, ay), (bx, by) = a.coords[0], a.coords[-1]
        out.append(
            f'<line x1="{ax_:.3f}" y1="{ay:.3f}" x2="{bx:.3f}" y2="{by:.3f}" stroke="{GREEN}" stroke-width="0.02"/>'
        )
    out.append(
        f'<text x="{mid.x:.3f}" y="{mid.y + 0.04:.3f}" font-size="0.11" fill="{BLUE}" '
        f'font-family="Liberation Sans" text-anchor="middle">VR</text>'
    )
    return out


def _rect(xa, ya, xb, yb) -> Polygon:
    return box(min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb))


def _fixtures(house: House) -> list[str]:
    out = []
    for r in house.interior:
        x0, y0, x1, y1 = r.poly.bounds
        inner = r.poly.buffer(-0.12, join_style=2)
        if inner.is_empty:
            continue
        ix0, iy0, ix1, iy1 = inner.bounds
        if r.type == "wc":
            cx, cy = (ix0 + ix1) / 2, iy0 + 0.05
            out.append(
                f'<rect x="{cx - 0.2:.3f}" y="{cy:.3f}" width="0.4" height="0.18" fill="none" stroke="{CYAN}" stroke-width="0.025"/>'
                f'<ellipse cx="{cx:.3f}" cy="{cy + 0.45:.3f}" rx="0.18" ry="0.26" fill="none" stroke="{CYAN}" stroke-width="0.025"/>'
            )
        elif r.type == "bathroom" and (ix1 - ix0) > 1.2:
            tub = box(ix0, iy0, ix0 + 0.72, min(iy1, iy0 + 1.68))
            if r.label == "SDE":
                tub = box(ix0, iy0, ix0 + 0.9, iy0 + 0.9)
            out.append(f'<path d="{_path(tub)}" fill="none" stroke="{CYAN}" stroke-width="0.03"/>')
            out.append(
                f'<rect x="{ix1 - 0.75:.3f}" y="{iy0:.3f}" width="0.6" height="0.45" fill="none" stroke="{CYAN}" stroke-width="0.025"/>'
                f'<ellipse cx="{ix1 - 0.45:.3f}" cy="{iy0 + 0.22:.3f}" rx="0.2" ry="0.13" fill="none" stroke="{CYAN}" stroke-width="0.02"/>'
            )
        elif r.type == "living_kitchen":
            out += _kitchen(house, r)
    return out


def _kitchen(house: House, room) -> list[str]:
    """An L counter, 0.6 m deep, in the room corner farthest from the label."""
    inner = room.poly.buffer(-0.12, join_style=2)
    ix0, iy0, ix1, iy1 = inner.bounds
    corners = [(ix0, iy0), (ix1, iy0), (ix0, iy1), (ix1, iy1)]
    label = label_point(room.poly)
    cx, cy = max(
        (c for c in corners if inner.buffer(0.01).contains(type(label)(*c))),
        key=lambda c: (c[0] - label.x) ** 2 + (c[1] - label.y) ** 2,
        default=corners[0],
    )
    sx = 1 if cx == ix0 else -1
    sy = 1 if cy == iy0 else -1
    counter = unary_union(
        [_rect(cx, cy, cx + sx * 2.6, cy + sy * 0.6), _rect(cx, cy, cx + sx * 0.6, cy + sy * 1.8)]
    ).intersection(inner)
    sink = _rect(cx + sx * 1.3, cy + sy * 0.1, cx + sx * 1.8, cy + sy * 0.5)
    return [
        f'<path d="{_path(counter)}" fill="none" stroke="{BLUE}" stroke-width="0.03"/>',
        f'<path d="{_path(sink)}" fill="none" stroke="{BLUE}" stroke-width="0.03"/>',
    ]


def _covered(house: House) -> list[str]:
    out = []
    building = house.outline()
    for r in house.rooms:
        if not r.exterior:
            continue
        free = r.poly.boundary.difference(building.buffer(0.02))
        for line in getattr(free, "geoms", [free]):
            if line.length > 0.05:
                pts = " ".join(f"{x:.3f},{y:.3f}" for x, y in line.coords)
                out.append(
                    f'<polyline points="{pts}" fill="none" stroke="{BLUE}" stroke-width="0.03" stroke-dasharray="0.25,0.12"/>'
                )
        for x, y in r.poly.exterior.coords[:-1]:
            if building.distance(type(r.poly.centroid)(x, y)) > 0.3:
                out.append(
                    f'<rect x="{x - 0.11:.3f}" y="{y - 0.11:.3f}" width="0.22" height="0.22" fill="#111"/>'
                )
    return out


def _dimensions(house: House) -> list[str]:
    out = []
    minx, miny, maxx, maxy = house.outline().bounds
    for a, b, fixed, horizontal in (
        (minx, maxx, maxy + 1.0, True),
        (miny, maxy, minx - 1.0, False),
    ):
        if horizontal:
            x1, y1, x2, y2, tx, ty, rot = a, fixed, b, fixed, (a + b) / 2, fixed - 0.06, 0
        else:
            x1, y1, x2, y2, tx, ty, rot = fixed, a, fixed, b, fixed - 0.06, (a + b) / 2, -90
        out.append(
            f'<line x1="{x1:.3f}" y1="{y1:.3f}" x2="{x2:.3f}" y2="{y2:.3f}" stroke="#333" stroke-width="0.015"/>'
            f'<text x="{tx:.3f}" y="{ty:.3f}" font-size="0.12" fill="#222" font-family="Liberation Sans" '
            f'text-anchor="middle" transform="rotate({rot} {tx:.3f} {ty:.3f})">{round((b - a) * 100)}</text>'
        )
    return out


def _labels(house: House, text_m: float) -> list[str]:
    out = []
    for r in house.rooms:
        if r.type == "storage" and r.poly.area < 1.0:
            continue
        p = label_point(r.poly)
        area = f"S {r.net_area:.2f} m2".replace(".", ",")
        out.append(
            f'<text x="{p.x:.3f}" y="{p.y - 0.02:.3f}" font-size="{text_m}" fill="{RED}" '
            f'font-family="Liberation Sans" text-anchor="middle" transform="translate({p.x:.3f} 0) scale(0.82 1) translate({-p.x:.3f} 0)">'
            f"{escape(r.label)}</text>"
            f'<text x="{p.x:.3f}" y="{p.y + text_m * 1.25:.3f}" font-size="{text_m}" fill="{RED}" '
            f'font-family="Liberation Sans" text-anchor="middle" transform="translate({p.x:.3f} 0) scale(0.82 1) translate({-p.x:.3f} 0)">'
            f"{area}</text>"
        )
    return out


def svg(house: House, px_per_m: float, *, text_m: float = 0.11, labels: bool = True) -> str:
    ox, oy, w, h = frame(house, px_per_m)
    rooms = {r.id: r for r in house.rooms}
    cuts = [
        _cut(op.edge, EXTERIOR_WALL + 0.02)
        for op in house.openings
        if op.kind in ("door", "entry", "garage_door", "window")
    ]
    walls = house.walls.difference(unary_union(cuts)) if cuts else house.walls
    exterior = walls.intersection(
        house.outline().boundary.buffer(EXTERIOR_WALL / 2 + 0.01, cap_style=2, join_style=2)
    )
    interior = walls.difference(exterior)
    body = [
        f'<rect x="{ox}" y="{oy}" width="{w / px_per_m}" height="{h / px_per_m}" fill="#ffffff"/>',
        f'<path d="{_path(interior)}" fill="#d9d9d9" stroke="#222" stroke-width="0.02"/>',
        f'<path d="{_path(exterior)}" fill="#8f8f8f" stroke="#1a1a1a" stroke-width="0.025"/>',
    ]
    body += _covered(house) + _fixtures(house)
    for op in house.openings:
        if op.kind in ("door", "entry"):
            body += _door(op, rooms)
        elif op.kind == "window":
            body += _window(op)
        elif op.kind == "garage_door":
            (x0, y0), (x1, y1) = op.edge.coords[0], op.edge.coords[-1]
            body.append(
                f'<line x1="{x0:.3f}" y1="{y0:.3f}" x2="{x1:.3f}" y2="{y1:.3f}" stroke="{GREEN}" stroke-width="0.04"/>'
            )
    body += _dimensions(house)
    if labels:
        body += _labels(house, text_m)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="{ox:.3f} {oy:.3f} {w / px_per_m:.3f} {h / px_per_m:.3f}">'
        + "\n".join(body)
        + "</svg>"
    )
