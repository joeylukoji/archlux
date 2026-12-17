"""Figure 5: projected gradient against Frank-Wolfe on a toy concave objective.

Every point is computed: ``J(x) = -|x - c|^2`` is maximized over a polygon whose
unconstrained optimum ``c`` lies outside it. Projected gradient needs a Euclidean
projection per step (a quadratic program); Frank-Wolfe needs one linear program per
step and its iterates are convex combinations of feasible points. The step follows
``archlux.solve.frank_wolfe``: ``min(2 / (k + 2), gamma_max)``, halved while the
objective does not improve (here ``gamma_max = 1``).
"""

from __future__ import annotations

import figstyle as fs
import numpy as np
from matplotlib.axes import Axes
from matplotlib.patches import Polygon as PolygonPatch
from shapely.geometry import Point, Polygon
from shapely.ops import nearest_points

VERTICES = np.array([[0.4, 0.3], [3.4, 0.2], [4.2, 1.4], [3.6, 2.9], [0.8, 2.9]])
TARGET = np.array([2.0, 3.6])
"""Unconstrained maximizer of the toy objective, outside the polygon."""

START = np.array([1.4, 0.8])


def objective(x: np.ndarray) -> float:
    """Toy concave objective ``-|x - TARGET|^2``.

    Parameters
    ----------
    x : ndarray of shape (2,)
        A point.

    Returns
    -------
    float
        Its value.
    """
    return float(-np.sum((x - TARGET) ** 2))


def gradient(x: np.ndarray) -> np.ndarray:
    """Gradient of :func:`objective`.

    Parameters
    ----------
    x : ndarray of shape (2,)
        A point.

    Returns
    -------
    ndarray of shape (2,)
        The gradient at ``x``.
    """
    return -2.0 * (x - TARGET)


def frank_wolfe(steps: int) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """Frank-Wolfe iterates and the vertices returned by the linear oracle.

    Parameters
    ----------
    steps : int
        Number of iterations.

    Returns
    -------
    tuple of lists
        The iterates ``x_0 .. x_steps`` and the oracle vertices ``s_0 .. s_{steps-1}``.
    """
    xs, ss = [START.copy()], []
    for k in range(steps):
        x = xs[-1]
        s = VERTICES[np.argmax(VERTICES @ gradient(x))]
        step = min(2.0 / (k + 2), 1.0)
        while step > 1e-6 and objective(x + step * (s - x)) <= objective(x):
            step /= 2
        xs.append(x + step * (s - x))
        ss.append(s)
    return xs, ss


def projected_step(start: np.ndarray, rate: float) -> tuple[np.ndarray, np.ndarray]:
    """One projected-gradient step: the raw step and its Euclidean projection.

    Parameters
    ----------
    start : ndarray of shape (2,)
        Current iterate.
    rate : float
        Step size.

    Returns
    -------
    tuple of ndarray
        The point after the gradient step (outside the polygon) and its projection.
    """
    raw = start + rate * gradient(start)
    projected, _ = nearest_points(Polygon(VERTICES), Point(raw))
    return raw, np.array([projected.x, projected.y])


def _base(ax: Axes) -> None:
    """Polygon, level sets of the objective and its unconstrained maximizer."""
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(PolygonPatch(VERTICES, closed=True, fc=fs.FAINT, ec=fs.BLACK, lw=0.9))
    t = np.linspace(0, 2 * np.pi, 200)
    for radius in (0.45, 0.9, 1.5, 2.2, 2.9):
        ax.plot(
            TARGET[0] + radius * np.cos(t),
            TARGET[1] + radius * np.sin(t),
            color=fs.LIGHT,
            lw=0.5,
            ls=":",
        )
    ax.plot(*TARGET, "*", ms=5.5, mfc=fs.WHITE, mec=fs.BLACK, mew=0.6)
    ax.set_xlim(0.2, 4.4)
    ax.set_ylim(-0.75, 4.0)


def main() -> None:
    """Compute both methods and write ``out/fig05_projection_vs_fw.png``.

    Returns
    -------
    None
    """
    fs.apply()
    fig, (left, right) = fs.plt.subplots(1, 2, figsize=(fs.COLUMN, 1.62))

    _base(left)
    current = np.array([3.3, 1.0])
    raw, projected = projected_step(current, 0.45)
    left.annotate(
        "", xy=raw, xytext=current, arrowprops={"arrowstyle": "-|>", "lw": 0.7, "color": fs.BLACK}
    )
    left.annotate(
        "",
        xy=projected,
        xytext=raw,
        arrowprops={"arrowstyle": "-|>", "lw": 0.6, "ls": "--", "color": fs.DARK},
    )
    left.plot(*current, "o", ms=3.2, mfc=fs.BLACK, mec=fs.BLACK)
    left.plot(*raw, "s", ms=3.2, mfc=fs.WHITE, mec=fs.BLACK, mew=0.6)
    left.plot(*projected, "o", ms=3.2, mfc=fs.WHITE, mec=fs.BLACK, mew=0.7)
    left.text(current[0] + 0.1, current[1] - 0.32, "$x_t$", fontsize=7, ha="center")
    left.text(projected[0] - 0.62, projected[1] - 0.42, "$x_{t+1}$", fontsize=7)
    left.text(2.4, -0.5, "une projection (PQ)\npar itération", fontsize=6.4, ha="center")
    fs.panel_label(left, "(a)", x=0.0, y=0.97)

    _base(right)
    xs, ss = frank_wolfe(4)
    for x, s in zip(xs[:-1], ss, strict=True):
        right.plot([x[0], s[0]], [x[1], s[1]], color=fs.MID, lw=0.4, ls=":")
    path = np.array(xs)
    right.plot(path[:, 0], path[:, 1], color=fs.BLACK, lw=0.7, marker="o", ms=2.6, mfc=fs.BLACK)
    for s in {tuple(v) for v in ss}:
        right.plot(*s, "D", ms=3.0, mfc=fs.WHITE, mec=fs.BLACK, mew=0.7, zorder=4)
    right.text(START[0] - 0.1, START[1] - 0.3, "$x_0$", fontsize=7, ha="center")
    right.text(xs[1][0] + 0.05, xs[1][1] + 0.18, "$x_1 = s_0$", fontsize=6.6, ha="left")
    right.text(xs[2][0] - 0.05, xs[2][1] - 0.35, "$x_2$", fontsize=6.6, ha="center")
    right.text(
        2.4, -0.5, "un PL par itération,\nitérés toujours dans $P$", fontsize=6.4, ha="center"
    )
    fs.panel_label(right, "(b)", x=0.0, y=0.97)
    fig.subplots_adjust(wspace=0.04)
    fs.save(fig, "fig05_projection_vs_fw")


if __name__ == "__main__":
    main()
