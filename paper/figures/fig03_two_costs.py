"""Figure 3: one feasible domain, two linear costs, two different solutions.

Both points are computed, not placed by hand: ``scipy.optimize.linprog`` solves the
minimal-displacement program (legalization) and the linear minimization oracle of
Frank-Wolfe over the same polytope, intersected with the budget box. The polytope is a
two-dimensional stand-in for the real one (one coordinate per wall in archlux).
"""

from __future__ import annotations

import figstyle as fs
import numpy as np
from matplotlib.axes import Axes
from matplotlib.patches import Polygon as PolygonPatch, Rectangle
from scipy.optimize import linprog

VERTICES = np.array([[0.6, 0.4], [3.0, 0.15], [4.2, 1.6], [3.2, 3.0], [1.0, 2.6]])
"""Polytope P, counterclockwise."""

PROPOSED = np.array([4.35, 2.75])
"""Proposed plan, outside P."""

BUDGET = 1.25
"""Half side of the budget box (Chebyshev ball)."""

GRADIENT = np.array([0.35, -0.95])
"""Gradient of the objective J to maximize (cost of the oracle: minus this)."""


def halfspaces(vertices: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Inequalities ``A x <= b`` of a convex polygon given counterclockwise.

    Parameters
    ----------
    vertices : ndarray of shape (k, 2)
        Vertices in counterclockwise order.

    Returns
    -------
    tuple of ndarray
        ``A`` of shape (k, 2) and ``b`` of shape (k,).
    """
    edges = np.roll(vertices, -1, axis=0) - vertices
    normals = np.column_stack([edges[:, 1], -edges[:, 0]])
    return normals, np.einsum("ij,ij->i", normals, vertices)


def legalize(a: np.ndarray, b: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Point of ``A x <= b`` nearest to ``target`` in the l1 norm (a linear program).

    Parameters
    ----------
    a, b : ndarray
        The polytope.
    target : ndarray of shape (2,)
        The proposed point.

    Returns
    -------
    ndarray of shape (2,)
        The legalized point.
    """
    # Variables (x1, x2, t1, t2): minimize t1 + t2 with |x - target| <= t.
    eye = np.eye(2)
    a_ub = np.block([[a, np.zeros((len(b), 2))], [eye, -eye], [-eye, -eye]])
    b_ub = np.concatenate([b, target, -target])
    res = linprog(np.array([0, 0, 1, 1]), A_ub=a_ub, b_ub=b_ub, bounds=[(None, None)] * 4)
    return np.asarray(res.x[:2])


def oracle(a: np.ndarray, b: np.ndarray, gradient: np.ndarray) -> np.ndarray:
    """Vertex of ``P`` within the budget box minimizing ``-gradient . x``.

    Parameters
    ----------
    a, b : ndarray
        The polytope.
    gradient : ndarray of shape (2,)
        Gradient of the objective to maximize.

    Returns
    -------
    ndarray of shape (2,)
        The vertex returned by the linear program.
    """
    bounds = [(c - BUDGET, c + BUDGET) for c in PROPOSED]
    return np.asarray(linprog(-gradient, A_ub=a, b_ub=b, bounds=bounds).x)


def _annotate(ax: Axes, text: str, xy: np.ndarray, xytext: tuple[float, float]) -> None:
    """Label a point with a thin leader line."""
    ax.annotate(
        text,
        xy=xy,
        xytext=xytext,
        fontsize=6.6,
        ha="left",
        va="center",
        arrowprops={"arrowstyle": "-", "lw": 0.5, "color": fs.BLACK, "shrinkB": 2},
    )


def main() -> None:
    """Solve both programs, draw them and write ``out/fig03_two_costs.png``.

    Returns
    -------
    None
    """
    fs.apply()
    a, b = halfspaces(VERTICES)
    legal, vertex = legalize(a, b, PROPOSED), oracle(a, b, GRADIENT)

    fig, ax = fs.plt.subplots(figsize=(fs.COLUMN, 1.85))
    ax.set_aspect("equal")
    ax.axis("off")
    polytope = PolygonPatch(VERTICES, closed=True, fc=fs.FAINT, ec=fs.BLACK, lw=0.9)
    ax.add_patch(polytope)
    corner = PROPOSED - BUDGET
    ax.add_patch(
        Rectangle(corner, 2 * BUDGET, 2 * BUDGET, fill=False, ec=fs.BLACK, lw=0.6, ls="--")
    )
    # Level lines of the linear cost inside P, perpendicular to the gradient.
    unit = GRADIENT / np.linalg.norm(GRADIENT)
    across = np.array([unit[1], -unit[0]])
    for level in np.arange(-3.0, 0.6, 0.45):
        centre = vertex + level * unit
        ends = np.array([centre - 5 * across, centre + 5 * across])
        (line,) = ax.plot(ends[:, 0], ends[:, 1], color=fs.LIGHT, lw=0.5, ls=":", zorder=1)
        line.set_clip_path(polytope)
    best = VERTICES[np.argmax(VERTICES @ GRADIENT)]
    ax.plot(*best, "x", ms=4.0, mew=0.8, color=fs.MID, zorder=4)
    ax.text(
        best[0] + 0.15,
        best[1] - 0.05,
        "optimum sur $P$ seul,\nhors budget",
        fontsize=6.0,
        color=fs.DARK,
        va="center",
    )
    tail = np.array([1.05, 2.05])
    ax.annotate(
        "",
        xy=tail + 0.9 * unit,
        xytext=tail,
        arrowprops={"arrowstyle": "-|>", "lw": 0.8, "color": fs.DARK},
    )
    ax.text(tail[0] + 0.45, tail[1] - 0.25, "$\\nabla \\hat{f}$", fontsize=7.0)

    ax.annotate(
        "",
        xy=legal,
        xytext=PROPOSED,
        arrowprops={
            "arrowstyle": "-|>",
            "lw": 0.7,
            "ls": "--",
            "color": fs.BLACK,
            "shrinkA": 3,
            "shrinkB": 3,
        },
    )
    ax.plot(*PROPOSED, "o", ms=4.2, mfc=fs.WHITE, mec=fs.BLACK, mew=0.8, zorder=4)
    ax.plot(*legal, "s", ms=4.0, mfc=fs.BLACK, mec=fs.BLACK, zorder=4)
    ax.plot(*vertex, "D", ms=4.0, mfc=fs.WHITE, mec=fs.BLACK, mew=0.9, zorder=4)

    _annotate(ax, "$x_0$ : plan généré\n(géométrie invalide)", PROPOSED, (5.8, 3.3))
    _annotate(ax, "(1) légalisation :\ndéplacement $\\ell_1$ minimal", legal, (0.05, 3.75))
    _annotate(
        ax,
        "(2) solution du PL\nde coût $-\\nabla \\hat{f}$\nsur $P \\cap B_\\infty$",
        vertex,
        (5.8, 1.05),
    )
    ax.text(2.25, 1.15, "$P(\\sigma, E)$", fontsize=7.5, ha="center")
    ax.text(
        PROPOSED[0] - BUDGET + 0.08,
        PROPOSED[1] + BUDGET - 0.08,
        "$B_\\infty(x_0, r)$",
        fontsize=6.6,
        ha="left",
        va="top",
    )
    ax.set_xlim(0.0, 7.45)
    ax.set_ylim(-0.05, 4.05)
    fs.save(fig, "fig03_two_costs")


if __name__ == "__main__":
    main()
