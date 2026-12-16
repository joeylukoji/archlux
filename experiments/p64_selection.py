"""Preregistration 6.4 (docs/preregistration/6.4-coverage-under-selection.md): coverage
of the passive procedure on exchangeable plans and of the selection-adjusted (weighted
conformal) procedure on plans Frank-Wolfe returned and a randomized rule kept.
Reference oracle: the frozen SplitFluxOracle (Radiance, 6.2, is postponed).
Usage: p64_selection.py [OUT_DIR] [N_SOURCES] [DRAWS]. Logic: archlux.bench.selection_adjusted."""

import sys
from pathlib import Path

import archlux as ax
from archlux.bench import repro, selection as sel, selection_adjusted as p64
from archlux.data.synthetic import TWO_ROOM_OUTLINE, two_room_plan
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.split_flux import SplitFluxOracle
from archlux.seeds import derive

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
N = int(sys.argv[2]) if len(sys.argv) > 2 else 400
DRAWS = int(sys.argv[3]) if len(sys.argv) > 3 else 24
SEED, ALPHA = 17, 0.10
policy = sel.legalize_policy(ax.legalize, two_room_plan, TWO_ROOM_OUTLINE, ax.Regulation((), 1.0))
rows, records = p64.run_protocol(
    sel.two_room_variants(N, seed=derive(SEED, "6.4/sources")),
    base=AnalyticSurrogate(),
    oracle=SplitFluxOracle(),
    make_policy=policy,
    seed=SEED,
    repetitions=DRAWS,
    alpha=ALPHA,
)
raw, md = OUT / "p64_selection_raw.csv", OUT / "p64_selection.md"
sel.write_rows(raw, rows)
head = f"# 6.4 Coverage under selection\n\n{N} source plans x 4 azimuths, {DRAWS} calibration "
head += f"draws, alpha = {ALPHA}, seed {SEED}, oracle SplitFluxOracle. Raw rows: `{raw.name}`.\n\n"
md.write_text(head + p64.to_markdown(rows, records), encoding="utf-8")
params = {"n_sources": N, "azimuths": 4, "draws": DRAWS, "alpha": ALPHA, "policy": "legalize"}
params |= {"fractions": (0.4, 0.1, 0.25, 0.25), "sharpness": p64.SHARPNESS, "delta": 0.04}
command = f"python experiments/p64_selection.py {OUT} {N} {DRAWS}"
run = repro.record(seed=SEED, command=command, parameters=params, outputs=[raw, md])
repro.write_record(OUT / "p64_selection_manifest.json", {**run, "runs": records})
