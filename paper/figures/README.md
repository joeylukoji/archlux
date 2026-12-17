# Figures of the French manuscript

Every figure of the manuscript (`Légalisation géométrique des plans générés`) is drawn by
a script of this folder, from the raw files of `results/` or by running archlux itself.
No figure is drawn by hand, and no number shown in a figure is typed in a script when a
raw file holds it.

The style is greyscale, serif (Times metrics) and sized for the print width, so that no
figure is rescaled in the document: one column is 3.13 in, the full page 6.6 in
(`figstyle.py`). Figures 1 and 2 are the exception: at the authors' request they follow
two reference drawings, in colour and sans-serif type. Labels are in French because the
manuscript is; code and comments are in English (ADR 0001).

## Regenerate

```bash
pip install -e ".[paper]"
python paper/figures/make_all.py
```

The PNG files (300 dpi) are written to `paper/figures/out/`. One figure only:
`python paper/figures/make_all.py fig09`.

Figure 13 renders house plans with Chromium, as the lab benchmark does: it needs Node.js
and Playwright's Chromium (`lab/archlux_by_models/realistic_bench.py`). Without them, run
the other figures with an explicit list.

## Figures and their sources

| Fig. | Script | Shows | Source |
|---|---|---|---|
| 1 | `fig01_overview.py` | The legalization flow: blocks, call and return arrows, layers, exact and probabilistic guarantees (colour, after the authors' reference) | the code (`legalize`, `frank_wolfe`, `uq`) |
| 2 | `fig02_layers.py` | The framework as stacked layers, from the data to the designer (colour, after the authors' reference) | the code; schematic pictograms |
| 3 | `fig03_two_costs.py` | One polytope, two linear costs: legalization and the Frank-Wolfe oracle | computed with `scipy.optimize.linprog` |
| 4 | `fig04_opening_orientation.py` | Opening stored relative to its wall; azimuth as harmonics | `archlux.types.Opening`, `archlux.orient.circular` |
| 5 | `fig05_projection_vs_fw.py` | Projected gradient against Frank-Wolfe on a toy concave objective | computed, step rule of `archlux.solve.frank_wolfe` |
| 6 | `fig06_conformal.py` | Split-conformal quantile (schematic) and measured coverage under selection | `results/p64_selection_raw.csv` |
| 7 | `fig07_generated_plan.py` | HouseDiffusion plan `hd0012`, generated and legalized | `results/j9_inputs.json`, legalized by archlux |
| 8 | `fig08_grid_size.py` | Repair rate of generated plans against the size of the implicit grid | `results/j8_{etoile,plausible,divers}_raw.csv` |
| 9 | `fig09_validity.py` | Certified-valid plans by benchmark and method, cluster intervals | `results/j2_validity_raw.csv`, `j7_repair_raw.csv`, `p65_repair_baselines_raw.csv`, `j8_*_raw.csv` |
| 10 | `fig10_variance.py` | Share of the variance of room irradiance by grouping (Swiss Dwellings) | `results/j7_variance.md` |
| 11 | `fig11_predicted_gains.py` | B9 gains predicted by the surrogate and given by the closed-form reference | `results/b9_three_states.csv` |
| 12 | `fig12_radiance.py` | Radiance check: gain of the optimized plans, and ranking agreement per sky | `results/p62_radiance/v3/optimisation.csv`, `v4/ranking_by_sky.csv` |
| 13 | `fig13_realistic_plans.py` | Two realistic houses with rooms under their legal minimum, before and after | `lab/archlux_by_models` pipeline, run end to end |
| 14 | `fig14_annual.py` | Annual Radiance study (B13): room ranking of each predictor per climate, and sDA change per objective | `results/p67_annual/validation/summary.json`, `lit_only.json`, `optimisation/runs.csv` |

Two values are read from summaries because the corpus behind them is not redistributed:
the MSD idempotence check of Fig. 9 (400/400, `results/j7_msd_idempotence.md`) and the
variance shares of Fig. 10 (`results/j7_variance.md`).

## What the figures do not claim

- Figs. 1 and 2 are diagrams of the method, not data; the pictograms of Fig. 2 are schematic.
- Fig. 6 (a) is a schematic (a half-normal density), not data.
- Fig. 11 compares two models: neither is a physical simulation. The physical check is
  Fig. 12, on a different corpus (48 two-room plans, one site).
- Fig. 13 shows areas measured to the wall axes, as archlux models walls as lines: net
  floor areas, inside the walls, are smaller.
