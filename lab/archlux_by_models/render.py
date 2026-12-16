"""Architectural SVG rendering of a plan: rooms by type, walls, names and areas.

Rooms cut into rectangles (``<id>__<k>``) are drawn as one shape. Walls are the room
boundaries: 0.10 m between rooms, 0.25 m on the outline. Used for the before / after
figures of the lab report.
"""

from __future__ import annotations

from collections import defaultdict
from html import escape

from shapely.geometry import Polygon, box
from shapely.ops import unary_union

COLOURS = {
    "living_kitchen": "#f3e3c3",
    "living_room": "#f3e3c3",
    "kitchen": "#f0d6a8",
    "dining": "#f3e3c3",
    "bedroom": "#d9e6cf",
    "bathroom": "#cfe3ee",
    "wc": "#cfe3ee",
    "hallway": "#ece8e0",
    "entry": "#ece8e0",
    "storage": "#e2dccf",
    "laundry": "#dfe6ea",
    "office": "#e3dcef",
    "garage": "#dcdcdc",
    "shaft": "#cccccc",
    "terrace": "#e8f2e0",
    "room": "#eeeeee",
}
NAMES = {
    "living_kitchen": "Living / kitchen",
    "living_room": "Living room",
    "kitchen": "Kitchen",
    "dining": "Dining",
    "bedroom": "Bedroom",
    "bathroom": "Bathroom",
    "wc": "WC",
    "hallway": "Hallway",
    "entry": "Entry",
    "storage": "Storage",
    "laundry": "Laundry",
    "office": "Office",
    "garage": "Garage",
    "shaft": "Shaft",
    "terrace": "Patio",
    "room": "Room",
}


def rooms_by_id(plan):
    """Union polygon and type of every room, rectangles of a cut room merged."""
    groups = defaultdict(list)
    kinds = {}
    for r in plan.rooms:
        rid = r.id.split("__")[0]
        groups[rid].append(box(r.x, r.y, r.x + r.w, r.y + r.h))
        kinds[rid] = r.type
    return {rid: (unary_union(g), kinds[rid]) for rid, g in groups.items()}


def _ring(geom, sx, sy):
    polys = getattr(geom, "geoms", [geom])
    out = []
    for p in polys:
        if p.geom_type != "Polygon" or p.is_empty:
            continue
        out.append(" ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in p.exterior.coords))
    return out


def panel(plan, *, title, x0, scale, height_m, labels=None, highlight=()):
    """SVG group of one plan, its bottom-left at ``x0``; returns (svg, width_px)."""
    outline = Polygon(plan.outline) if plan.outline else None
    rooms = rooms_by_id(plan)
    minx = min(min(g.bounds[0] for g, _ in rooms.values()), outline.bounds[0] if outline else 1e9)
    miny = min(min(g.bounds[1] for g, _ in rooms.values()), outline.bounds[1] if outline else 1e9)
    maxx = max(max(g.bounds[2] for g, _ in rooms.values()), outline.bounds[2] if outline else -1e9)
    top = 40

    def sx(x):
        return x0 + (x - minx) * scale

    def sy(y):
        return top + (height_m - (y - miny)) * scale

    parts = [f'<text x="{x0}" y="22" font-size="15" font-weight="600">{escape(title)}</text>']
    for rid, (geom, kind) in rooms.items():
        fill = COLOURS.get(kind, "#eeeeee")
        stroke = "#c0392b" if rid in highlight else "#222"
        for pts in _ring(geom, sx, sy):
            parts.append(
                f'<polygon points="{pts}" fill="{fill}" fill-opacity="0.85" stroke="{stroke}" '
                f'stroke-width="{0.10 * scale:.1f}" stroke-linejoin="miter"/>'
            )
    if outline is not None:
        pts = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in outline.exterior.coords)
        parts.append(
            f'<polygon points="{pts}" fill="none" stroke="#111" stroke-width="{0.25 * scale:.1f}" '
            f'stroke-linejoin="miter"/>'
        )
    for rid, (geom, kind) in rooms.items():
        c = geom.representative_point()
        name = (labels or {}).get(rid) or NAMES.get(kind, kind)
        name = name.split(" | ")[0].split(" S ")[0]
        size = max(9.0, min(13.0, scale * 0.32))
        parts.append(
            f'<text x="{sx(c.x):.1f}" y="{sy(c.y):.1f}" font-size="{size:.1f}" '
            f'text-anchor="middle">{escape(name)}</text>'
            f'<text x="{sx(c.x):.1f}" y="{sy(c.y) + size + 2:.1f}" font-size="{size - 1:.1f}" '
            f'fill="#555" text-anchor="middle">{geom.area:.1f} m²</text>'
        )
    width = (maxx - minx) * scale
    # 1 m scale bar
    yb = top + height_m * scale + 18
    parts.append(
        f'<line x1="{x0}" y1="{yb}" x2="{x0 + scale}" y2="{yb}" stroke="#111" stroke-width="3"/>'
        f'<text x="{x0 + scale + 6}" y="{yb + 4}" font-size="11">1 m</text>'
    )
    return "\n".join(parts), width


def extent(plan):
    """Width and height of a plan with its outline, in metres."""
    geoms = [g for g, _ in rooms_by_id(plan).values()]
    if plan.outline:
        geoms.append(Polygon(plan.outline))
    u = unary_union(geoms).bounds
    return u[2] - u[0], u[3] - u[1]


def compare(before, after, *, titles, labels=None, caption="", highlight=()):
    """Side-by-side SVG at one shared scale (a shrunk plan must look shrunk)."""
    plans = [p for p in (before, after) if p is not None]
    w = max(extent(p)[0] for p in plans)
    h = max(extent(p)[1] for p in plans)
    scale = min(46.0, 520.0 / max(w, h))
    gap = 50
    groups = []
    x0 = 20.0
    for plan, title in zip((before, after), titles, strict=True):
        if plan is None:
            groups.append(
                f'<text x="{x0}" y="60" font-size="15" fill="#c0392b">{escape(title)}</text>'
            )
            x0 += w * scale + gap
            continue
        svg, _ = panel(
            plan, title=title, x0=x0, scale=scale, height_m=h, labels=labels, highlight=highlight
        )
        groups.append(svg)
        x0 += w * scale + gap
    total_w = x0 + 10
    total_h = 40 + h * scale + 60
    cap = (
        f'<text x="20" y="{total_h - 10:.0f}" font-size="12" fill="#333">{escape(caption)}</text>'
        if caption
        else ""
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w:.0f}" height="{total_h:.0f}" '
        f'viewBox="0 0 {total_w:.0f} {total_h:.0f}" font-family="Helvetica, Arial, sans-serif">'
        f'<rect width="100%" height="100%" fill="white"/>{"".join(groups)}{cap}</svg>\n'
    )
