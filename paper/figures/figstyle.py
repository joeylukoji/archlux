"""Shared greyscale style and helpers for the figures of the French manuscript.

Every figure of the manuscript is drawn by a script of this folder, from the raw files
of ``results/`` or from archlux itself: no figure is drawn by hand. The labels are in
French because the manuscript is; code, comments and docstrings stay in English
(ADR 0001).

The style is the one of a printed journal: serif type (Times metrics), black and greys
only, thin axes, sizes set for the final print width so that no figure is rescaled in
the document. A single-column figure is ``COLUMN`` inches wide, a full-width one
``PAGE`` inches.

Figures 1 and 2, the two diagrams of the method, are the exception: at the authors'
request they follow two reference drawings, in colour and in a sans-serif type; their
scripts set that style themselves.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[2]
"""Root of the repository."""

RESULTS = ROOT / "results"
"""Raw and summary results of the benchmarks."""

OUT = Path(__file__).resolve().parent / "out"
"""Where the figures are written."""

COLUMN = 3.13
"""Width of one column of the manuscript, in inches (A4, 19 mm margins, two columns)."""

PAGE = 6.6
"""Width of a figure spanning both columns, in inches."""

BLACK = "#000000"
DARK = "#404040"
MID = "#737373"
LIGHT = "#a6a6a6"
PALE = "#d9d9d9"
FAINT = "#efefef"
WHITE = "#ffffff"


def apply() -> None:
    """Set the matplotlib parameters shared by every figure.

    Returns
    -------
    None
        The parameters are set globally, for the running process.
    """
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "Liberation Serif", "Nimbus Roman", "DejaVu Serif"],
            "mathtext.fontset": "stix",
            "font.size": 7.5,
            "axes.titlesize": 8.0,
            "axes.labelsize": 7.5,
            "xtick.labelsize": 7.0,
            "ytick.labelsize": 7.0,
            "legend.fontsize": 6.8,
            "axes.linewidth": 0.6,
            "axes.edgecolor": BLACK,
            "axes.labelcolor": BLACK,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "xtick.major.width": 0.6,
            "ytick.major.width": 0.6,
            "xtick.major.size": 2.5,
            "ytick.major.size": 2.5,
            "xtick.color": BLACK,
            "ytick.color": BLACK,
            "lines.linewidth": 1.0,
            "patch.linewidth": 0.6,
            "hatch.linewidth": 0.5,
            "hatch.color": DARK,
            "legend.frameon": False,
            "savefig.dpi": 300,
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.02,
            "pdf.fonttype": 42,
            "axes.prop_cycle": mpl.cycler(color=[BLACK, MID, LIGHT, DARK]),
        }
    )


def save(fig: Figure, name: str, *, pdf: bool = False) -> Path:
    """Write a figure as a 300 dpi PNG (and optionally a vector PDF) under ``OUT``.

    Parameters
    ----------
    fig : Figure
        The figure to write; it is closed afterwards.
    name : str
        File name without extension, e.g. ``"fig09_validity"``.
    pdf : bool, optional
        Also write a vector PDF next to the PNG. Default ``False``.

    Returns
    -------
    Path
        Path of the PNG written.
    """
    OUT.mkdir(parents=True, exist_ok=True)
    png = OUT / f"{name}.png"
    fig.savefig(png, metadata={"Software": None})
    if pdf:
        fig.savefig(OUT / f"{name}.pdf")
    plt.close(fig)
    return png


def fr(value: float, digits: int = 1) -> str:
    """Format a number the French way, with a decimal comma.

    Parameters
    ----------
    value : float
        The number.
    digits : int, optional
        Digits after the decimal separator. Default 1.

    Returns
    -------
    str
        The formatted number, e.g. ``"17,2"`` for ``17.21``; a negative number gets a
        true minus sign (U+2212), as in typeset text.
    """
    return f"{value:.{digits}f}".replace(".", ",").replace("-", "\u2212")


def fr_formatter(digits: int = 0, suffix: str = "") -> FuncFormatter:
    """Tick formatter writing numbers with a decimal comma.

    Parameters
    ----------
    digits : int, optional
        Digits after the decimal separator. Default 0.
    suffix : str, optional
        Text appended to every tick label, e.g. ``" %"``. Default empty.

    Returns
    -------
    FuncFormatter
        A formatter for ``axis.set_major_formatter``.
    """
    return FuncFormatter(lambda x, _pos: fr(x, digits) + suffix)


def wilson(successes: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """Wilson score interval of a binomial proportion.

    Parameters
    ----------
    successes : int
        Number of successes.
    n : int
        Number of trials, positive.
    z : float, optional
        Normal quantile; the default gives a 95 % interval.

    Returns
    -------
    tuple of float
        Lower and upper bounds, as proportions in [0, 1].
    """
    p = successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def bootstrap_ci(
    statistic: Callable[[np.ndarray], float],
    n_items: int,
    *,
    seed: int = 0,
    n_resamples: int = 4000,
) -> tuple[float, float]:
    """Percentile bootstrap interval (95 %) of a statistic of resampled indices.

    Parameters
    ----------
    statistic : callable
        Maps an array of resampled indices (with replacement) to a number.
    n_items : int
        Number of items resampled.
    seed : int, optional
        Seed of the generator; the interval is reproducible. Default 0.
    n_resamples : int, optional
        Number of bootstrap resamples. Default 4000.

    Returns
    -------
    tuple of float
        The 2.5 % and 97.5 % quantiles of the bootstrap distribution.
    """
    rng = np.random.default_rng(seed)
    values = [statistic(rng.integers(0, n_items, n_items)) for _ in range(n_resamples)]
    low, high = np.nanquantile(values, [0.025, 0.975])
    return float(low), float(high)


def panel_label(ax: plt.Axes, text: str, *, x: float = -0.02, y: float = 1.02) -> None:
    """Write a panel letter such as ``(a)`` at the top left of an axes.

    Parameters
    ----------
    ax : Axes
        The axes labelled.
    text : str
        The label, e.g. ``"(a)"``.
    x, y : float, optional
        Position in axes coordinates.

    Returns
    -------
    None
    """
    ax.text(x, y, text, transform=ax.transAxes, ha="left", va="bottom", fontweight="bold")


def read_markdown_table(path: Path, first_header: str) -> list[dict[str, str]]:
    """Read the Markdown table of a results file whose first header cell is given.

    Parameters
    ----------
    path : Path
        A Markdown file of ``results/``.
    first_header : str
        Text of the first header cell of the wanted table.

    Returns
    -------
    list of dict
        One dict per row, keyed by the header cells, values stripped of ``*`` marks.

    Raises
    ------
    ValueError
        If no table starts with that header.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and cells and cells[0] == first_header:
            rows = []
            for body in lines[i + 2 :]:
                if not body.startswith("|"):
                    break
                values = [c.strip().replace("*", "") for c in body.strip().strip("|").split("|")]
                rows.append(dict(zip(cells, values, strict=False)))
            return rows
    raise ValueError(f"no table with header {first_header!r} in {path}")


def errorbar_h(
    ax: plt.Axes,
    y: Sequence[float],
    x: Sequence[float],
    low: Sequence[float],
    high: Sequence[float],
    *,
    marker: str = "o",
    face: str = BLACK,
) -> None:
    """Draw horizontal point estimates with their interval.

    Parameters
    ----------
    ax : Axes
        Target axes.
    y : sequence of float
        Vertical positions.
    x : sequence of float
        Point estimates.
    low, high : sequence of float
        Interval bounds.
    marker : str, optional
        Marker of the estimate. Default ``"o"``.
    face : str, optional
        Fill colour of the marker. Default black.

    Returns
    -------
    None
    """
    for yi, xi, lo, hi in zip(y, x, low, high, strict=True):
        ax.plot([lo, hi], [yi, yi], color=BLACK, lw=0.8, solid_capstyle="butt", zorder=2)
        ax.plot([lo, lo], [yi - 0.12, yi + 0.12], color=BLACK, lw=0.6, zorder=2)
        ax.plot([hi, hi], [yi - 0.12, yi + 0.12], color=BLACK, lw=0.6, zorder=2)
        ax.plot(xi, yi, marker=marker, ms=3.6, mfc=face, mec=BLACK, mew=0.6, zorder=3)
