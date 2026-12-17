"""Figure: realistic house plans with regulatory defects, before and after archlux.

Two houses of the lab's defect benchmark (``lab/archlux_by_models``): a French
single-storey house drawn like a builder's plan, with rooms under their legal minimum
(``defects.py``: bedroom 9 m2, bathroom 3 m2). The pipeline is the benchmark's own,
run here end to end: the plan is drawn (``builder_style``), rasterized by Chromium,
read back from the pixels (``archlux.data.raster_plans.read_raster``), corrected by
``archlux.legalize`` (tiling), certified, and rebuilt with its doors and windows
(``reconstruct.house_of``). Both states are drawn from archlux's reading, in the same
style and at the same scale.

Areas are measured to the wall axes, as in the benchmark (archlux models walls as
lines); net floor areas, inside the walls, are smaller. Rendering needs Node.js and
Playwright's Chromium, as ``lab/archlux_by_models/realistic_bench.py`` does.
"""

from __future__ import annotations

import sys
import warnings
from dataclasses import dataclass

import figstyle as fs
import numpy as np
from matplotlib.axes import Axes
from matplotlib.font_manager import FontProperties
from matplotlib.patches import PathPatch
from matplotlib.path import Path
from matplotlib.textpath import TextPath
from shapely.geometry import Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient
from shapely.ops import polylabel, unary_union
from shapely.prepared import prep

import archlux as ax
from archlux.data.plan_labels import french_house_regulation
from archlux.data.raster_plans import read_raster

LAB = fs.ROOT / "lab" / "archlux_by_models"
sys.path.insert(0, str(LAB))

import defect_bench  # noqa: E402
import defects  # noqa: E402
import realistic_bench  # noqa: E402
import reconstruct  # noqa: E402
from housegen import House, Opening, Room, swing  # noqa: E402

CASES = (
    ("user", 1, ("small_bedroom",)),
    ("suite", 2, ("small_bedroom", "small_bathroom")),
)
"""(template, seed, defects) of each row: the benchmark's ``user_01`` and ``suite_02``."""

CHANGED_M2 = 0.05
"""A room whose area moved by more than this is drawn as modified."""

WALL = 0.24
"""Depth of the cut drawn for an opening, in metres (exterior wall)."""

SIZES = (5.3, 4.6, 3.9)
"""Font sizes tried for a room label with its area, largest first (points)."""

SMALLEST = 3.4
"""Smallest font size, tried for a name alone."""


@dataclass(frozen=True)
class Case:
    """One corrected house: both states, as rebuilt houses, and the defect description."""

    name: str
    before: House
    after: House
    certified: bool


def correct(template: str, seed: int, names: tuple[str, ...]) -> Case:
    """Run the benchmark's pipeline on one house.

    Parameters
    ----------
    template : str
        Template of ``housegen``.
    seed : int
        Seed of the house.
    names : tuple of str
        Defects injected.

    Returns
    -------
    Case
        The house as read and as corrected by archlux.
    """
    house = defect_bench.build(template, seed, names)
    realistic_bench.render([house], defect_bench.PX)
    rgb = realistic_bench.load(house, defect_bench.PX)
    labels = realistic_bench.oracle_labels(house, defect_bench.PX)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        reading = read_raster(
            rgb, labels=labels, px_per_m=None, regulation=french_house_regulation()
        )
        drawn = reading.drawn
        plan = ax.legalize(drawn.plan, drawn.ctx, tiling=True, merges=drawn.merges)
    certified = bool(plan.certificate and plan.certificate.geometry.valid)
    return Case(
        house.name,
        reconstruct.house_of(reading, drawn.plan),
        reconstruct.house_of(reading, plan),
        certified,
    )


def _patch(geom: BaseGeometry, **style: object) -> PathPatch:
    """A matplotlib patch of a shapely polygon or multipolygon, holes included."""
    vertices, codes = [], []
    for polygon in getattr(geom, "geoms", [geom]):
        polygon = orient(polygon, 1.0)
        for ring in (polygon.exterior, *polygon.interiors):
            xy = np.asarray(ring.coords)
            vertices.append(xy)
            codes.append([Path.MOVETO] + [Path.LINETO] * (len(xy) - 2) + [Path.CLOSEPOLY])
    return PathPatch(Path(np.concatenate(vertices), np.concatenate(codes)), **style)  # type: ignore[arg-type]


def _sector(op: Opening, rooms: dict[str, Room]) -> tuple[np.ndarray, Polygon]:
    """Hinge of a door and the quarter disc its leaf sweeps."""
    hinge, leaf, far = (np.asarray(point, dtype=float) for point in swing(op, rooms))
    start = np.arctan2(*(leaf - hinge)[::-1])
    sweep = (np.arctan2(*(far - hinge)[::-1]) - start + np.pi) % (2 * np.pi) - np.pi
    angles = start + np.linspace(0.0, sweep, 17)
    arc = hinge + op.edge.length * np.column_stack([np.cos(angles), np.sin(angles)])
    return hinge, Polygon([tuple(hinge), *map(tuple, arc)])


def _opening(ax_: Axes, op: Opening, rooms: dict[str, Room], walls: BaseGeometry) -> None:
    """Draw a window (two glass lines) or a door (leaf and swing) cut in its wall."""
    cut = op.edge.buffer(WALL / 2 + 0.01, cap_style=2).intersection(walls.buffer(0.01))
    if not cut.is_empty:
        ax_.add_patch(_patch(cut, fc=fs.WHITE, ec="none", zorder=3))
    (x0, y0), (x1, y1) = op.edge.coords[0], op.edge.coords[-1]
    if op.kind == "window":
        for offset in (-0.04, 0.04):
            xs, ys = np.asarray(op.edge.offset_curve(offset).coords).T
            ax_.plot(xs, ys, color=fs.BLACK, lw=0.35, zorder=4)
        return
    if op.kind == "garage_door":
        ax_.plot([x0, x1], [y0, y1], color=fs.BLACK, lw=0.5, ls=(0, (3, 2)), zorder=4)
        return
    hinge, sector = _sector(op, rooms)
    arc = np.asarray(sector.exterior.coords)[1:-1]
    ax_.plot([hinge[0], arc[0, 0]], [hinge[1], arc[0, 1]], color=fs.BLACK, lw=0.5, zorder=4)
    ax_.plot(arc[:, 0], arc[:, 1], color=fs.BLACK, lw=0.35, zorder=4)


def draw(ax_: Axes, house: House, highlight: set[str], hatch: set[str]) -> None:
    """Draw a rebuilt house without its labels: walls, openings, covered spaces.

    Parameters
    ----------
    ax_ : Axes
        Target axes.
    house : housegen.House
        House rebuilt by ``reconstruct.house_of`` (paper metres, y pointing down).
    highlight : set of str
        Rooms filled in light grey (modified by the correction).
    hatch : set of str
        Rooms hatched (under their legal minimum).

    Returns
    -------
    None
    """
    ax_.set_aspect("equal")
    ax_.axis("off")
    rooms = {room.id: room for room in house.rooms}
    for room in house.rooms:
        if room.exterior:
            ax_.add_patch(_patch(room.poly, fill=False, ec=fs.MID, lw=0.5, ls=(0, (3, 2))))
            continue
        face = fs.PALE if room.id in highlight else fs.WHITE
        ax_.add_patch(_patch(room.poly, fc=face, ec="none", zorder=1))
        if room.id in hatch:
            ax_.add_patch(_patch(room.poly, fill=False, ec=fs.MID, lw=0, hatch="/////", zorder=2))
    ax_.add_patch(_patch(house.walls, fc=fs.DARK, ec=fs.BLACK, lw=0.3, zorder=2.5))
    for op in house.openings:
        _opening(ax_, op, rooms, house.walls)
    xmin, ymin, xmax, ymax = extent(house)
    ax_.set_xlim(xmin - 0.3, xmax + 0.3)
    ax_.set_ylim(ymax + 0.3, ymin - 0.3)


def _wrapped(label: str) -> str | None:
    """The label on two lines, or None when it has no natural break."""
    if " / " in label:
        return label.replace(" / ", " /\n")
    head, _, tail = label.rpartition(" ")
    return f"{head}\n{tail}" if min(len(head), len(tail)) >= 4 else None


def _candidates(room: Room, bold: bool) -> list[tuple[str, float]]:
    """Label texts and font sizes to try, most informative and largest first."""
    names = [name for name in (room.label, _wrapped(room.label)) if name]
    if room.exterior:
        return [(name, size) for size in (4.8, 4.2, SMALLEST) for name in names]
    area = f"{fs.fr(room.poly.area, 2)} m$^{{2}}$"
    full = [(f"{name}\n{area}", size) for size in SIZES for name in names]
    return full + [(name, size) for size in (SIZES[-1], SMALLEST) for name in names]


def _box_m(text: str, size: float, bold: bool, scale: float) -> tuple[float, float]:
    """Width and height of a label in metres, white box included."""
    prop = FontProperties(
        family=fs.plt.rcParams["font.family"], size=size, weight="bold" if bold else "normal"
    )
    lines = text.split("\n")
    width = max(TextPath((0, 0), line, prop=prop).get_extents().width for line in lines)
    pad = 2 * 0.1 * size
    return (width + pad) / 72 / scale, (1.25 * size * len(lines) + pad) / 72 / scale


def _anchors(free: BaseGeometry) -> list[Point]:
    """Points where a label may be centred: the pole first, then nearby free points."""
    piece = max(getattr(free, "geoms", [free]), key=lambda part: part.area)
    pole = polylabel(piece, tolerance=0.02)
    xmin, ymin, xmax, ymax = piece.bounds
    xs, ys = np.meshgrid(np.arange(xmin, xmax, 0.08), np.arange(ymin, ymax, 0.08))
    grid = sorted(
        (Point(x, y) for x, y in zip(xs.ravel(), ys.ravel(), strict=True)), key=pole.distance
    )
    return [pole, piece.centroid, *grid[:800]]


def _place(
    room: Room, free: BaseGeometry, bold: bool, scale: float
) -> tuple[str, float, Point] | None:
    """The first label (text, size, centre) that fits in the free part of a room."""
    if free.is_empty:
        return None
    fits = prep(free)
    anchors = _anchors(free)
    for text, size in _candidates(room, bold):
        width, height = _box_m(text, size, bold, scale)
        for point in anchors:
            x, y = point.x, point.y
            if fits.contains(box(x - width / 2, y - height / 2, x + width / 2, y + height / 2)):
                return text, size, point
    return None


def label(ax_: Axes, house: House, bold: set[str]) -> None:
    """Label every room where its name fits, away from walls and door swings.

    Call it once the figure is laid out: the label sizes depend on the drawing scale.

    Parameters
    ----------
    ax_ : Axes
        Axes drawn by `draw`.
    house : housegen.House
        The same house.
    bold : set of str
        Rooms labelled in bold (defective or modified).

    Returns
    -------
    None
    """
    (x0, _), (x1, _) = ax_.transData.transform([(0.0, 0.0), (1.0, 0.0)])
    scale = abs(x1 - x0) / ax_.figure.dpi
    rooms = {room.id: room for room in house.rooms}
    doors = [op for op in house.openings if op.kind not in ("window", "garage_door")]
    blocked = unary_union([house.walls.buffer(0.04), *(_sector(op, rooms)[1] for op in doors)])
    for room in house.rooms:
        strong = room.id in bold
        placed = _place(room, room.poly.difference(blocked), strong, scale)
        if placed is None:
            continue
        text, size, point = placed
        style: dict[str, object] = {"style": "italic", "color": fs.DARK}
        if not room.exterior:
            style = {
                "fontweight": "bold" if strong else "normal",
                "bbox": {"boxstyle": "square,pad=0.08", "fc": fs.WHITE, "ec": "none"},
            }
        ax_.text(
            point.x,
            point.y,
            text,
            ha="center",
            va="center",
            fontsize=size,
            linespacing=1.1,
            zorder=2.2,
            **style,
        )  # type: ignore[arg-type]


def extent(house: House) -> tuple[float, float, float, float]:
    """Bounds of a house, walls and covered spaces included.

    Parameters
    ----------
    house : housegen.House
        A rebuilt house.

    Returns
    -------
    tuple of float
        ``(xmin, ymin, xmax, ymax)`` in metres.
    """
    return unary_union([house.walls, *(room.poly for room in house.rooms)]).bounds


def main() -> None:
    """Correct both houses, draw them and write ``out/fig13_realistic_plans.png``.

    Returns
    -------
    None
    """
    fs.apply()
    cases = [correct(*case) for case in CASES]
    ratios = []
    for case in cases:
        xmin, ymin, xmax, ymax = extent(case.before)
        ratios.append((ymax - ymin + 0.6) / (xmax - xmin + 0.6))
    height = (fs.PAGE / 2) * sum(ratios) + 0.35
    fig, axes = fs.plt.subplots(
        len(cases), 2, figsize=(fs.PAGE, height), gridspec_kw={"height_ratios": ratios}
    )
    fig.subplots_adjust(
        left=0.0, right=1.0, bottom=0.0, top=1 - 0.2 / height, wspace=0.04, hspace=0.06
    )
    drawn = []
    for row, case in zip(axes, cases, strict=True):
        area = {room.id: room.poly.area for room in case.before.rooms}
        after = {room.id: room.poly.area for room in case.after.rooms}
        minimum = {room.id: defects.MIN_AREA.get(room.type) for room in case.before.rooms}
        under = {rid for rid, a in area.items() if minimum[rid] and a < minimum[rid] - 0.005}
        moved = {rid for rid in area if abs(after.get(rid, 0.0) - area[rid]) > CHANGED_M2}
        draw(row[0], case.before, set(), under)
        draw(row[1], case.after, moved, set())
        drawn += [(row[0], case.before, under), (row[1], case.after, moved)]
        print(
            case.name, "certified", case.certified, "under", sorted(under), "moved", sorted(moved)
        )
    fig.canvas.draw()
    for ax_, house, bold in drawn:
        label(ax_, house, bold)
    axes[0][0].set_title("plan reçu, lu sur l'image", fontsize=7)
    axes[0][1].set_title("plan corrigé par archlux, certifié", fontsize=7)
    for letter, row in zip("ab", axes, strict=True):
        fs.panel_label(row[0], f"({letter})", x=-0.03, y=0.98)
    fs.save(fig, "fig13_realistic_plans")


if __name__ == "__main__":
    main()
