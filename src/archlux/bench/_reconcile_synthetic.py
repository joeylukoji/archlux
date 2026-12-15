"""Reconciliation of the synthetic benches B1 to B5.

Split from :mod:`archlux.bench.reconcile` (tech-debt D1); import from there.
"""

from __future__ import annotations

import statistics
from pathlib import Path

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


def _b1(root: Path) -> list[Claim]:
    """B1: synthetic validity, ``j2_validity_raw.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The reconciled numbers of this bench.
    """
    src = "j2_validity_raw.csv"
    rows = _rows(root / src)
    plain, tiled = _where(rows, pavage="False"), _where(rows, pavage="True")
    plans = set(_column(rows, "plan_id"))
    ok_plain = _flags(plain, "valid_after")
    gap = int((_column(plain, "status") == "GapNeedsTiling").sum())
    unit = f"case = plan x amplitude; {len(plans)} independent plans"
    by_plan = _cluster(list(ok_plain), list(_column(plain, "plan_id")))
    amplitudes = _column(plain, "amplitude_m")
    claims = [
        Claim(
            "B1",
            "number of corrected cases",
            "540 (text) / 270 (table 2)",
            f"{len(plain)} cases; {len(rows)} rows = {len(plain)} cases x 2 strategies",
            src,
            "rows with pavage=False (one per plan x amplitude)",
            unit,
            "article_wrong",
            "540 counts legalize calls, not cases: each of the 270 cases is corrected twice "
            "(legalize, tiling=True). Write '270 cases (90 plans x 3 amplitudes), each "
            "corrected by both strategies'.",
        ),
        Claim(
            "B1",
            "valid before correction",
            "0/540",
            _pct(_n(plain, "valid_before"), len(plain)),
            src,
            "valid_before over cases",
            unit,
            "article_wrong",
            "denominator is 270 cases, not 540",
        ),
        Claim(
            "B1",
            "legalize alone valid after",
            "45.2 % [39.4 ; 51.1]",
            f"{_pct(int(ok_plain.sum()), len(plain))} "
            f"Wilson {_wilson(int(ok_plain.sum()), len(plain))}; "
            f"cluster bootstrap by plan {by_plan}",
            src,
            "valid_after over pavage=False",
            unit,
            "consistent",
            "the Wilson interval treats the 3 amplitudes of a plan as independent",
        ),
        Claim(
            "B1",
            "tiling=True valid after",
            "100.0 % (270/270)",
            _pct(_n(tiled, "valid_after"), len(tiled)),
            src,
            "valid_after over pavage=True",
            unit,
            "consistent",
        ),
        Claim(
            "B1",
            "legalize failures diagnosed GapNeedsTiling",
            "148",
            f"{gap} of {len(plain) - int(ok_plain.sum())} failures",
            src,
            "status == GapNeedsTiling over pavage=False",
            unit,
            "consistent",
        ),
    ]
    for amplitude in sorted(set(amplitudes), key=float):
        sub = ok_plain[amplitudes == amplitude]
        printed = {"0.1": "46.7 %", "0.25": "47.8 %", "0.5": "41.1 %"}.get(amplitude, "-")
        claims.append(
            Claim(
                "B1",
                f"legalize alone, amplitude {amplitude} m",
                printed,
                _pct(int(sub.sum()), len(sub)),
                src,
                "valid_after, pavage=False, by amplitude",
                unit,
                "consistent",
            )
        )
    return claims


def _b2(root: Path) -> list[Claim]:
    """B2: orientation on one synthetic plan, ``j3_orientation.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The reconciled numbers of this bench.
    """
    src = "j3_orientation.csv"
    rows = _rows(root / src)
    free = [float(r["moved_from_l1_m"]) for r in rows if float(r["minimum_area_m2"]) == 0.0]
    regulated = [r for r in rows if float(r["minimum_area_m2"]) > 0.0]
    moved = [float(r["moved_from_l1_m"]) for r in regulated]
    smallest = min(float(r["smallest_room_m2"]) for r in regulated)
    unit = "1 plan x 8 azimuths: n = 1 independent plan (illustrative only)"
    return [
        Claim(
            "B2",
            "displacement range without A_min",
            "7.1 to 34.0 m",
            f"{min(free):.2f} to {max(free):.2f} m",
            src,
            "moved_from_l1_m, minimum_area=0",
            unit,
            "consistent",
        ),
        Claim(
            "B2",
            "median displacement without / with A_min",
            "17.3 m -> 10.8 m",
            f"{statistics.median(free):.2f} m -> {statistics.median(moved):.2f} m",
            src,
            "median of moved_from_l1_m",
            unit,
            "consistent",
        ),
        Claim(
            "B2",
            "smallest room with A_min = 12 m2",
            "above 12.0 m2",
            f"{smallest:.2f} m2",
            src,
            "min smallest_room_m2, minimum_area=12",
            unit,
            "consistent",
        ),
    ]


def _b3(root: Path) -> list[Claim]:
    """B3: gradient sign agreement, ``j4_gradient.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The reconciled numbers of this bench.
    """
    src = "j4_gradient.csv"
    rows = _rows(root / src)
    claims = []
    # The dense row changed with the 2026-11 training fix of ``DenseSurrogate.fit``
    # (was 1/4, values 0.68, 0.50, 1.00, 0.67); the article must print the new figure.
    printed = {"dense": "2/4 (0 and 180 deg)", "analytic_untrained": "1/4 (180 deg)"}
    for name in ("dense", "analytic_untrained"):
        sub = [r for r in rows if r["surrogate"] == name]
        signs = [float(r["sign_agreement"]) for r in sub]
        passed = sum(s >= 0.80 for s in signs)
        claims.append(
            Claim(
                "B3",
                f"azimuths reaching sign agreement 0.80 ({name})",
                printed[name],
                f"{passed}/{len(sub)}; values {', '.join(f'{s:.2f}' for s in signs)}",
                src,
                "sign_agreement >= 0.80",
                "20 perturbation points per azimuth, one plan family",
                "consistent",
                "20 points per azimuth: the 0.80 threshold is tested with a wide interval",
            )
        )
    mae = {r["surrogate"]: float(r["mae_test"]) for r in rows}
    ratio = mae["analytic_untrained"] / mae["dense"]
    claims.append(
        Claim(
            "B3",
            "MAE dense vs analytic, factor",
            "1.55 vs 37.29, factor 24",  # 1.19, factor 31 before the 2026-11 fix
            f"{mae['dense']:.2f} vs {mae['analytic_untrained']:.2f}, factor {ratio:.1f}",
            src,
            "mae_test",
            "80 test plans",
            "consistent",
        )
    )
    return claims


def _b4(root: Path) -> list[Claim]:
    """B4: conformal coverage over 20 draws, ``j5_coverage.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The reconciled numbers of this bench.
    """
    src = "j5_coverage.csv"
    rows = _rows(root / src)
    claims = []
    printed = {
        "exchangeable": ("89.8 % mean, 91.1 % median, 83.2-94.3, sd 3.2, 16/20 in band", 280),
        "selected": ("87.8 % mean, 88.8 % median, 78.8-95.0, sd 4.7, 10/20 in band", 80),
    }
    paired: dict[str, list[float]] = {}
    for regime, (text, n) in printed.items():
        cov = [float(r["coverage"]) for r in rows if r["regime"] == regime]
        paired[regime] = cov
        band = sum(0.86 <= c <= 0.94 for c in cov)
        ratio = statistics.mean(
            float(r["mean_width"]) / float(r["target_std"]) for r in rows if r["regime"] == regime
        )
        value = (
            f"{100 * statistics.mean(cov):.1f} % mean, {100 * statistics.median(cov):.1f} % "
            f"median, {100 * min(cov):.1f}-{100 * max(cov):.1f}, "
            f"sd {100 * statistics.stdev(cov):.1f}"
            f", {band}/{len(cov)} in band; width/sd(target) {ratio:.2f}"
        )
        claims.append(
            Claim(
                "B4",
                f"coverage, {regime}",
                text,
                value,
                src,
                "coverage per run",
                f"run (calibration draw): 20 runs; n = {n} plans per run, 220 calibration plans",
                "consistent",
                "a mean over 20 draws of synthetic two-room plans; not a guarantee for the "
                "selected regime (exchangeability broken by the optimizer)",
            )
        )
    p = scipy_stats.wilcoxon(paired["exchangeable"], paired["selected"]).pvalue
    claims.append(
        Claim(
            "B4",
            "paired Wilcoxon passive vs selected",
            "p = 0.09",
            f"p = {p:.3f}",
            src,
            "scipy.stats.wilcoxon over the 20 paired runs",
            "run, 20 pairs",
            "consistent",
            "a non-significant difference on 20 draws is not evidence of no effect",
        )
    )
    return claims


def _b5(root: Path) -> list[Claim]:
    """B5: active learning and IFC export, ``j6_active.csv`` and ``j6_ifc.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The reconciled numbers of this bench.
    """
    rows = _rows(root / "j6_active.csv")
    active = [float(r["width_active"]) for r in rows]
    rand = [float(r["width_random"]) for r in rows]
    wins = sum(a < b for a, b in zip(active, rand, strict=True))
    p = scipy_stats.wilcoxon(active, rand).pvalue
    ifc = _rows(root / "j6_ifc.csv")
    exported = sum(_true(r["exported"]) and r["validator_errors"] == "0" for r in ifc)
    return [
        Claim(
            "B5",
            "active vs random: favourable campaigns, medians, p",
            "16/30; 10.86 vs 10.37; p = 0.67",  # 11.77 vs 11.04, p = 0.53 before 2026-11
            f"{wins}/{len(rows)}; {statistics.median(active):.2f} vs "
            f"{statistics.median(rand):.2f}; p = {p:.2f}",
            "j6_active.csv",
            "width_active < width_random; Wilcoxon paired",
            "campaign (seed), 30 paired campaigns",
            "consistent",
        ),
        Claim(
            "B5",
            "IFC export without validator error",
            "90/90 [95.9 ; 100]",
            f"{exported}/{len(ifc)} {_wilson(exported, len(ifc))}",
            "j6_ifc.csv",
            "exported and validator_errors == 0",
            "synthetic plan, 90",
            "consistent",
        ),
    ]
