"""Edge cases of the rectilinear decomposition and of the fusion rows.

The happy paths are in ``test_rectilinear.py`` and ``test_l_rooms.py``; this file pins
the refusals, the horizontal-cut fallback and the degenerate inputs, which the property
tests rarely reach.
"""

from __future__ import annotations

import numpy as np
import pytest
from scipy import sparse
from shapely.geometry import LineString, MultiPolygon, Polygon, box

from archlux.errors import InvariantViolation
from archlux.geom.polytope import Polytope
from archlux.geom.rectilinear import (
    MERGE_RIGHT,
    MERGE_TOP,
    RectilinearRoom,
    _best_horizontal_cut,
    _detect_merges,
    _horizontal_cut,
    _is_rectangle,
    _line_rooms,
    _stack,
    _vertical_cut,
    decompose,
    extend_merges,
    merge_constraints,
    overlap_constraints,
    recompose,
)
from archlux.types import Room


def _C() -> Polygon:
    """A C open to the right: three rectangles, reflex vertices at x = 1."""
    return Polygon([(0, 0), (4, 0), (4, 1), (1, 1), (1, 2), (4, 2), (4, 3), (0, 3)])


def _room(id: str, x: float, y: float, w: float, h: float) -> Room:
    return Room(id=id, type="living_room", x=x, y=y, w=w, h=h)


# --- geometry helpers ----------------------------------------------------------------


def test_a_diagonal_quadrilateral_is_not_a_rectangle() -> None:
    assert not _is_rectangle(Polygon([(0, 0), (2, 0), (3, 1), (0, 1)]))


def test_line_rooms_of_a_line_a_collection_and_a_point() -> None:
    line = LineString([(0, 0), (1, 0)])
    assert _line_rooms(line) == [line]
    collection = box(0, 0, 1, 1).boundary.intersection(LineString([(0.5, -1), (0.5, 2)]))
    assert _line_rooms(collection) == []


def test_horizontal_cut_through_a_reflex_vertex_of_the_C() -> None:
    cut = _horizontal_cut(_C(), 1.0, 1.0)
    assert cut is not None and cut.length == pytest.approx(4.0)


@pytest.mark.parametrize(
    ("y_cut", "x_vertex"),
    [(0.0, 1.0), (3.0, 1.0), (1.0, 9.0)],
)
def test_horizontal_cut_is_none_on_the_border_or_off_the_polygon(
    y_cut: float, x_vertex: float
) -> None:
    assert _horizontal_cut(_C(), y_cut, x_vertex) is None


def test_vertical_cut_is_none_on_the_border_or_off_the_polygon() -> None:
    assert _vertical_cut(_C(), 0.0, 1.0) is None
    assert _vertical_cut(_C(), 2.0, 9.0) is None


def test_horizontal_cut_on_a_polygon_the_row_misses() -> None:
    hole = Polygon([(0, 0), (4, 0), (4, 4), (0, 4)], [[(1, 1), (3, 1), (3, 3), (1, 3)]])
    assert _horizontal_cut(hole, 2.0, 2.0) is None


def test_best_horizontal_cut_takes_the_lowest_reflex_vertex() -> None:
    cut = _best_horizontal_cut(_C())
    assert cut is not None and cut.bounds[1] == pytest.approx(1.0)
    assert _best_horizontal_cut(box(0, 0, 2, 2)) is None


# --- decompose / recompose refusals -----------------------------------------------


@pytest.mark.parametrize(
    ("polygon", "kwargs", "message"),
    [
        (Polygon(), {}, "non-empty polygon"),
        (MultiPolygon([box(0, 0, 1, 1)]), {}, "non-empty polygon"),
        (Polygon([(0, 0), (2, 2), (2, 0), (0, 2)]), {}, "invalid polygon"),
        (box(0, 0, 1, 1), {"max_rectangles": 0}, "max_rectangles"),
        (Polygon([(0, 0), (2, 0), (3, 1), (0, 1)]), {}, "non-rectilinear"),
        (_C(), {"max_rectangles": 2}, "too many rectangles"),
    ],
)
def test_decompose_refuses(polygon: Polygon, kwargs: dict[str, int], message: str) -> None:
    with pytest.raises(InvariantViolation, match=message):
        decompose(polygon, **kwargs)  # type: ignore[arg-type]


def test_recompose_refuses_an_empty_or_disconnected_room() -> None:
    with pytest.raises(InvariantViolation, match="without rectangle"):
        recompose(RectilinearRoom(id="p", rectangles=(), merges=()))
    apart = (_room("a", 0, 0, 1, 1), _room("b", 3, 0, 1, 1))
    with pytest.raises(InvariantViolation, match="disconnected"):
        recompose(RectilinearRoom(id="p", rectangles=apart, merges=()))


# --- fusions ------------------------------------------------------------------------


def test_detect_merges_in_every_orientation() -> None:
    right_then_left = (_room("b", 1, 0, 1, 1), _room("a", 0, 0, 1, 1))
    assert _detect_merges(right_then_left) == ((1, 0, MERGE_RIGHT),)
    below = (_room("a", 0, 0, 1, 1), _room("b", 0, 1, 1, 1))
    assert _detect_merges(below) == ((0, 1, MERGE_TOP),)
    above = (_room("b", 0, 1, 1, 1), _room("a", 0, 0, 1, 1))
    assert _detect_merges(above) == ((1, 0, MERGE_TOP),)
    corner = (_room("a", 0, 0, 1, 1), _room("b", 1, 1, 1, 1))
    assert _detect_merges(corner) == ()


def _index(*ids: str) -> dict[str, int]:
    names = [f"{i}.{v}" for i in ids for v in ("x", "y", "w", "h")]
    return {name: k for k, name in enumerate(names)}


def test_merge_constraints_refuse_a_missing_variable_or_an_unknown_kind() -> None:
    a, b = _room("a", 0, 0, 1, 1), _room("b", 1, 0, 1, 1)
    for kind in (MERGE_RIGHT, MERGE_TOP):
        room = RectilinearRoom(id="p", rectangles=(a, b), merges=((0, 1, kind),))
        with pytest.raises(InvariantViolation, match="missing from the index"):
            merge_constraints(room, _index("a"))
    odd = RectilinearRoom(id="p", rectangles=(a, b), merges=((0, 1, "diagonal"),))
    with pytest.raises(InvariantViolation, match="unknown fusion kind"):
        merge_constraints(odd, _index("a", "b"))
    with pytest.raises(InvariantViolation, match="unknown fusion kind"):
        overlap_constraints(odd, _index("a", "b"))


def test_overlap_constraints_refuse_a_missing_variable() -> None:
    a, b = _room("a", 0, 0, 1, 1), _room("b", 1, 0, 1, 1)
    room = RectilinearRoom(id="p", rectangles=(a, b), merges=((0, 1, MERGE_RIGHT),))
    with pytest.raises(InvariantViolation, match="missing from the index"):
        overlap_constraints(room, _index("a"))


def test_stack_without_rows_returns_the_system_unchanged() -> None:
    matrix = sparse.csr_matrix(np.eye(2))
    rhs = np.ones(2)
    out_matrix, out_rhs = _stack(matrix, rhs, (), {"v": 0, "w": 1})
    assert out_matrix is matrix and out_rhs is rhs


def test_extend_merges_of_a_single_rectangle_returns_the_polytope() -> None:
    poly = Polytope(
        A=sparse.csr_matrix((0, 4)),
        b=np.zeros(0),
        A_eq=sparse.csr_matrix((0, 4)),
        b_eq=np.zeros(0),
        bounds=((None, None),) * 4,  # type: ignore[arg-type]
        index=_index("a"),
        origins=(),
    )
    single = RectilinearRoom(id="p", rectangles=(_room("a", 0, 0, 1, 1),), merges=())
    assert extend_merges(poly, single) is poly
