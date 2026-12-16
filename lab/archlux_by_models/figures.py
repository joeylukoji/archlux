"""Draw the reconstruction figures of the realistic plans into ``results/figures``."""

import json
import warnings
from pathlib import Path

import housegen
import numpy as np
import realistic_bench as rb
import reconstruct
from PIL import Image

import archlux as ax
from archlux.data.raster_plans import read_raster

HERE = Path(__file__).parent
FIG = HERE / "results" / "figures"


def draw(rgb, labels, name, caption, px_per_m=None):
    reading = read_raster(rgb, labels=labels, px_per_m=px_per_m)
    drawn = reading.drawn
    plan = ax.legalize(drawn.plan, drawn.ctx, tiling=True, merges=drawn.merges)
    areas = reconstruct.figure(rgb, reading, plan, FIG / f"{name}.svg", caption)
    print(name, "certified" if plan.certificate.geometry.valid else "NOT certified", areas)


def main():
    warnings.simplefilter("ignore")
    rgb = np.asarray(Image.open(HERE / "plans" / "user_house.webp").convert("RGB"))
    labels = [
        tuple(x)
        for x in json.loads((HERE / "plans" / "user_house_labels.json").read_text())["labels"]
    ]
    draw(
        rgb,
        labels,
        "user_house_reconstruction",
        "Left: the plan image. Right: archlux reading, certified valid, redrawn (net areas).",
    )
    draw(
        rgb,
        [],
        "user_house_reconstruction_no_text",
        "Left: the plan image. Right: archlux reading without any text (names guessed from the drawing).",
        px_per_m=66.6,
    )
    house = housegen.generate("user", 3)
    draw(
        rb.load(house, 67, 50),
        rb.oracle_labels(house, 67),
        "realistic_user_03_reconstruction",
        "Left: generated plan (webp q50). Right: archlux reading, certified, redrawn.",
    )


if __name__ == "__main__":
    main()
