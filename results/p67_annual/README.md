# P67 — Facade-aware oracle, annual Radiance labels, room-level optimisation

This study answers three review points:
1. The daylight oracle ignored the glazing.
2. The validation was too narrow.
3. The per-room granularity measured in B7 was not used.

Scripts are in `lab/p67_annual/`; the new oracle is `archlux.light.facade_flux`.

## Protocol

**Corpus** (`corpus.py`). 96 houses, 12 per template: compact, garage_front, l_shape, office, rectangle, small, suite and user.
- Each house was drawn, rasterised, read back by `read_raster`, legalised with tiling and certified: all 96 are certified.
- Each house has 8 to 14 rooms and 5 to 10 windows.
- The windows read on the image were put back on the corrected facades.

**Geometries** (`label.py`). Each house contributes the certified plan plus 3 legal variants, 381 geometries in all.
- Each variant mixes x₀ + t(s − x₀), where s is the Frank-Wolfe vertex of a random linear objective.
- The domain is the article's: frozen contacts, inner area chords, minimum-area shares, a 1.5 m budget.
- Two additions: the tiling grid, and an equality per room edge on the outline (`domain.py`).
- Without these additions, the facades set back from the bounding box slid, and their windows were lost.

**Annual labels** (Radiance 6.1, daylight coefficients).
- `rfluxmtx` with `-ab 4 -ad 4096 -lw 2e-4`, Reinhart MF:1 (145 patches plus ground).
- Work plane at 0.80 m, 0.6 m grid.
- Reflectances 0.2 / 0.5 / 0.8, glazing transmittance 0.60.
- `gendaymtx` skies on TMY3 files for Phoenix, Miami, Chicago and San Francisco, at 8 azimuths.
- Occupied hours: 8 h to 18 h.
- Indicators per rectangle:
  - sDA 300 lx / 50 % (no blinds);
  - UDI 100–2000 lx;
  - mean illuminance.
- In total, 143,200 rows.
- Rotation convention checked: a scene turned +90° and the sky turned −90° correlate at 0.9995.
- Pitfall found and fixed: `rfluxmtx -ff` reads the sensors as binary. Use `-faf`.

**Validation** (`validate.py`, `lit_only.py`).
- Leave-one-template-out: one template is the test set, the next one calibrates the conformal step, and the 6 others train.
- Main metric: mean within-plan Spearman, which ranks the rooms of one plan at one azimuth.

**Optimisation** (`optimise.py`).
- 48 houses (6 per template) × 2 azimuths × 4 climates × 5 objectives = 1,920 runs.
- Every result is simulated again in Radiance.
- The learned models and the facade weights used for a house were fitted without its template.

## Results

### Ranking the rooms against annual Radiance (sDA, within-plan Spearman)

| Climate | split_flux (old) | facade | facade_cal | learned | hybrid | facade, lit rooms only | split_flux, lit rooms only | MAE sDA (hybrid) | conformal coverage (target 0.90) | half-width |
|---|---|---|---|---|---|---|---|---|---|---|
| Chicago | −0.225 | 0.961 | 0.953 | 0.907 | 0.906 | 0.807 | 0.031 | 0.042 | 0.893 | 0.107 |
| Miami | −0.229 | 0.953 | 0.948 | 0.902 | 0.902 | 0.742 | 0.023 | 0.044 | 0.880 | 0.100 |
| Phoenix | −0.226 | 0.959 | 0.949 | 0.903 | 0.904 | 0.784 | 0.034 | 0.041 | 0.883 | 0.095 |
| San Francisco | −0.225 | 0.958 | 0.949 | 0.903 | 0.905 | 0.783 | 0.037 | 0.042 | 0.882 | 0.098 |

- **The old oracle ranks the rooms backwards** (−0.23). Among lit rooms it ranks them at random (≈ 0.03).
  - The facade-aware oracle reaches 0.95–0.96 on all rooms and 0.74–0.81 on lit rooms only.
  - Part of the overall score comes from separating rooms with and without windows: 48 % of rectangles have a window.
- **Calibrated facing weights**: south 1, north ≈ 0.16–0.30. The second harmonic is negligible.
  - Calibration does not improve the ranking (0.95 against 0.96).
- **The learned per-room ensemble** predicts annual sDA with a 0.04 MAE.
  - Its ranking (0.90) is below the closed form's.
  - Adding the facade terms (hybrid) changes nothing.
- **Conformal coverage is 0.88–0.89 for a 0.90 target.** The calibration template is not exchangeable with the test template, so the guarantee does not carry over between plan families.

### Room-level Frank-Wolfe, judged by Radiance (Δ after − before, mean ± 95 % CI)

| Objective | Δ mean sDA | Δ sDA lit rooms | Δ worst lit room | worst room up / down (of 384) | at min area | < 0.90 m |
|---|---|---|---|---|---|---|
| A — old oracle, sum (article) | −0.072 ± 0.006 | −0.073 ± 0.007 | −0.162 ± 0.021 | 23 / 281 | 0 → 0.14 | 0.21 → 1.59 |
| B — facade, sum | +0.030 ± 0.003 | −0.064 ± 0.004 | −0.201 ± 0.026 | 28 / 253 | 0 → 0.20 | 0.21 → 4.02 |
| C — facade, soft-min lit rooms | −0.045 ± 0.004 | +0.030 ± 0.005 | −0.058 ± 0.019 | 96 / 163 | 0 → 0.09 | 0.21 → 0.58 |
| D — C + dimension guard | −0.041 ± 0.004 | +0.030 ± 0.005 | −0.058 ± 0.020 | 93 / 167 | 0 → 0 | 0.21 → 0 |
| E — learned, soft-min + guard | −0.035 ± 0.004 | +0.030 ± 0.006 | −0.016 ± 0.022 | 122 / 123 | 0 → 0 | 0.21 → 0 |

- **The old plan-level objective worsens physical daylight.** It costs 7 sDA points and the worst room loses 16 points.
  - It also creates narrow rooms: 1.6 rectangles under 0.90 m per plan.
- **A plan-level sum** (B) raises the mean only by growing corridors and windowless rooms.
  - Lit rooms lose, and 4 rectangles per plan fall under 0.90 m.
- **The room-level soft-min** (C, D, E) improves the lit rooms by 3 sDA points.
- **The guard removes dimension saturation** at no daylight cost: no rectangle at its minimum area, none under 0.90 m.
- **The learned objective is the only one whose worst room is neutral** (−0.016 ± 0.022: as many plans gain as lose).
  - No objective significantly improves the worst-lit room.

## Limits

- Rectangles of a merged room are closed boxes in the scene, so no light passes between them.
- No external obstruction. No blinds, hence no ASE.
- The sky is smeared over 145 patches.
- Variants and optimisation are limited to the plan's cell: same order, 1.5 m budget.
- The windows are those read on the images of synthetic houses. There is no measured building.

## Reproduce

```bash
python lab/p67_annual/corpus.py results/p67_annual/corpus.pkl 96
python lab/p67_annual/label.py results/p67_annual/corpus.pkl results/p67_annual/labels 3
python lab/p67_annual/validate.py results/p67_annual/labels results/p67_annual/validation
(cd lab/p67_annual && python lit_only.py ../../results/p67_annual/labels ../../results/p67_annual/validation/lit_only.json)
python lab/p67_annual/optimise.py results/p67_annual/corpus.pkl results/p67_annual/validation results/p67_annual/optimisation 48
python lab/p67_annual/report.py results/p67_annual
```

These steps need Radiance (`RADIANCE_HOME`, default `/opt/radiance`) and the EnergyPlus TMY3 files (`EPW_DIR`).

The pickles (`corpus.pkl`, `geometry.pkl`, `models.pkl`) are rebuilt by the scripts and are not versioned. Only `labels/labels.csv.gz`, `validation/*.csv|json` and `optimisation/runs.csv` are kept.
