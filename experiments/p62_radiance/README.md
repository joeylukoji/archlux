# 6.2 Radiance validation: scripts

Results and their reading: [`results/p62_radiance/README.md`](../../results/p62_radiance/README.md).

Research scripts, kept as run (they import each other from this directory). Only the
`measure` steps need the Radiance binaries (`oconv`, `rtrace`, `gensky` on `PATH`,
`RAYPATH` set); everything else is plain Python on the installed `archlux`.

| script | role |
|---|---|
| `gradient_doe.py` | plan families (`base_plan`, `sample_plan`) shared by every run |
| `candidates.py` | `TunedDense`: the `DenseSurrogate` fit as it was before `04061bb` ("dense before") |
| `fw_bench.py` | the `j4_reliability` Frank-Wolfe protocol (16 plans per seed), one objective per model |
| `gradient_v1.py`, `gradient_v2.py`, `gradient_analyze.py` | finite-difference gradient runs v1 and v2 (superseded, see the results README §4) |
| `ranking_optimisation.py` | v3: ranking of 200 plans, Frank-Wolfe before/after on 48 plans |
| `skies_reliability.py` | v4: 5 skies, 4 readings, fine-settings reliability; reads `../v3/plans.json` |
| `summary.py` | cross-run checks from the raw files only |

## Reproduce

```bash
R=results/p62_radiance
python experiments/p62_radiance/ranking_optimisation.py prepare $R/v3   # no Radiance, minutes
python experiments/p62_radiance/ranking_optimisation.py measure $R/v3   # Radiance, resumable
python experiments/p62_radiance/skies_reliability.py prepare $R/v4
python experiments/p62_radiance/skies_reliability.py measure $R/v4      # resumable
python experiments/p62_radiance/summary.py $R
(cd $R && sha256sum -c SHA256SUMS)
```

`measure` appends to `runs.jsonl` and skips the ids already there; `analyze` (called at
the end of `measure`, or alone) rewrites the tables from the raw files. Without
Radiance, `analyze` and `summary.py` still rebuild every table from the committed
`runs.jsonl`.

Run times on 16 logical cores (Windows 11): several hours per run; one fine-settings
trace of a small plan takes over 30 min, of a `generated` plan several hours. More than
about 14 concurrent `oconv`/`rtrace` made `oconv` fail silently; `ProcessPoolExecutor`
with `max_tasks_per_child` hangs on Windows, hence its absence.
