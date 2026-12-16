# 6.3: per-room surrogate with openings against trivial baselines

Preregistration: `docs/preregistration/6.3-surrogate-vs-baselines.md` (frozen). Target `sun_201803211200_mean` per room (an irradiance at one instant, not an sDA). Split by site, seed `derive(17, "6.3/split")`.

## Data

Swiss Dwellings v3.0.0, Zenodo record 7788422 (DOI 10.5281/zenodo.7788422), licence CC BY 4.0, file `swiss-dwellings-v3.0.0.zip`; its SHA-256 is in the manifest (`redistributable: false`). Not redistributed.

Apartments / sites / rooms: train 6930 / 214 / 50627, test 2117 / 48 / 12024 (preregistered: at least 11919 test rooms; shortfall 0).

## Test sites (95 % cluster bootstrap by site, 2,000 resamples unless stated)

| model | Spearman rho | MAE | R2 |
|---|--:|--:|--:|
| constant (train mean) | — | 0.552 [0.447; 0.727] | -0.003 [-0.016; -0.000] |
| floor area alone | +0.526 [+0.480; +0.575] | 0.512 [0.406; 0.688] | +0.010 [-0.018; +0.089] |
| analytic per room | +0.395 [+0.287; +0.497] | 0.552 [0.447; 0.727] | -0.003 [-0.016; -0.000] |
| perceptron with openings | +0.711 [+0.645; +0.766] | 0.393 [0.298; 0.547] | +0.229 [+0.180; +0.396] |
| ensemble | +0.763 [+0.724; +0.792] | 0.358 [0.263; 0.517] | +0.240 [+0.179; +0.469] |
| perceptron with openings - floor area alone | +0.186 [+0.107; +0.251] | -0.118 [-0.155; -0.079] | +0.219 [+0.147; +0.318] |
| ensemble - floor area alone | +0.237 [+0.169; +0.293] | -0.154 [-0.182; -0.126] | +0.230 [+0.161; +0.394] |

Ensemble sigma per room: median 0.183, 10th-90th percentiles 0.089-0.441; Spearman(sigma, |error|) = +0.352 (reported, not part of the criterion).

Nadeau-Bengio on 10 repeated site splits, rho(perceptron) - rho(area): gains -0.008, +0.174, +0.186, +0.066, +0.206, +0.125, +0.050, +0.159, +0.174, +0.132; t = +2.87, p = 0.0184 (two-sided).

## Verdict

Success criterion (rho(surrogate) > rho(area alone), disjoint 95 % cluster intervals): **met**. rho(perceptron with openings) = +0.711 [+0.645; +0.766], rho(floor area alone) = +0.526 [+0.480; +0.575].

## Deviations from the preregistration

- Rooms are read from Swiss Dwellings `geometries.csv` directly (`archlux.data.sd_rooms.load_sd_rooms`), not through the MSD join of B7b: the room population is larger and differs from B7b, so rho(area) need not equal 0.572.
- Each room is one rectangle centred on its straightened bounding box, with the box's aspect ratio and the polygon's exact area: floor area is exact, L-shapes are not.
- Each window is a full-width opening on its own long axis; sill and head heights are the `Opening` defaults (1.00 m, 2.15 m): Swiss Dwellings heights are not read.
- The loader reads every apartment, then the site split is capped by whole sites to the preregistered test count and the B7b proportions (`cap_splits`); the outcome rule is the preregistered one, the order of reading is not streamed.
- The analytic baseline is the frozen `SplitFluxOracle` per room, affinely rescaled on the train rooms, as the analytic surrogate was in B7b.
- The calibration sites are drawn and capped but not used: this preregistration has no conformal step. Hyperparameters are the library defaults, fixed before the run.
