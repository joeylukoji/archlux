# 6.2 Physical validation against Radiance

`PLAN.md` 6.2. Every model of the paper (the frozen `SplitFluxOracle`, the
`AnalyticSurrogate`, and the `DenseSurrogate` before and after commit `04061bb`) set
against Radiance 6.1a (LBNL release `39b99660`, Windows build) through
`archlux.light.radiance.RadianceReference`. Scripts: [`experiments/p62_radiance/`](../../experiments/p62_radiance/README.md).

| file | what |
|---|---|
| `v3/plans.json`, `v3/runs.jsonl` | 440 plans and their Radiance mean illuminance (CIE overcast, `-aa 0.05`) |
| `v3/report.md`, `v3/ranking.csv`, `v3/optimisation.csv` | ranking (part A) and Frank-Wolfe before/after (part B) |
| `v4/plans.json`, `v4/runs.jsonl` | 315 traces: 60 plans x 5 skies, 15 plans with fine settings; every sensor value kept |
| `v4/report.md`, `v4/readings.csv`, `v4/ranking_by_sky.csv` | reliability (R), skies (S), quantities (Q) |
| `summary.md` | cross-run checks: repeatability, paired objectives, per seed, floor area, orientation |
| `SHA256SUMS` | `sha256sum -c SHA256SUMS` from this directory |

`plans.json` and every table are regenerated bit for bit from the branch's code
(checked on 2026-12-17: `prepare` gives the same 440 and 315 plans and the same
predictions, `analyze` the same tables). Only `runs.jsonl` needs Radiance.

## Results

### 1. The optimisation gain is physical (v3 part B, the main result)

48 two-room plans (`split2`, the `j4_reliability` protocol, seeds 17-19 x 16 plans), each
legalized without objective, then by Frank-Wolfe with each objective; Radiance measures
both. CIE overcast sky. Gain in total flux (mean x floor area); the mean-illuminance gain
is the same to 0.05 point because Frank-Wolfe keeps the floor area.

| objective | plans moved | Radiance gain | 95 % CI (bootstrap) | Wilcoxon p | plans degraded |
|---|---|---|---|---|---|
| oracle | 48/48 | **+2.93 %** | [+2.34, +3.48] | 9.0e-12 | 4/48 |
| DenseSurrogate before `04061bb` | 48/48 | +2.05 % | [+1.47, +2.66] | 1.9e-07 | 10/48 |
| AnalyticSurrogate | 35/48 | +2.02 % | [+1.49, +2.57] | 1.3e-09 | 9/48 |
| DenseSurrogate after `04061bb` | 48/48 | +1.89 % | [+1.30, +2.51] | 8.9e-07 | 11/48 |

Spearman between the gain the oracle predicts and the gain Radiance measures: 0.43.
Paired on the same plans (`summary.md` §2): the oracle beats every surrogate (+0.9 to
+1.0 point, p < 0.001); the surrogates do not differ from each other (p >= 0.37), so the
`04061bb` fix, which made the gradient agree with the oracle (sign agreement 69.7 % ->
99.7 %), does not show up as a physical gain. Per seed (§3) the new dense ranges from
+0.91 % (seed 17, 8/16 degraded) to +3.07 % (seed 18, none degraded): its spread across
training draws is larger than the gap between surrogates.

### 2. The models do not rank different plans as Radiance does

200 plans in four families (v3 part A), within-family Spearman, averaged. Under the
overcast sky every model is at rho ~ 0 (oracle 0.01 [-0.13, 0.15] against total
flux). v4 repeats 60 of them under five skies and four readings of the same trace (mean,
total flux, area fraction above 300 lux as a point-in-time sDA proxy, area above 300 lux):

| sky | oracle, mean lux | oracle, lit fraction |
|---|---|---|
| CIE overcast | +0.18 [-0.10, 0.45] | +0.16 [-0.13, 0.41] |
| 21 Mar 10:00, sun | -0.13 [-0.38, 0.13] | **-0.30** [-0.52, -0.04] |
| 21 Mar 14:00, sun | **-0.52** [-0.69, -0.28] | -0.23 [-0.47, 0.03] |
| 21 Jun 12:00, sun | **-0.40** [-0.59, -0.12] | -0.16 [-0.41, 0.10] |
| 21 Dec 12:00, sun | **-0.40** [-0.60, -0.14] | **-0.45** [-0.63, -0.21] |
| four clear skies, mean lit fraction | | **-0.36** [-0.56, -0.08] |

The surrogates follow the oracle within 0.05 everywhere (they are trained on it); the
analytic one is slightly worse. The reading does not change the verdict: the sign
problem is not a mean-versus-flux artefact.

**Why (`summary.md` §5).** The oracle's orientation term (eight 45° sectors, south best,
`analytic.SECTOR_FACTORS`) peaks near 200-210° in every family, with a relative amplitude
of 0.42-0.56. Radiance under the overcast sky barely depends on orientation (amplitude
0.05-0.13), as a rotation-symmetric CIE sky should. Under sun it does (0.37-0.72), with
a peak that follows the sun: about 100° at 10:00, about 20° at 14:00, 50-90° at noon. The
oracle's preferred azimuth is 85-180° away from Radiance's: under sun it ranks plans
by an orientation preference that the scene geometry contradicts. The sector table is a
heading of the building, while `RadianceReference` rotates the plan geometry
counterclockwise and lights the façades `facade_glazing` puts on the outline; the two do
not encode the same object, and nothing in the oracle knows which façade is glazed.

Floor area (§4) is not the cause: its within-family rho with Radiance's reading stays
within ±0.30, and with the oracle at +0.11.

### 3. Reliability of the reference

- **Repeatability** (§1): the 60 overcast plans traced twice give Spearman 1.000, median
  gap 0.1 %. `rtrace` is deterministic for identical inputs; the pipeline is sound.
- **Convergence** (v4 part R): 15 plans (`split2`, `t2`, `t3_load_bearing`; `generated`
  was too slow) traced again with finer settings (`-aa 0.035 -ad 2048 -as 1024 -ar 512`,
  geometry snapped at 0.05 m instead of 0.15 m). Spearman with the default run is
  0.41 (mean), 0.60 (total flux); median relative gap 43 %. Part of the gap is the finer
  snap, which moves walls and openings; the run does not separate it from sampling.
  Read the absolute illuminances as indicative. The before/after gains of §1 compare a
  plan with a small displacement of itself under identical settings, so a bias common to
  both cancels; their sign agreement with the oracle's prediction (Spearman 0.43) and the
  p-values above do not rest on absolute levels.

### 4. Earlier runs (finite-difference gradients; raw files lost)

Before v3, two runs compared each model's **gradient** with Radiance's finite
differences. Their raw files were in a temporary directory that was emptied; only their
summaries remain, given here so that no run is hidden.

- **v1** (0.10 m steps, clear sky with sun, `-aa 0.1`; stopped by memory at 615 of
  896 runs, 25 complete cells): sign agreement oracle 0.30 [0.24, 0.37], analytic 0.39,
  dense before 0.45, dense after 0.32; cosine ~ 0 for all. The reference itself was not
  stable: two plans 3 % apart gave Radiance gradients with a median cosine of 0.37. Causes:
  the sensor count `int(w // 0.5)` jumps when a room changes by 0.10 m, the sun patch, and
  ambient-cache noise comparable to a 0.10 m effect; and the 0.15 m snap partly erases a
  0.10 m step.
- **v2** (0.25 m steps, CIE overcast, sensors frozen): sign agreement against total flux
  oracle 0.60 [0.42, 0.77], analytic 0.52, dense before 0.66, dense after 0.60; cosine
  ~ 0.10. Against mean illuminance the agreement fell to 0.15-0.20 because widening a
  room always lowered its mean illuminance (22/22 cases) while the oracle's score is
  extensive.

These led to v3: local gradients of Radiance are not resolvable at this scale, so v3
tests what the optimiser needs — the ranking of plans and the realised gain.

## Verdict for the paper

1. The legalizer's daylight objective produces a **real, small** improvement: +1.9 to
   +2.9 % of Radiance illuminance under an overcast sky, significant for every objective.
2. The oracle-trained surrogates **do not predict** which of two different plans is
   better lit (rho ~ 0 overcast, negative under sun). The surrogate is a local improvement
   direction, not a daylight predictor; the paper must not present it as one.
3. The negative sign under sun comes from the oracle's orientation term. Making it
   façade-aware (glazed façade normal against sun position) is the first correction to
   try; retraining the dense surrogate on Radiance labels is the second.
4. One site (Bern, 46.95° N, the `RadianceSettings` default), one two-room family for the optimisation, point
   in time skies only (no annual sDA/ASE, no Honeybee). Absolute levels carry the 43 %
   convergence gap above.
