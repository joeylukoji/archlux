"""Figure: where the variance of room irradiance lies (B7, Swiss Dwellings).

The shares are read from the table of ``results/j7_variance.md`` (one-way fixed-effect
R2 of each grouping, on 367,466 rooms): the corpus itself is not redistributed. The last
bar is the share left within dwellings, ``1 - R2(dwelling)``.
"""

from __future__ import annotations

import figstyle as fs
import numpy as np

SOURCE = fs.RESULTS / "j7_variance.md"
LABELS = {
    "building identity": "bâtiment",
    "building x floor": "bâtiment $\\times$ étage",
    "apartment identity": "logement",
    "floor number alone": "numéro d'étage seul",
}


def shares() -> list[tuple[str, float]]:
    """Label and share of variance (in %) of each grouping, then of the residual.

    Returns
    -------
    list of (str, float)
        Rows top to bottom.
    """
    table = fs.read_markdown_table(SOURCE, "fixed effect")
    values = {row["fixed effect"]: 100 * float(row["R2"]) for row in table}
    rows = [(LABELS[key], values[key]) for key in LABELS]
    rows.append(("intra-logement (résidu)", 100 - values["apartment identity"]))
    return rows


def main() -> None:
    """Draw the shares and write ``out/fig10_variance.png``.

    Returns
    -------
    None
    """
    fs.apply()
    rows = shares()
    y = np.arange(len(rows))[::-1]
    fig, ax = fs.plt.subplots(figsize=(fs.COLUMN, 1.3))
    for yi, (label, share) in zip(y, rows, strict=True):
        residual = label.startswith("intra")
        ax.barh(
            yi,
            share,
            height=0.6,
            color=fs.WHITE if residual else fs.MID,
            edgecolor=fs.BLACK,
            lw=0.6,
            hatch="////" if residual else None,
        )
        ax.text(share + 1.5, yi, fs.fr(share) + " %", va="center", fontsize=6.6)
    ax.set_yticks(y, [label for label, _ in rows])
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(0, 108)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xlabel("part de la variance de l'éclairement des pièces (%)")
    ax.spines["left"].set_visible(False)
    fs.save(fig, "fig10_variance")


if __name__ == "__main__":
    main()
