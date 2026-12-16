"""Read a drawn plan from SVG: rooms as shapes, names as labels, y axis pointing up.

SVG is what a language model writes most reliably when asked for a plan, and what a
drawing tool exports. This reader turns such a file into the three inputs of
:func:`archlux.legalize`: a :class:`~archlux.types.Plan`, a
:class:`~archlux.types.Context` and the fused rooms (``merges``).

What the reader accepts
-----------------------
- Rooms as ``<rect>``, ``<polygon>``, ``<polyline>`` or ``<path>`` (commands
  ``M L H V Z``, absolute or relative). A shape is a room when it carries
  ``data-type``, ``data-label`` or a ``<title>``, has ``class="room"``, sits in a group
  whose ``id`` or ``class`` is ``rooms``, or contains a ``<text>`` label.
- Room names from ``data-type``, then ``data-label``, ``<title>`` or the ``<text>``
  elements inside the shape, in French or English (:mod:`archlux.data.plan_labels`).
- An optional outline: a shape with ``id="outline"``, ``data-role="outline"`` or
  ``class="outline"``. Without one, the outline is the union of the rooms with small
  gaps closed.
- Units from the root attribute ``data-unit`` (``m``, ``cm`` or ``mm``; default ``m``),
  north from ``data-north`` (degrees, default 0), group transforms ``translate``,
  ``scale`` and axis-aligned ``matrix``.

What it does with them
----------------------
1. Flip the y axis (SVG points down, archlux points up) and move the plan to the
   origin.
2. Straighten edges within ``snap`` of an axis; a room that stays non-rectilinear is
   replaced by its bounding box, with a note.
3. Cut every non-rectangular room into rectangles with the widest partition
   (:func:`archlux.geom.rectilinear.decompose`, ``strategy="widest"``).
4. Set exterior spaces (terrace, porch) aside: they are reported, not tiled.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from shapely.geometry import Polygon

from archlux.data.plan_labels import declared_area, room_type_of
from archlux.data.plan_polygons import DrawnPlan, RawRoom, assemble_drawn_plan
from archlux.errors import InvalidInput, UnsupportedInput
from archlux.types import Point, Regulation

__all__ = ["DrawnPlan", "RawRoom", "read_svg", "read_svg_text"]

_UNITS = {"m": 1.0, "cm": 0.01, "mm": 0.001}
_SHAPES = ("rect", "polygon", "polyline", "path")
_Affine = tuple[float, float, float, float]  # sx, sy, tx, ty: x' = sx x + tx


@dataclass(frozen=True, slots=True)
class _Shape:
    """One closed shape of the file, before any interpretation."""

    element_id: str
    points: tuple[tuple[float, float], ...]
    attrs: dict[str, str]
    in_rooms_group: bool


def _local(tag: str) -> str:
    """Tag name without its XML namespace.

    Parameters
    ----------
    tag : str
        Qualified tag, for example ``{http://www.w3.org/2000/svg}rect``.

    Returns
    -------
    str
        The local name, for example ``rect``.
    """
    return tag.rsplit("}", 1)[-1]


def _numbers(text: str) -> list[float]:
    """Every number of an SVG attribute, in order.

    Parameters
    ----------
    text : str
        Attribute value.

    Returns
    -------
    list of float
        The numbers it holds.
    """
    return [float(v) for v in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", text)]


def _transform(text: str, parent: _Affine) -> _Affine:
    """Compose a ``transform`` attribute with the parent transform.

    Parameters
    ----------
    text : str
        Value of the ``transform`` attribute, possibly empty.
    parent : tuple of float
        Transform of the enclosing group, ``(sx, sy, tx, ty)``.

    Returns
    -------
    tuple of float
        The composed transform.

    Raises
    ------
    UnsupportedInput
        On a rotation, a skew or a non-axis-aligned matrix.
    """
    sx, sy, tx, ty = parent
    for name, args in reversed(re.findall(r"(\w+)\s*\(([^)]*)\)", text)):
        values = _numbers(args)
        if name == "translate":
            ox, oy = values[0], values[1] if len(values) > 1 else 0.0
            tx, ty = tx + sx * ox, ty + sy * oy
        elif name == "scale":
            ax_, ay_ = values[0], values[1] if len(values) > 1 else values[0]
            sx, sy = sx * ax_, sy * ay_
        elif name == "matrix" and abs(values[1]) < 1e-12 and abs(values[2]) < 1e-12:
            tx, ty = tx + sx * values[4], ty + sy * values[5]
            sx, sy = sx * values[0], sy * values[3]
        else:
            raise UnsupportedInput(f"SVG transform: only axis-aligned transforms, got {text!r}")
    return (sx, sy, tx, ty)


def _path_step(cmd: str, values: list[float], x: float, y: float) -> list[tuple[float, float]]:
    """Vertices one ``M``, ``L``, ``H`` or ``V`` command adds, from the pen at ``(x, y)``.

    Parameters
    ----------
    cmd : str
        The command letter; lower case is relative.
    values : list of float
        Its arguments.
    x, y : float
        Current pen position.

    Returns
    -------
    list of tuple of float
        The vertices, in order.
    """
    rel = cmd.islower()
    out = []
    kind = cmd.upper()
    if kind in "ML":
        for k in range(0, len(values) - 1, 2):
            x, y = (x + values[k], y + values[k + 1]) if rel else (values[k], values[k + 1])
            out.append((x, y))
        return out
    for v in values:
        if kind == "H":
            x = x + v if rel else v
        else:
            y = y + v if rel else v
        out.append((x, y))
    return out


def _path_points(d: str) -> list[tuple[float, float]]:
    """Vertices of a path made of ``M``, ``L``, ``H``, ``V`` and ``Z`` commands.

    Parameters
    ----------
    d : str
        The ``d`` attribute.

    Returns
    -------
    list of tuple of float
        The vertices of the first sub-path.

    Raises
    ------
    UnsupportedInput
        On a curve command.
    """
    points: list[tuple[float, float]] = []
    for cmd, args in re.findall(r"([A-Za-z])([^A-Za-z]*)", d):
        if cmd.upper() not in "MLHVZ":
            raise UnsupportedInput(f"SVG path curve command {cmd!r}: rooms must be polygons")
        if cmd.upper() == "Z":
            break
        x, y = points[-1] if points else (0.0, 0.0)
        points += _path_step(cmd, _numbers(args), x, y)
    return points


def _shape_points(element: ET.Element) -> list[tuple[float, float]]:
    """Untransformed vertices of a shape element.

    Parameters
    ----------
    element : xml.etree.ElementTree.Element
        A ``rect``, ``polygon``, ``polyline`` or ``path``.

    Returns
    -------
    list of tuple of float
        The vertices, in file units.
    """
    tag = _local(element.tag)
    if tag == "rect":
        x, y = float(element.get("x", 0)), float(element.get("y", 0))
        w, h = float(element.get("width", 0)), float(element.get("height", 0))
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    if tag == "path":
        return _path_points(element.get("d", ""))
    values = _numbers(element.get("points", ""))
    return list(zip(values[0::2], values[1::2], strict=False))


def _texts(element: ET.Element, affine: _Affine) -> list[tuple[float, float, str]]:
    """Every ``<text>`` under ``element``, with its transformed anchor.

    Parameters
    ----------
    element : xml.etree.ElementTree.Element
        Root of the search.
    affine : tuple of float
        Transform of ``element``.

    Returns
    -------
    list of (float, float, str)
        Anchor and full text of each label.
    """
    found = []
    for child in element:
        own = _transform(child.get("transform", ""), affine)
        if _local(child.tag) == "text":
            text = " ".join(t.strip() for t in child.itertext() if t.strip())
            x, y = float(_numbers(child.get("x", "0"))[0]), float(_numbers(child.get("y", "0"))[0])
            found.append((own[0] * x + own[2], own[1] * y + own[3], text))
        else:
            found.extend(_texts(child, own))
    return found


def _shapes(element: ET.Element, affine: _Affine, in_rooms: bool) -> list[_Shape]:
    """Every shape under ``element``, transformed to file units.

    Parameters
    ----------
    element : xml.etree.ElementTree.Element
        Root of the search.
    affine : tuple of float
        Transform of ``element``.
    in_rooms : bool
        Whether an enclosing group is the ``rooms`` group.

    Returns
    -------
    list of _Shape
        The shapes, in document order.
    """
    out = []
    for rank, child in enumerate(element):
        own = _transform(child.get("transform", ""), affine)
        tag = _local(child.tag)
        marker = f"{child.get('id', '')} {child.get('class', '')}".lower().split()
        if tag == "g":
            out.extend(_shapes(child, own, in_rooms or "rooms" in marker))
        elif tag in _SHAPES:
            out.append(_shape(child, own, in_rooms, f"{tag}{len(out)}_{rank}"))
    return out


def _shape(element: ET.Element, affine: _Affine, in_rooms: bool, fallback_id: str) -> _Shape:
    """One shape element, transformed to file units, with its title as an attribute.

    Parameters
    ----------
    element : xml.etree.ElementTree.Element
        A ``rect``, ``polygon``, ``polyline`` or ``path``.
    affine : tuple of float
        Its transform.
    in_rooms : bool
        Whether an enclosing group is the ``rooms`` group.
    fallback_id : str
        Identifier used when the element has no ``id``.

    Returns
    -------
    _Shape
        The shape.
    """
    pts = [
        (affine[0] * x + affine[2], affine[1] * y + affine[3]) for x, y in _shape_points(element)
    ]
    attrs = dict(element.attrib)
    title = next((t for t in element if _local(t.tag) == "title"), None)
    if title is not None and title.text:
        attrs["title"] = title.text.strip()
    return _Shape(element.get("id") or fallback_id, tuple(pts), attrs, in_rooms)


def _is_outline(shape: _Shape) -> bool:
    """Whether a shape is marked as the outline of the plan.

    Parameters
    ----------
    shape : _Shape
        A shape of the file.

    Returns
    -------
    bool
        ``True`` for ``id="outline"``, ``data-role="outline"`` or ``class="outline"``.
    """
    marks = (shape.element_id, shape.attrs.get("data-role", ""), shape.attrs.get("class", ""))
    return any("outline" in m.lower().split() or m.lower() == "outline" for m in marks)


def _label(shape: _Shape, texts: list[tuple[float, float, str]]) -> str:
    """Every name given to a shape: attributes, title and the texts inside it.

    Parameters
    ----------
    shape : _Shape
        A room shape.
    texts : list of (float, float, str)
        Every label of the file, in file units.

    Returns
    -------
    str
        The names joined with ``" | "``, possibly empty.
    """
    parts = [shape.attrs.get(k, "") for k in ("data-type", "data-label", "title")]
    if len(shape.points) >= 3:
        poly = Polygon(shape.points)
        if poly.is_valid:
            parts += [t for x, y, t in texts if poly.buffer(1e-9).contains(_point(x, y))]
    return " | ".join(p for p in parts if p)


def _point(x: float, y: float) -> Polygon:
    """A tiny square around a point, so that ``contains`` accepts points on an edge.

    Parameters
    ----------
    x, y : float
        The point.

    Returns
    -------
    Polygon
        A square of side ``1e-9`` centred on the point.
    """
    e = 5e-10
    return Polygon([(x - e, y - e), (x + e, y - e), (x + e, y + e), (x - e, y + e)])


def _is_room(shape: _Shape, label: str) -> bool:
    """Whether a shape is a room rather than a decoration.

    Parameters
    ----------
    shape : _Shape
        A shape that is not the outline.
    label : str
        Its names, as given by :func:`_label`.

    Returns
    -------
    bool
        ``True`` if it is marked as a room or carries a known room name.
    """
    marked = shape.in_rooms_group or "room" in shape.attrs.get("class", "").lower().split()
    return len(shape.points) >= 3 and (marked or room_type_of(label) is not None)


def read_svg_text(
    text: str, *, regulation: Regulation | None = None, snap: float = 0.05
) -> DrawnPlan:
    """Read a plan from SVG source text.

    Parameters
    ----------
    text : str
        The SVG document.
    regulation : Regulation or None, optional
        Regulation attached to the context; ``None`` takes
        :func:`archlux.data.plan_labels.french_house_regulation`.
    snap : float, optional
        Largest deviation from an axis, in metres, still straightened.

    Returns
    -------
    DrawnPlan
        Plan, context, fused rooms, labels and notes.

    Raises
    ------
    InvalidInput
        If the text is not SVG, or holds no room.

    Examples
    --------
    >>> svg = '''<svg xmlns="http://www.w3.org/2000/svg" data-unit="cm">
    ...   <rect x="0" y="0" width="400" height="300" data-label="Chambre 1"/>
    ...   <rect x="400" y="0" width="200" height="300"><title>SdB</title></rect>
    ... </svg>'''
    >>> drawn = read_svg_text(svg)
    >>> [(r.type, r.w, r.h) for r in drawn.plan.rooms]
    [('bedroom', 4.0, 3.0), ('bathroom', 2.0, 3.0)]
    """
    root, unit = _parse_root(text)
    identity: _Affine = (1.0, 1.0, 0.0, 0.0)
    shapes = _shapes(root, identity, in_rooms=False)
    texts = _texts(root, identity)
    outline = next((s for s in shapes if _is_outline(s)), None)
    raw = [_raw_room(shape, texts, unit) for shape in shapes if shape is not outline]
    raw_rooms = [r for r in raw if r is not None]
    if not raw_rooms:
        raise InvalidInput("svg", "no room found: mark rooms with data-type, a label or a title")
    outline_pts = _metres(outline.points, unit) if outline is not None else None
    return assemble_drawn_plan(
        raw_rooms,
        outline=outline_pts,
        regulation=regulation,
        snap=snap,
        north_deg=float(root.get("data-north", "0") or 0.0),
    )


def _parse_root(text: str) -> tuple[ET.Element, float]:
    """Parse the document and read its unit.

    Parameters
    ----------
    text : str
        The SVG document.

    Returns
    -------
    tuple of (Element, float)
        The root element and the size of one file unit, in metres.

    Raises
    ------
    InvalidInput
        If the text is not well-formed SVG, or names an unknown unit.
    """
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise InvalidInput("svg", f"not a well-formed XML document: {error}") from error
    if _local(root.tag) != "svg":
        raise InvalidInput("svg", f"root element is <{_local(root.tag)}>, not <svg>")
    unit = _UNITS.get(root.get("data-unit", "m").strip().lower())
    if unit is None:
        raise InvalidInput("data-unit", f"unknown unit {root.get('data-unit')!r}")
    return root, unit


def _raw_room(shape: _Shape, texts: list[tuple[float, float, str]], unit: float) -> RawRoom | None:
    """The room a shape draws, in metres with the y axis up, or ``None`` for a decoration.

    Parameters
    ----------
    shape : _Shape
        A shape that is not the outline.
    texts : list of (float, float, str)
        Every label of the file.
    unit : float
        Size of one file unit, in metres.

    Returns
    -------
    RawRoom or None
        The room, or ``None``.
    """
    label = _label(shape, texts)
    if not _is_room(shape, label):
        return None
    return RawRoom(shape.element_id, label, _metres(shape.points, unit), declared_area(label))


def _metres(points: tuple[tuple[float, float], ...], unit: float) -> tuple[Point, ...]:
    """Points in metres with the y axis up.

    Parameters
    ----------
    points : tuple of (float, float)
        Points in file units, y axis down.
    unit : float
        Size of one file unit, in metres.

    Returns
    -------
    tuple of Point
        The points.
    """
    return tuple((x * unit, -y * unit) for x, y in points)


def read_svg(
    path: Path | str, *, regulation: Regulation | None = None, snap: float = 0.05
) -> DrawnPlan:
    """Read a plan from an SVG file. See :func:`read_svg_text`.

    Parameters
    ----------
    path : Path or str
        The file.
    regulation : Regulation or None, optional
        Regulation attached to the context.
    snap : float, optional
        Largest deviation from an axis, in metres, still straightened.

    Returns
    -------
    DrawnPlan
        Plan, context, fused rooms, labels and notes.
    """
    return read_svg_text(Path(path).read_text(encoding="utf-8"), regulation=regulation, snap=snap)
