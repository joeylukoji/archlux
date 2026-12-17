"""Figure 1: the legalization flow, drawn as a layered flow diagram.

The layout follows the reference sent by the authors: coloured rounded blocks, a dashed
call arrow above and a return arrow below between each pair of blocks, a short role under
each block, the name of its layer, and two rules grouping the layers by the kind of
guarantee they give. The geometry is exact (certificate); the daylight is probabilistic
(conformal interval). The trust-region radius is a user budget, not a calibrated value.

The drawing is made in the pixel frame of the reference (1024 x 525) and printed at the
full page width.
"""

from __future__ import annotations

import figstyle as fs
import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.patches import FancyBboxPatch

TEAL = "#8c8c8c"
RED = "#4d4d4d"
GREY = "#737373"
SALMON = "#999999"
AQUA = "#262626"
INK = "#1a1a1a"

WIDTH, HEIGHT = 1024.0, 525.0
TOP, BOTTOM = 57.0, 297.0
BOX_W = 128.0
PITCH = 208.0
LEFT = 36.0
X = [LEFT + i * PITCH for i in range(5)]
"""Left edge of the five block columns."""


def _block(ax: Axes, x: float, y0: float, y1: float, colour: str) -> None:
    """Draw one rounded block from ``y0`` (top) to ``y1`` (bottom)."""
    ax.add_patch(
        FancyBboxPatch(
            (x, y0),
            BOX_W,
            y1 - y0,
            boxstyle="round,pad=0,rounding_size=13",
            fc=colour,
            ec="none",
        )
    )


def _arrow(ax: Axes, x0: float, x1: float, y: float, colour: str, *, dashed: bool = True) -> None:
    """Draw a horizontal arrow from ``x0`` to ``x1`` with an open chevron head."""
    head = 9.0 if x1 > x0 else -9.0
    ax.plot(
        [x0, x1 - head * 0.2],
        [y, y],
        color=colour,
        lw=1.3,
        ls=(0, (2.6, 1.9)) if dashed else "-",
        solid_capstyle="butt",
        dash_capstyle="butt",
    )
    ax.plot(
        [x1 - head, x1, x1 - head],
        [y - 6.5, y, y + 6.5],
        color=colour,
        lw=1.3,
        solid_joinstyle="miter",
        solid_capstyle="butt",
    )


def _text(ax: Axes, x: float, y: float, text: str, size: float, **kw: object) -> None:
    """Write centred text in the pixel frame."""
    style = {"ha": "center", "va": "center", "color": INK, "fontsize": size}
    style.update(kw)
    ax.text(x, y, text, **style)


def _blocks(ax: Axes) -> None:
    """The six blocks and their white titles."""
    centre = [x + BOX_W / 2 for x in X]
    _block(ax, X[0], TOP, BOTTOM, TEAL)
    _block(ax, X[1], TOP, BOTTOM, RED)
    _block(ax, X[2], TOP, BOTTOM, GREY)
    _block(ax, X[3], TOP, BOTTOM, SALMON)
    _block(ax, X[4], TOP, 163, AQUA)
    _block(ax, X[4], 191, BOTTOM, AQUA)
    white = {"color": "white", "fontweight": "semibold"}
    _text(ax, centre[0], 160, "HouseDiffusion", 6.4, **white)
    _text(ax, centre[0], 195, "GSDiff", 6.4, **white)
    _text(ax, centre[1], 178, "Légalisation", 8.4, **white)
    _text(ax, centre[2], 178, "Optimisation\nFrank-Wolfe", 8.4, linespacing=1.15, **white)
    _text(ax, centre[3], 178, r"Substitut $\hat{f}$", 8.4, **white)
    _text(ax, centre[4], 110, "Oracle", 8.4, **white)
    _text(ax, centre[4], 244, "Calibration\nconforme", 8.4, linespacing=1.1, **white)


def _flows(ax: Axes) -> None:
    """Call arrows (above) and return arrows (below) between the blocks."""
    gap = [(X[i] + BOX_W + 4, X[i + 1] - 4) for i in range(4)]
    mid = [(a + b) / 2 for a, b in gap]
    small = {"fontweight": "medium"}
    # generator <-> legalization
    _arrow(ax, gap[0][0], gap[0][1], 124, TEAL)
    _text(ax, mid[0], 108, r"plan $x_0$", 6.4, **small)
    _arrow(ax, gap[0][1], gap[0][0], 240, RED, dashed=False)
    _text(ax, mid[0], 222, r"$x^{\ast}$ certifié", 6.4, **small)
    _text(ax, mid[0], 258, "ou Farkas", 6.4, **small)
    # legalization <-> Frank-Wolfe
    _arrow(ax, gap[1][0], gap[1][1], 124, RED)
    _text(ax, mid[1], 108, "plan légal", 6.4, **small)
    _arrow(ax, gap[1][1], gap[1][0], 240, GREY)
    _text(ax, mid[1], 224, r"$x^{\ast}$", 6.4, **small)
    # Frank-Wolfe <-> surrogate
    _arrow(ax, gap[2][0], gap[2][1], 124, GREY)
    _text(ax, mid[2], 108, r"itéré $x_t$", 6.4, **small)
    _arrow(ax, gap[2][1], gap[2][0], 240, SALMON)
    _text(ax, mid[2], 224, r"$\nabla\hat{f}(x_t)$", 6.4, **small)
    # surrogate <-> oracle and calibration
    _arrow(ax, gap[3][0], gap[3][1], 92, SALMON)
    _text(ax, mid[3], 78, "plans", 6.4, **small)
    _arrow(ax, gap[3][1], gap[3][0], 130, AQUA)
    _text(ax, mid[3], 113, "étiquettes", 6.4, **small)
    _arrow(ax, gap[3][0], gap[3][1], 226, SALMON)
    _text(ax, mid[3], 210, r"$\hat{f},\ \hat{\sigma}$", 6.4, **small)
    _arrow(ax, gap[3][1], gap[3][0], 266, AQUA)
    _text(ax, mid[3], 248, r"quantile $\hat{q}$", 6.4, **small)


def _layers(ax: Axes) -> None:
    """Roles under the blocks, layer names, and the two guarantee rules."""
    centre = [x + BOX_W / 2 for x in X]
    role = {"fontweight": "medium", "va": "top", "linespacing": 1.15}
    _text(ax, centre[0], 304, "Plan généré\nou reconstruit", 6.4, **role)
    _text(ax, centre[1], 304, "Programme linéaire\nsur P(\u03c3, E)", 6.4, **role)
    _text(ax, centre[2], 304, "Même programme,\n" + r"coût $-\nabla\hat{f}$", 6.4, **role)
    _text(ax, centre[3], 304, "Forme close ou\nperceptron, gelé", 6.4, **role)
    layer = {"fontweight": "semibold"}
    _text(ax, (centre[0] + centre[1]) / 2, 373, "Géométrie", 8.6, **layer)
    _text(ax, centre[2], 373, "Optimisation", 8.6, **layer)
    _text(ax, centre[3], 373, "Substitution", 8.6, **layer)
    _text(ax, centre[4], 373, "Référence", 8.6, **layer)
    exact = (X[0], X[2] + BOX_W)
    proba = (X[3], X[4] + BOX_W)
    ax.plot(exact, [413, 413], color=INK, lw=0.9, solid_capstyle="butt")
    _text(ax, sum(exact) / 2, 435, "Géométrie : garantie exacte", 8.6, fontweight="medium")
    ax.plot(proba, [467, 467], color=INK, lw=0.9, solid_capstyle="butt")
    _text(ax, sum(proba) / 2, 489, "Éclairement : garantie probabiliste", 8.6, fontweight="medium")


def main() -> None:
    """Draw and save Figure 1."""
    fs.apply()
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Roboto", "Inter", "Liberation Sans", "DejaVu Sans"],
            "mathtext.fontset": "dejavusans",
        }
    )
    fig = plt.figure(figsize=(fs.PAGE, fs.PAGE * HEIGHT / WIDTH))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, WIDTH)
    ax.set_ylim(HEIGHT, 0)
    ax.set_axis_off()
    _text(ax, WIDTH / 2, 20, "Flux de légalisation", 9.4, fontweight="semibold")
    _blocks(ax)
    _flows(ax)
    _layers(ax)
    fs.save(fig, "fig01_overview")


if __name__ == "__main__":
    main()
