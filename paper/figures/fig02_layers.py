"""Figure 2: the framework as stacked layers, from the data to the designer.

The layout follows the second reference sent by the authors: flat slabs seen from above
and to the front, one per layer, each carrying a few pictograms of what it holds, the
layer names on the right and a bracket on the left. Every shape is computed here; the
pictograms are schematic.

From the bottom: the generated plans (data), the admissible polytope with its rooms
(geometry), the Frank-Wolfe steps (optimization), the surrogate as a small network
(surrogate), the conformal quantile and the certificate (calibration), and the designers
who receive the plan. The two brackets recall which layers give an exact guarantee and
which a probabilistic one.

The drawing is made in the pixel frame of the reference (1000 x 887).
"""

from __future__ import annotations

import math

import figstyle as fs
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.patches import Ellipse, Polygon, Rectangle

WIDTH, HEIGHT = 1000.0, 887.0
CX, HALF_W, HALF_H = 420.0, 296.0, 106.0
THICK = 8.0
EDGE = "#949ca7"
EDGE_DARK = "#7d8590"
INK = "#2b2b2b"
LABEL = "#3a3a3a"

LAYERS = [
    # name, height of the side corners, face colour, pattern colour
    ("Données", 742.0, "#d0d0d0", "#a8a8a8"),
    ("Géométrie", 620.0, "#dadada", "#b0b0b0"),
    ("Optimisation", 498.0, "#e4e4e4", "#bcbcbc"),
    ("Substitut", 375.0, "#cfcfcf", "#7a7a7a"),
    ("Calibration", 254.0, "#bfbfbf", "#8c8c8c"),
]


def iso(u: float, v: float, base: float, z: float = 0.0) -> tuple[float, float]:
    """Project a point of a slab, given by ``(u, v)`` in [0, 1]^2, to the page.

    ``u`` runs from the back corner to the right one, ``v`` from the back corner to the
    left one; ``base`` is the height of the side corners and ``z`` lifts the point.
    """
    x = CX + (u - v) * HALF_W
    y = base - HALF_H + (u + v) * HALF_H - z
    return x, y


def _slab(ax: Axes, base: float, face: str, *, alpha: float = 1.0, zorder: float = 1) -> None:
    """Draw one slab: its top face and its two front sides."""
    left, front, right, back = iso(0, 1, base), iso(1, 1, base), iso(1, 0, base), iso(0, 0, base)
    down = np.array([0.0, THICK])
    sides = [
        ([left, front, tuple(front + down), tuple(left + down)], EDGE),
        ([front, right, tuple(right + down), tuple(front + down)], EDGE_DARK),
    ]
    for corners, colour in sides:
        ax.add_patch(
            Polygon(corners, closed=True, fc=colour, ec="none", alpha=alpha, zorder=zorder)
        )
    ax.add_patch(
        Polygon(
            [left, front, right, back], closed=True, fc=face, ec="none", alpha=alpha, zorder=zorder
        )
    )


def _path(ax: Axes, base: float, points: list[tuple[float, float]], colour: str, z: float) -> None:
    """Draw a polyline lying on a slab, from ``(u, v)`` points."""
    xy = np.array([iso(u, v, base) for u, v in points])
    ax.plot(xy[:, 0], xy[:, 1], color=colour, lw=0.55, zorder=z, solid_capstyle="round")


def _cube(ax: Axes, base: float, u: float, v: float, size: float, z: float) -> None:
    """A white cube standing on a slab (a room, or a box of data)."""
    s, h = size, size * 380
    top = [iso(u, v, base, h), iso(u + s, v, base, h)]
    top += [iso(u + s, v + s, base, h), iso(u, v + s, base, h)]
    left = [iso(u, v + s, base), iso(u + s, v + s, base)]
    left += [iso(u + s, v + s, base, h), iso(u, v + s, base, h)]
    right = [iso(u + s, v, base), iso(u + s, v + s, base)]
    right += [iso(u + s, v + s, base, h), iso(u + s, v, base, h)]
    for face, shade in ((left, "#f2f2f2"), (right, "#e3e3e3"), (top, "#ffffff")):
        ax.add_patch(Polygon(face, closed=True, fc=shade, ec=INK, lw=0.5, zorder=z))


def _cylinder(ax: Axes, x: float, y: float, z: float) -> None:
    """A white database cylinder centred at ``(x, y)`` on the page."""
    w, h, e = 40.0, 34.0, 12.0
    ax.add_patch(Rectangle((x - w / 2, y - h), w, h, fc="white", ec="none", zorder=z))
    ax.plot([x - w / 2, x - w / 2], [y - h, y], color=INK, lw=0.5, zorder=z)
    ax.plot([x + w / 2, x + w / 2], [y - h, y], color=INK, lw=0.5, zorder=z)
    ax.add_patch(Ellipse((x, y), w, e, fc="white", ec=INK, lw=0.5, zorder=z - 0.1))
    ax.add_patch(Rectangle((x - w / 2 + 0.6, y - h), w - 1.2, h, fc="white", ec="none", zorder=z))
    ax.add_patch(Ellipse((x, y - h), w, e, fc="white", ec=INK, lw=0.5, zorder=z + 0.1))


def _card(ax: Axes, base: float, u: float, v: float, text: str, z: float) -> None:
    """A white card standing on a slab, facing the reader, with a short text."""
    x, y = iso(u, v, base)
    w, h = 74.0, 46.0
    corners = [(x - w / 2, y), (x + w / 2, y - 10), (x + w / 2, y - 10 - h), (x - w / 2, y - h)]
    ax.add_patch(Polygon(corners, closed=True, fc="white", ec=INK, lw=0.5, zorder=z))
    ax.text(x, y - 5 - h / 2, text, ha="center", va="center", fontsize=5.6, color=INK, zorder=z)


def _tag(ax: Axes, base: float, u: float, v: float, z: float) -> None:
    """A white step tag lying on a slab, pointing to the right (one Frank-Wolfe step)."""
    shape = [(0.0, 0.0), (0.15, 0.0), (0.21, 0.055), (0.15, 0.11), (0.0, 0.11)]
    pts = [iso(u + a, v + b, base, 10) for a, b in shape]
    ax.add_patch(Polygon(pts, closed=True, fc="white", ec=INK, lw=0.5, zorder=z))


def _person(ax: Axes, x: float, y: float, z: float, scale: float = 1.0) -> None:
    """A standing person pictogram whose feet are at ``(x, y)``."""
    s = scale
    ax.plot([x - 4 * s, x - 3 * s], [y, y - 22 * s], color=INK, lw=0.6, zorder=z)
    ax.plot([x + 4 * s, x + 3 * s], [y, y - 22 * s], color=INK, lw=0.6, zorder=z)
    body = [(x - 8 * s, y - 20 * s), (x + 8 * s, y - 20 * s), (x + 7 * s, y - 46 * s)]
    body += [(x - 7 * s, y - 46 * s)]
    ax.add_patch(Polygon(body, closed=True, fc="white", ec=INK, lw=0.6, zorder=z))
    ax.add_patch(Ellipse((x, y - 53 * s), 11 * s, 13 * s, fc="white", ec=INK, lw=0.6, zorder=z))


def _data(ax: Axes, base: float, ink: str, z: float) -> None:
    """Generated plans: room outlines traced on the slab, and a database."""
    rooms = [
        [(0.55, 0.20), (0.80, 0.20), (0.80, 0.42), (0.55, 0.42), (0.55, 0.20)],
        [(0.80, 0.30), (0.95, 0.30), (0.95, 0.55), (0.80, 0.55)],
        [(0.45, 0.55), (0.70, 0.55), (0.70, 0.78), (0.45, 0.78), (0.45, 0.55)],
        [(0.70, 0.62), (0.88, 0.62), (0.88, 0.85), (0.70, 0.85), (0.70, 0.62)],
        [(0.30, 0.70), (0.30, 0.92), (0.55, 0.92)],
    ]
    for room in rooms:
        _path(ax, base, room, ink, z)
    x, y = iso(0.62, 0.62, base)
    _cylinder(ax, x - 40, y + 10, z + 1)


def _geometry(ax: Axes, base: float, ink: str, z: float) -> None:
    """The admissible polytope: a plan outline and rooms standing as cubes."""
    outline = [(0.45, 0.30), (0.95, 0.30), (0.95, 0.90), (0.45, 0.90), (0.45, 0.30)]
    _path(ax, base, outline, ink, z)
    _path(ax, base, [(0.45, 0.60), (0.95, 0.60)], ink, z)
    _path(ax, base, [(0.70, 0.30), (0.70, 0.90)], ink, z)
    _path(ax, base, [(0.20, 0.55), (0.45, 0.55)], ink, z)
    _cube(ax, base, 0.48, 0.70, 0.12, z + 1)
    _cube(ax, base, 0.78, 0.38, 0.12, z + 2)


def _optimisation(ax: Axes, base: float, ink: str, z: float) -> None:
    """Frank-Wolfe: steps towards vertices, drawn as tags along a path."""
    _path(ax, base, [(0.35, 0.45), (0.95, 0.45)], ink, z)
    _path(ax, base, [(0.45, 0.75), (0.95, 0.75)], ink, z)
    _path(ax, base, [(0.65, 0.45), (0.65, 0.75)], ink, z)
    _tag(ax, base, 0.40, 0.55, z + 1)
    _tag(ax, base, 0.80, 0.82, z + 1)
    _tag(ax, base, 0.72, 0.35, z + 1)


def _surrogate(ax: Axes, base: float, ink: str, z: float) -> None:
    """The surrogate as a small network of nodes and edges."""
    nodes = [(0.45, 0.45), (0.50, 0.80), (0.70, 0.55), (0.85, 0.85), (0.92, 0.45), (0.30, 0.65)]
    edges = [(0, 2), (1, 2), (2, 3), (2, 4), (5, 0), (5, 1), (3, 4), (1, 3)]
    for a, b in edges:
        _path(ax, base, [nodes[a], nodes[b]], ink, z)
    for u, v in nodes:
        x, y = iso(u, v, base)
        ax.add_patch(Ellipse((x, y), 15, 7.5, fc=ink, ec="none", zorder=z + 0.5))


def _calibration(ax: Axes, base: float, ink: str, z: float) -> None:
    """Calibration: the quantile, the risk level and the certificate, on standing cards."""
    t = np.linspace(0, 1, 40)
    for offset in (0.35, 0.55):
        pts = [(0.30 + 0.65 * s, offset + 0.12 * math.sin(6 * s)) for s in t]
        _path(ax, base, pts, ink, z)
    _card(ax, base, 0.48, 0.62, r"$\hat{q}$", z + 1)
    _card(ax, base, 0.86, 0.74, r"$1-\alpha$", z + 2)
    _card(ax, base, 0.80, 0.30, "✓", z + 1)


def _designers(ax: Axes, z: float) -> None:
    """The designers, standing on glass tiles above the stack."""
    tiles = [
        (0.10, 0.45, 0.45, 0.30, 150.0),
        (0.50, 0.05, 0.40, 0.35, 168.0),
        (0.45, 0.55, 0.45, 0.35, 120.0),
    ]
    for u, v, du, dv, base in tiles:
        corners = [iso(u, v, base), iso(u + du, v, base), iso(u + du, v + dv, base)]
        corners += [iso(u, v + dv, base)]
        ax.add_patch(
            Polygon(corners, closed=True, fc="#f2f2f2", ec="#bdbdbd", lw=0.5, alpha=0.9, zorder=z)
        )
    for u, v, base in ((0.28, 0.62, 150), (0.70, 0.20, 168), (0.62, 0.70, 120), (0.82, 0.68, 120)):
        x, y = iso(u, v, base)
        _person(ax, x, y, z + 1, 0.95)


def _guides(ax: Axes) -> None:
    """Dashed verticals through the corners of the slabs."""
    top, bottom = LAYERS[-1][1], LAYERS[0][1]
    for u, v in ((0, 1), (1, 1), (1, 0)):
        x0, y0 = iso(u, v, top)
        _x1, y1 = iso(u, v, bottom)
        ax.plot([x0, x0], [y0 + THICK, y1], color="#8a8a8a", lw=0.45, ls=(0, (2.5, 2.5)), zorder=55)


def _labels(ax: Axes) -> None:
    """Layer names on the right and the two brackets on the left."""
    names = [(name, base) for name, base, _f, _p in LAYERS] + [("Concepteur", 137.0)]
    for name, base in names:
        ax.text(765, base + 4, name, ha="left", va="center", fontsize=7.4, color=LABEL)
    for label, top, bottom in (
        ("Exacte", LAYERS[2][1] - 8, LAYERS[1][1] + 12),
        ("Probabiliste", LAYERS[4][1] - 8, LAYERS[3][1] + 12),
    ):
        ax.plot([62, 54, 54, 62], [top, top, bottom, bottom], color="#8a8a8a", lw=0.6)
        ax.text(
            36,
            (top + bottom) / 2,
            label,
            rotation=90,
            ha="center",
            va="center",
            fontsize=6.4,
            color="#7a7a7a",
        )


def main() -> None:
    """Draw and save Figure 2."""
    fs.apply()
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Roboto", "Inter", "Liberation Sans", "DejaVu Sans"],
            "mathtext.fontset": "dejavusans",
        }
    )
    fig = plt.figure(figsize=(fs.COLUMN, fs.COLUMN * HEIGHT / WIDTH))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, WIDTH)
    ax.set_ylim(HEIGHT, 0)
    ax.set_axis_off()
    _guides(ax)
    drawers = [_data, _geometry, _optimisation, _surrogate, _calibration]
    for k, ((_name, base, face, ink), draw) in enumerate(zip(LAYERS, drawers, strict=True)):
        z = 2 + 10 * k
        _slab(ax, base, face, zorder=z)
        draw(ax, base, ink, z + 1)
    _designers(ax, 60)
    _labels(ax)
    fs.save(fig, "fig02_layers")


if __name__ == "__main__":
    main()
