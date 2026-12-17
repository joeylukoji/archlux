"""Figure 4: an opening is stored relative to its wall; an azimuth as harmonics.

(a) follows ``archlux.types.Opening``: ``s`` is the abscissa of the opening's **centre**
along wall ``k``, in [0, 1], and ``relative_width`` its width as a fraction of the wall.
(b) follows ``archlux.orient.circular``: an azimuth enters a model as
``(cos t, sin t, cos 2t, sin 2t)``, never as raw degrees.
"""

from __future__ import annotations

import figstyle as fs
import numpy as np
from matplotlib.axes import Axes
from matplotlib.patches import Arc, Rectangle

CENTRE = 0.42
"""Abscissa ``s`` of the window centre along its wall."""

WIDTH = 0.3
"""Relative width of the window."""


def _opening(ax: Axes) -> None:
    """Panel (a): a room, its wall ``k`` and a window placed by ``(k, s, w)``."""
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), 4.0, 2.0, fc=fs.WHITE, ec=fs.MID, lw=0.6))
    ax.add_patch(Rectangle((0, -0.16), 4.0, 0.16, fc=fs.DARK, ec=fs.BLACK, lw=0.6))
    left = 4.0 * (CENTRE - WIDTH / 2)
    ax.add_patch(Rectangle((left, -0.16), 4.0 * WIDTH, 0.16, fc=fs.WHITE, ec=fs.BLACK, lw=0.7))
    ax.plot([left, left + 4.0 * WIDTH], [-0.08, -0.08], color=fs.BLACK, lw=0.5)
    ax.text(2.0, 1.35, "pièce", ha="center", color=fs.MID, fontsize=7)
    ax.text(
        2.0,
        0.95,
        "ouverture $(k, s, w)$ :\nliée au mur, jamais absolue",
        ha="center",
        va="center",
        fontsize=6.4,
    )
    ax.text(-0.08, -0.08, "mur $k$", ha="right", va="center", fontsize=6.8)
    centre = 4.0 * CENTRE
    ax.annotate(
        "",
        xy=(left + 4.0 * WIDTH, 0.14),
        xytext=(left, 0.14),
        arrowprops={"arrowstyle": "<|-|>", "lw": 0.5, "color": fs.BLACK, "mutation_scale": 5},
    )
    ax.text(centre, 0.22, "$w$", ha="center", va="bottom", fontsize=7)
    # Curvilinear abscissa below the wall.
    ax.annotate(
        "",
        xy=(4.0, -0.5),
        xytext=(0, -0.5),
        arrowprops={"arrowstyle": "-|>", "lw": 0.6, "color": fs.BLACK},
    )
    for x, label in ((0.0, "0"), (4.0, "1")):
        ax.plot([x, x], [-0.57, -0.43], color=fs.BLACK, lw=0.6)
        ax.text(x, -0.64, label, ha="center", va="top", fontsize=6.8)
    ax.plot([centre, centre], [-0.2, -0.5], color=fs.BLACK, lw=0.5, ls=":")
    ax.text(centre, -0.64, "$s$", ha="center", va="top", fontsize=7)
    ax.set_xlim(-0.85, 4.15)
    ax.set_ylim(-0.95, 2.1)
    fs.panel_label(ax, "(a)", x=0.0, y=0.98)


def _orientation(ax: Axes) -> None:
    """Panel (b): the azimuth as a point of the unit circle."""
    ax.set_aspect("equal")
    ax.axis("off")
    t = np.linspace(0, 2 * np.pi, 361)
    ax.plot(np.cos(t), np.sin(t), color=fs.MID, lw=0.7)
    ax.plot([-1.2, 1.2], [0, 0], color=fs.LIGHT, lw=0.5)
    ax.plot([0, 0], [-1.2, 1.2], color=fs.LIGHT, lw=0.5)
    theta = np.radians(35)
    point = np.array([np.cos(theta), np.sin(theta)])
    ax.annotate(
        "", xy=point, xytext=(0, 0), arrowprops={"arrowstyle": "-|>", "lw": 0.8, "color": fs.BLACK}
    )
    ax.plot([point[0], point[0]], [0, point[1]], color=fs.BLACK, lw=0.4, ls=":")
    ax.plot([0, point[0]], [point[1], point[1]], color=fs.BLACK, lw=0.4, ls=":")
    ax.add_patch(Arc((0, 0), 0.55, 0.55, theta1=0, theta2=35, lw=0.6, color=fs.BLACK))
    ax.text(0.33, 0.06, "$\\theta$", fontsize=7)
    ax.text(point[0] - 0.1, point[1] + 0.12, "$(\\cos\\theta, \\sin\\theta)$", fontsize=6.6)
    for degrees in (-7, 7):
        r = np.radians(degrees)
        ax.plot(np.cos(r), np.sin(r), "o", ms=1.8, mfc=fs.BLACK, mec=fs.BLACK)
    ax.text(1.12, -0.08, "359° et 1° :\nvoisins", fontsize=6.2, va="top")
    ax.set_xlim(-1.3, 2.0)
    ax.set_ylim(-1.3, 1.45)
    fs.panel_label(ax, "(b)", x=0.0, y=0.98)


def main() -> None:
    """Draw both panels and write ``out/fig04_opening_orientation.png``.

    Returns
    -------
    None
    """
    fs.apply()
    fig, (left, right) = fs.plt.subplots(
        1, 2, figsize=(fs.COLUMN, 1.3), gridspec_kw={"width_ratios": [1.45, 1.0]}
    )
    _opening(left)
    _orientation(right)
    fig.subplots_adjust(wspace=0.05)
    fs.save(fig, "fig04_opening_orientation")


if __name__ == "__main__":
    main()
