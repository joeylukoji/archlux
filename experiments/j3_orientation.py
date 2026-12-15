"""One 2x2 plan, eight orientations, milestone 3 review (PLAN.md phase 2).

Analytic surrogate, with and without minimum areas (12 m² per room type). Raw rows and
one SVG sheet per variant, deterministic, byte-stable. Sweep and circular-linear fit:
:mod:`archlux.bench.orientation`.
"""

import csv
import sys
from pathlib import Path

import archlux as ax
from archlux.bench.orientation import harmonic_summary, orientation_sweep, quad_plan
from archlux.export.svg import sheet
from archlux.light.analytic import AnalyticSurrogate

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
FIELDS = ("minimum_area_m2", "deg", "moved_from_l1_m", "h_sw", "h_nw", "smallest_room_m2")
with (OUT / "j3_orientation.csv").open("w", newline="", encoding="utf-8") as handle:
    writer = csv.DictWriter(handle, FIELDS, lineterminator="\n")
    writer.writeheader()
    for minimum in (0.0, 12.0):
        ref = ax.Regulation(tuple((t, minimum) for t in ("bedroom", "living_room") if minimum), 1.0)
        points = orientation_sweep(quad_plan(), ref, ax.legalize, AnalyticSurrogate())
        for p in points:
            rooms = {r.id: r for r in p.plan.rooms}
            smallest = min(r.w * r.h for r in p.plan.rooms)
            cells = (f"{p.moved:.6f}", f"{rooms['sw'].h:.6f}", f"{rooms['nw'].h:.6f}")
            row = (minimum, p.deg, *cells, f"{smallest:.6f}")
            writer.writerow(dict(zip(FIELDS, row, strict=True)))
        panels = tuple((p.plan, f"{p.deg} deg") for p in points)
        name = f"j3_orientation_min{minimum:g}.svg"
        (OUT / name).write_text(sheet(panels, columns=8), encoding="utf-8")
        amp, peak, r2 = harmonic_summary(points)  # descriptive only
        print(f"minimum {minimum:g}: amplitude {amp:.2f} m at {peak:.0f} deg, R2 {r2:.2f}")
