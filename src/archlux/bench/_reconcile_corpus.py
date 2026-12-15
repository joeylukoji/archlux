"""Reconciliation of the corpus benches B6 to B9 and of the synthesis.

Split from :mod:`archlux.bench.reconcile` (tech-debt D1); import from there.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from pathlib import Path

import numpy as np
from scipy import stats as scipy_stats

from archlux.bench._reconcile_base import (  # split, re-exported
    SEED as SEED,
    Claim as Claim,
    Verdict as Verdict,
    _cluster as _cluster,
    _column as _column,
    _flags as _flags,
    _n as _n,
    _pct as _pct,
    _rows as _rows,
    _true as _true,
    _where as _where,
    _wilson as _wilson,
)
from archlux.bench._reconcile_synthetic import (  # split, re-exported
    _b1 as _b1,
    _b2 as _b2,
    _b3 as _b3,
    _b4 as _b4,
    _b5 as _b5,
)


def _b6_idempotence(root: Path) -> list[Claim]:
    """B6, idempotence part: ``j7_msd_idempotence.md`` (no raw rows).

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The reconciled numbers of this bench.
    """
    src = "j7_msd_idempotence.md"
    text = (root / src).read_text(encoding="utf-8")
    read = re.search(r"lus (\d+), retenus (\d+)", text)
    before = re.search(r"valid before legalize: (\d+)/(\d+)", text)
    after = re.search(r"valid after legalize: (\d+)/(\d+)", text)
    n_read, n_kept = (int(read.group(1)), int(read.group(2))) if read else (0, 0)
    unit = "dwelling, 400 (MSD corpus not redistributed)"
    return [
        Claim(
            "B6",
            "dwellings read / kept",
            "1 247 read, 400 kept (32.1 %)",
            f"{n_read} read, {n_kept} kept ({100 * n_kept / max(n_read, 1):.1f} %)",
            src,
            "LoadStatistics summary line",
            unit,
            "ambiguous",
            "load_msd(limit=400) stops at the 400th kept dwelling: 1 247 is the number read "
            "until then, not the size of the corpus, and 32.1 % is not a corpus-wide "
            "retention rate (the loader documents 22 % on the full corpus). No raw rows: "
            "the summary is all that is published.",
        ),
        Claim(
            "B6",
            "valid before / after legalize (idempotence)",
            "398/400 before, 400/400 after",
            f"{before.group(1) if before else '?'}/{before.group(2) if before else '?'} before, "
            f"{after.group(1) if after else '?'}/{after.group(2) if after else '?'} after",
            src,
            "summary lines",
            unit,
            "ambiguous",
            "idempotence is tested on the 398 valid plans; the 2 invalid ones were repaired, "
            "which is not idempotence. Summary file only (cannot_verify against raw rows).",
        ),
    ]


def _b6_cases(root: Path) -> dict[tuple[str, str, str], dict[str, dict[str, str]]]:
    """Group the B6 repair rows by (dwelling, fault, amplitude), then by strategy.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    dict
        ``{(plan_id, fault, amplitude): {"False": row, "True": row}}``.
    """
    cases: dict[tuple[str, str, str], dict[str, dict[str, str]]] = {}
    for r in _rows(root / "j7_repair_raw.csv"):
        cases.setdefault((r["plan_id"], r["fault"], r["amplitude_m"]), {})[r["pavage"]] = r
    return cases


def _b6_repair(root: Path) -> list[Claim]:
    """B6, repair part: ``j7_repair_raw.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The reconciled numbers of this bench.
    """
    src = "j7_repair_raw.csv"
    cases = _b6_cases(root)
    keys = sorted(cases)
    dwellings = [k[0] for k in keys]
    plain = _flags([cases[k]["False"] for k in keys], "valid_after")
    tiled_rows = [cases[k]["True"] for k in keys]
    tiled = _flags(tiled_rows, "valid_after")
    status = _column(tiled_rows, "status")
    fallback = tiled | ((status != "ok") & plain)
    strict = tiled | ((status == "trame") & plain)
    n, n_dw = len(keys), len(set(dwellings))
    b, c = int((tiled & ~plain).sum()), int((plain & ~tiled).sum())
    p_mcnemar = scipy_stats.binomtest(c, b + c).pvalue
    unit = f"corruption, clustered in {n_dw} dwellings (16 corruptions per dwelling)"
    expected = n_dw * 4 * 4
    return [
        Claim(
            "B6",
            "number of corruptions",
            "4 796 (300 dwellings, 4 families x 4 amplitudes)",
            f"{n} = {n_dw} x 4 x 4 - {expected - n} (corruption not applicable)",
            src,
            "distinct (plan_id, fault, amplitude)",
            unit,
            "consistent",
            "the 300 repair dwellings are the first 300 of the 400 kept for idempotence "
            "(same loader, same order), not 300 other dwellings; table 1's '400 + 4 796' "
            "should read '400 dwellings (idempotence); 4 796 corruptions of 300 of them'",
        ),
        Claim(
            "B6",
            "legalize / tiling / fallback valid after",
            "35.9 % / 93.0 % / 93.9 % [93.2 ; 94.5]",
            f"{100 * sum(plain) / n:.1f} % / {100 * sum(tiled) / n:.1f} % / "
            f"{100 * sum(fallback) / n:.1f} % Wilson {_wilson(sum(fallback), n)}; "
            f"cluster bootstrap by dwelling {_cluster(fallback, dwellings)}",
            src,
            "fallback = tiling valid, else legalize when tiling refuses for any reason",
            unit,
            "consistent",
            "fallback only on an unrecoverable grid (status 'trame'): "
            f"{100 * sum(strict) / n:.1f} %. "
            "The Wilson interval treats the 4 796 corruptions as independent; the "
            "dwelling-cluster bootstrap is the honest one.",
        ),
        Claim(
            "B6",
            "McNemar tiling vs legalize",
            "b = 2 779, c = 43, p < 1e-300",
            f"b = {b}, c = {c}, p {'< 1e-300' if p_mcnemar < 1e-300 else f'= {p_mcnemar:.1e}'}",
            src,
            "exact binomial on discordant pairs",
            unit,
            "ambiguous",
            "McNemar assumes independent pairs; the 16 corruptions of a dwelling are not. "
            "The direction is not in doubt, the p-value's magnitude is overstated.",
        ),
    ]


def _b8_rows(root: Path) -> list[dict[str, str]]:
    """Pool the three HouseDiffusion runs, each row tagged with its file label.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of dict
        Raw rows plus a ``label`` key (the ``graph`` column is not the file label).
    """
    return [
        {**r, "label": label}
        for label in ("etoile", "plausible", "divers")
        for r in _rows(root / f"j8_{label}_raw.csv")
    ]


def _b8(root: Path) -> list[Claim]:
    """B8: HouseDiffusion plans, ``j8_*_raw.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The reconciled numbers of this bench.
    """
    src = "j8_{etoile,plausible,divers}_raw.csv"
    rows = _b8_rows(root)
    nominal = _where(rows, min_width="0.50")
    at = {b: _where(nominal, mode="pavage", budget=b) for b in ("0", "4", "8", "16")}
    base = _where(nominal, mode="base")
    final = at["16"]
    ok = _n(final, "valid_after")
    status = Counter(_column(final, "status").tolist())
    star, plausible = _where(final, label="etoile"), _where(final, label="plausible")
    paired = set(zip(_column(star, "plan_id"), _column(star, "program"), strict=True)) & set(
        zip(_column(plausible, "plan_id"), _column(plausible, "program"), strict=True)
    )
    unit = (
        f"generated plan, {len(final)}; etoile and plausible share {len(paired)} "
        "(plan_id, program) pairs: the same programs under two conditionings, so the "
        "two sets are paired, not independent"
    )
    rates = ", ".join(f"B={b}: {100 * _n(at[b], 'valid_after') / len(at[b]):.1f} %" for b in at)
    return [
        Claim(
            "B8",
            "plans, valid before",
            "740, 0 valid",
            f"{len(final)}, {_n(final, 'valid_before')} valid",
            src,
            "rows at B=16",
            unit,
            "consistent",
        ),
        Claim(
            "B8",
            "repaired at B=16 (tiling)",
            "19.6 % [16.9 ; 22.6]",
            f"{_pct(ok, len(final))} Wilson {_wilson(ok, len(final))}",
            src,
            "valid_after, mode=pavage, budget=16, min_width=0.50",
            unit,
            "consistent",
            f"failure reasons at B=16: {dict(status)} ('trame' = grid refused with the "
            "faulty cells named; 'infaisable' = Farkas certificate). Pooled rates for "
            f"table 5's empty 'Ensemble' cells: {rates}.",
        ),
        Claim(
            "B8",
            "legalize alone repaired",
            "0 %",
            _pct(_n(base, "valid_after"), len(base)),
            src,
            "valid_after, mode=base",
            unit,
            "consistent",
        ),
        Claim(
            "B8",
            "grids refused at B=0",
            "99 %",
            _pct(sum(r["status"] == "trame" for r in at["0"]), len(at["0"])),
            src,
            "status == trame, budget=0",
            unit,
            "consistent",
        ),
    ]


def _b9_rows(root: Path) -> list[tuple[str, float, float, float, float]]:
    """Parse the variant tables of ``orientation/hd*.md``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of tuple
        ``(plan, azimuth, gain %, displacement m, smallest side m)`` per variant.
    """
    pattern = re.compile(
        r"\| (\d+)° \| [\d.]+ \| [\d.]+ \| \+?(-?[\d.]+) % \| ([\d.]+) m \| ([\d.]+) m"
    )
    out: list[tuple[str, float, float, float, float]] = []
    for path in sorted((root / "orientation").glob("hd*.md")):
        for line in path.read_text(encoding="utf-8").splitlines():
            m = pattern.match(line)
            if m:
                azimuth, gain, displacement, side = (float(g) for g in m.groups())
                out.append((path.stem, azimuth, gain, displacement, side))
    return out


def _b9(root: Path) -> list[Claim]:
    """B9: Frank-Wolfe variants by azimuth, ``orientation/hd*.md``; timing has no file.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The reconciled numbers of this bench.
    """
    src = "orientation/hd*.md"
    rows = _b9_rows(root)
    plans = sorted({r[0] for r in rows})
    gains = [r[2] for r in rows]
    q1, q3 = np.quantile(gains, [0.25, 0.75])
    grid = np.array([[r[2] for r in rows if r[0] == p] for p in plans])
    friedman = scipy_stats.friedmanchisquare(*grid.T)
    unit = f"variant = plan x azimuth; {len(plans)} independent plans"
    return [
        Claim(
            "B9",
            "variants",
            "48 (6 plans x 8 azimuths)",
            f"{len(rows)} ({len(plans)} plans)",
            src,
            "table rows",
            unit,
            "consistent",
            "no CSV: the per-variant rows exist only as Markdown tables",
        ),
        Claim(
            "B9",
            "median surrogate gain (IQR; range)",
            "17.2 % (10.7-25.9; 1.0-75.1)",
            f"{statistics.median(gains):.1f} % ({q1:.1f}-{q3:.1f}; "
            f"{min(gains):.1f}-{max(gains):.1f})",
            src,
            "gain column",
            unit,
            "consistent",
            "a gain of the frozen surrogate, not of simulated daylight",
        ),
        Claim(
            "B9",
            "variants saturating the 3.0 m radius / at the 0.50 m floor",
            "36/48 ; 20/48",
            f"{sum(r[3] >= 2.995 for r in rows)}/{len(rows)} ; "
            f"{sum(r[4] <= 0.505 for r in rows)}/{len(rows)}",
            src,
            "displacement >= 3.00 m; smallest side <= 0.50 m",
            unit,
            "consistent",
        ),
        Claim(
            "B9",
            "Friedman, gain vs azimuth",
            "chi2 = 16.5, p = 0.02",
            f"chi2 = {friedman.statistic:.1f}, p = {friedman.pvalue:.3f}",
            src,
            "repeated measures, plans x azimuths",
            unit,
            "consistent",
            "6 plans; not significant after Bonferroni over the paper's 7 tests",
        ),
        Claim(
            "B9",
            "timing: 160 runs (20 plans x 8 azimuths), 160/160 valid",
            "3.8 / 5.6 / 9.9 ms medians",
            "no raw file",
            "(none)",
            "-",
            "run = plan x azimuth, 20 plans (a different plan set from the 6 above)",
            "cannot_verify",
            "no timing rows are published in results/; the 20 plans are not the 6 of the "
            "variant table. Publish the raw timing CSV or drop the table.",
        ),
    ]


def _b7(root: Path) -> list[Claim]:
    """B7: Swiss Dwellings, summary files only.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The reconciled numbers of this bench.
    """
    text = (root / "j7_sd_labels.md").read_text(encoding="utf-8")
    split = re.search(r"train (\d+) / calibration (\d+) / test (\d+)", text)
    total = sum(int(g) for g in split.groups()) if split else 0
    return [
        Claim(
            "B7",
            "dwellings; train / calibration / test",
            "2 000; 1 205 / 426 / 369",
            f"{total}; {'/'.join(split.groups()) if split else '?'}",
            "j7_sd_labels.md",
            "summary line",
            "dwelling, split by site (133 / 44 / 45 sites)",
            "cannot_verify",
            "matches the summary; no raw prediction rows are published (Swiss Dwellings "
            "not redistributed), so the R2 / MAE / coverage values cannot be recomputed",
        ),
        Claim(
            "B7",
            "within-dwelling share of variance",
            "92.3 % (1 - 7.7 %)",
            "1 - 0.077 = 92.3 %",
            "j7_variance.md",
            "1 - R2(apartment identity)",
            "room, 367 466 rooms in 44 888 dwellings",
            "cannot_verify",
            "summary file only; the 'variance reduced thirteen-fold' is 1/0.077 = 13",
        ),
    ]


def _synthesis(root: Path) -> list[Claim]:
    """Synthesis paragraph: the pooled 'never failed' count.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The reconciled numbers of this bench.
    """
    return [
        Claim(
            "synthesis",
            "variants certified valid",
            "208 (48 variants + 160 timed runs)",
            "48 variants verifiable; 160 runs not published",
            "orientation/hd*.md",
            "48 + 160",
            "mixes two plan sets (6 and 20 plans) and two units (variant, run)",
            "article_wrong",
            "do not add the two counts: report '48/48 variants of 6 plans' and, if the "
            "timing rows are published, '160/160 runs of 20 plans' separately",
        ),
        Claim(
            "synthesis",
            "synthetic plans corrected with tiling",
            "270 plans",
            "270 cases of 90 plans",
            "j2_validity_raw.csv",
            "pavage=True rows",
            "case, 90 independent plans",
            "article_wrong",
            "270 cases, not 270 plans",
        ),
    ]
