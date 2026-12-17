"""Reconciliation of the phase-6 numbers (PLAN.md 6.1 to 6.6, Graph2Plan).

Split from :mod:`archlux.bench.reconcile`; import from there. The printed value of each
claim is the one of the frozen result summary (``results/p6*.md``, the lab's
``graph2plan.md``) and of ``paper/OUTLINE.fr.md``; it is recomputed here from the raw
rows only. The verdict compares the two texts (:func:`archlux.bench._reconcile_base._agree`).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from scipy import stats as scipy_stats

from archlux.bench._reconcile_base import Claim, _claim, _pct, _rows, _true, _where, _wilson
from archlux.bench.stats import tost

P61 = "p61_per_room_raw.csv"
P63 = "p63_baselines_raw.csv"
P64 = "p64_selection_raw.csv"
P65 = "p65_repair_baselines_raw.csv"
P66 = "p66_active_raw.csv"
P62 = Path("p62_radiance")
"""6.2's Radiance tables, relative to ``results/``: ``v3/optimisation.csv``, ``v4/readings.csv``."""
P62_SKIES = ("overcast", "mar21_10h", "mar21_14h", "jun21_12h", "dec21_12h")
"""v4's skies, in the order the paper prints them."""
G2P = Path("lab") / "archlux_by_models" / "results" / "graph2plan_raw.csv"
"""Graph2Plan's raw rows, relative to the repository root (``results/``'s parent)."""


def _mcnemar(plan: Sequence[bool], arm: Sequence[bool]) -> tuple[int, int, float]:
    """Discordant pairs and exact two-sided McNemar p.

    Parameters
    ----------
    plan, arm : Sequence[bool]
        Paired outcomes.

    Returns
    -------
    tuple
        ``(b, c, p)``: ``b`` true under ``plan`` only, ``c`` under ``arm`` only.
    """
    b = sum(p and not a for p, a in zip(plan, arm, strict=True))
    c = sum(a and not p for p, a in zip(plan, arm, strict=True))
    p = float(scipy_stats.binomtest(b, b + c).pvalue) if b + c else 1.0
    return b, c, p


_P61_PRINTED = {
    "area_mean": "59.4 % -> 59.4 %, b = 0, c = 0",
    "soft_min": "59.4 % -> 14.4 %, b = 157, c = 13, Holm p = 4.34e-32",
    "share_above": "59.4 % -> 41.9 %, b = 99, c = 43, Holm p = 5.92e-06",
}


def _p61(root: Path) -> list[Claim]:
    """6.1: variants with a room at ``min_width``, per scalarisation, ``p61_per_room_raw.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        One claim per scalarisation, against the plan-level arm.
    """
    by_arm: dict[str, dict[tuple[str, str], bool]] = defaultdict(dict)
    for row in _rows(root / P61):
        by_arm[row["arm"]][row["plan"], row["azimuth"]] = _true(row["saturated"])
    keys = sorted(by_arm["plan"])
    plan = [by_arm["plan"][k] for k in keys]
    tests = {arm: _mcnemar(plan, [by_arm[arm][k] for k in keys]) for arm in _P61_PRINTED}
    order = sorted(tests, key=lambda arm: tests[arm][2])
    holm, running = {}, 0.0
    for rank, arm in enumerate(order):
        running = max(running, min(1.0, (len(order) - rank) * tests[arm][2]))
        holm[arm] = running
    claims = []
    for arm, printed in _P61_PRINTED.items():
        b, c, _ = tests[arm]
        saturated = sum(by_arm[arm][k] for k in keys)
        text = f"{_pct(sum(plan), len(plan))} -> {_pct(saturated, len(keys))}, b = {b}, c = {c}"
        if b + c:
            text += f", Holm p = {holm[arm]:.3g}"
        claims.append(
            _claim(
                "6.1",
                f"variants with a room at min_width, {arm}",
                printed,
                text,
                source=P61,
                formula="saturated per (plan, azimuth), plan arm vs this arm; exact McNemar, Holm",
                unit="variant = plan x azimuth; 40 independent plans",
                note="closed-form surrogates on both sides: not a daylight measurement",
            )
        )
    return claims


def _draws(rows: Sequence[dict[str, str]], procedure: str) -> tuple[list[float], list[float]]:
    """Per-draw coverage and mean width over the target's standard deviation.

    Parameters
    ----------
    rows : Sequence[dict[str, str]]
        Rows of ``p64_selection_raw.csv``.
    procedure : str
        Procedure to keep.

    Returns
    -------
    tuple of list of float
        ``(coverage, width_over_sd)``, one value per draw.
    """
    groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        if row["procedure"] == procedure:
            groups[row["repetition"]].append(row)
    coverage, ratio = [], []
    for draw in groups.values():
        coverage.append(float(np.mean([_true(r["covered"]) for r in draw])))
        width = np.mean([float(r["upper"]) - float(r["lower"]) for r in draw])
        ratio.append(float(width / np.std([float(r["truth"]) for r in draw], ddof=1)))
    return coverage, ratio


def _t_interval(values: Sequence[float], scale: float = 1.0, unit: str = "") -> str:
    """Mean and Student 95 % interval over draws, ``m<unit> [low ; high]``.

    Parameters
    ----------
    values : Sequence[float]
        One value per draw.
    scale : float, optional
        Multiplier (100 for percent).
    unit : str, optional
        Suffix of the mean (``" %"``).

    Returns
    -------
    str
        The formatted interval.
    """
    mean = float(np.mean(values))
    half = float(scipy_stats.t.ppf(0.975, len(values) - 1) * np.std(values, ddof=1))
    half /= float(np.sqrt(len(values)))
    low, high = scale * (mean - half), scale * (mean + half)
    return f"{scale * mean:.1f}{unit} [{low:.1f} ; {high:.1f}]"


_P63_MODELS = ("perceptron with openings", "ensemble", "floor area alone", "analytic per room")


def _p63(root: Path) -> list[Claim]:
    """6.3: per-room Spearman rho on the test sites, ``p63_baselines_raw.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        Rho of the two models and two baselines, with the test sample's size.
    """
    rows = _rows(root / P63)
    rho = []
    for model in _P63_MODELS:
        kept = [r for r in rows if r["model"] == model]
        target = [float(r["target"]) for r in kept]
        rho.append(scipy_stats.spearmanr(target, [float(r["prediction"]) for r in kept]))
    kept = [r for r in rows if r["model"] == _P63_MODELS[0]]
    text = " / ".join(f"{float(r.statistic):+.3f}" for r in rho)
    text += f" ({len(kept)} rooms, {len({r['site'] for r in kept})} sites)"
    return [
        _claim(
            "6.3",
            "Spearman rho: perceptron / ensemble / floor area / analytic",
            "+0.711 / +0.763 / +0.526 / +0.395",
            text,
            source=P63,
            formula="scipy.stats.spearmanr(target, prediction) per model on the test rooms",
            unit="room, clustered in 48 held-out Swiss Dwellings sites",
            note="target sun_201803211200_mean, one instant's irradiance, not an sDA; the "
            "cluster intervals (2,000 site resamples) are in p63_baselines.md",
        )
    ]


_P64_PRINTED = {
    ("exchangeable", "passive"): "88.9 % [86.5 ; 91.3]",
    ("descriptive", "passive_on_selected"): "72.3 %",
    ("selected", "selection_adjusted"): "91.2 % [88.9 ; 93.5]; width / sd 1.60",
}


def _p64(root: Path) -> list[Claim]:
    """6.4: mean coverage over 24 draws per procedure, ``p64_selection_raw.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        One claim per reported procedure.
    """
    rows = _rows(root / P64)
    claims = []
    for (regime, procedure), printed in _P64_PRINTED.items():
        coverage, ratio = _draws(rows, procedure)
        text = (
            f"{_t_interval(coverage, 100.0, ' %')} over {len(coverage)} draws; "
            f"width / sd {float(np.mean(ratio)):.2f}"
        )
        claims.append(
            _claim(
                "6.4",
                f"coverage, {regime} ({procedure})",
                printed,
                text,
                source=P64,
                formula="share covered per draw; Student interval over draws",
                unit="draw (calibration split): 24 draws of 400 plans x 4 azimuths",
                note="oracle SplitFluxOracle, not a measured daylight; the selected regime "
                "holds only for plans kept by the randomized rule",
            )
        )
    return claims


def _p66(root: Path) -> list[Claim]:
    """6.6: active against random acquisition, ``p66_active_raw.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The effect and its two tests.
    """
    rows = _rows(root / P66)
    rand = [float(r["width_random"]) for r in rows]
    act = [float(r["width_active"]) for r in rows]
    gains = np.asarray(rand) - np.asarray(act)
    wilcoxon_p = float(scipy_stats.wilcoxon(gains).pvalue)
    _, tost_p = tost(rand, act, delta=0.528)
    text = (
        f"{float(gains.mean()):+.3f}; active narrower {int((gains > 0).sum())}/{len(rows)}; "
        f"Wilcoxon p = {wilcoxon_p:.2f}; TOST p = {tost_p:.4f}"
    )
    return [
        _claim(
            "6.6",
            "mean width difference, random - active",
            "+0.026; active narrower 464/959; Wilcoxon p = 0.80; TOST p = 0.0006",
            text,
            source=P66,
            formula="paired differences; scipy Wilcoxon; TOST margin 0.528",
            unit="campaign (seed), 959 paired campaigns",
            note="the bootstrap interval [-0.275 ; +0.327] needs its 9999 resamples and is "
            "not recomputed here",
        )
    ]


def _within_family_rho(rows: Sequence[dict[str, str]], col: str, target: str) -> float:
    """Spearman rho of ``col`` with ``target`` inside each geometry family, averaged.

    Parameters
    ----------
    rows : sequence of dict
        Rows of ``v4/readings.csv`` (or aggregates with the same columns).
    col, target : str
        Columns to rank.

    Returns
    -------
    float
        Mean of the per-family rho.
    """
    families: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        families[row["geometry"]].append(row)
    rhos = [
        scipy_stats.spearmanr([float(r[col]) for r in g], [float(r[target]) for r in g]).statistic
        for g in families.values()
    ]
    return float(np.mean(rhos))


def _p62_optimisation(root: Path) -> list[Claim]:
    """6.2: Frank-Wolfe gain measured by Radiance, ``p62_radiance/v3/optimisation.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        The gain per objective, and the paired differences.
    """
    source = P62 / "v3" / "optimisation.csv"
    gains: dict[str, dict[tuple[str, str], float]] = defaultdict(dict)
    for row in _rows(root / source):
        gains[row["model"]][(row["seed"], row["k"])] = float(row["gain_total"])
    order = ("oracle", "old", "analytic", "new")
    means = " / ".join(f"{np.mean(list(gains[m].values())):+.2f}" for m in order)
    worst = max(float(scipy_stats.wilcoxon(list(gains[m].values())).pvalue) for m in order)

    def paired(a: str, b: str) -> np.ndarray:
        return np.array([gains[a][key] - gains[b][key] for key in gains[a]])

    diffs = " / ".join(f"{paired('oracle', m).mean():+.2f}" for m in ("old", "new", "analytic"))
    old_new = paired("old", "new")
    paired_text = (
        f"{diffs}; dense before - after {old_new.mean():+.2f}, "
        f"p = {float(scipy_stats.wilcoxon(old_new).pvalue):.2f}"
    )
    unit = f"plan, {len(gains['oracle'])} plans x 4 objectives"
    return [
        _claim(
            "6.2",
            "Radiance gain of Frank-Wolfe, % (oracle / dense before / analytic / dense after)",
            "+2.93 / +2.05 / +2.02 / +1.89; largest Wilcoxon p = 9e-07",
            f"{means}; largest Wilcoxon p = {worst:.1g}",
            formula="mean of the total-flux gain per objective; scipy Wilcoxon against 0",
            source=source.as_posix(),
            unit=unit,
        ),
        _claim(
            "6.2",
            "paired Radiance gain, oracle - dense before / dense after / analytic",
            "+0.88 / +1.04 / +0.91; dense before - after +0.16, p = 0.94",
            paired_text,
            formula="paired differences on the same plan; scipy Wilcoxon",
            source=source.as_posix(),
            unit=unit,
        ),
    ]


def _seasonal(rows: Sequence[dict[str, str]]) -> list[dict[str, str]]:
    """One row per plan, its lit fraction averaged over the four clear skies.

    Parameters
    ----------
    rows : sequence of dict
        Rows of ``v4/readings.csv``.

    Returns
    -------
    list of dict
        The first clear-sky row of each plan read under every clear sky, with
        ``lit_fraction`` replaced by the mean over those skies.
    """
    clear: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        if row["sky"] in P62_SKIES[1:]:
            clear[row["base"]].append(row)
    return [
        {**g[0], "lit_fraction": str(np.mean([float(r["lit_fraction"]) for r in g]))}
        for g in clear.values()
        if len(g) == len(P62_SKIES) - 1
    ]


def _convergence(rows: Sequence[dict[str, str]]) -> str:
    """Default against fine Radiance settings, overcast: plans, rho and median gap.

    Parameters
    ----------
    rows : sequence of dict
        Rows of ``v4/readings.csv``.

    Returns
    -------
    str
        ``n; rho; gap %`` on the plans run with both settings.
    """
    fine = {r["base"]: r for r in rows if r["sky"] == "overcast_fine"}
    default = {r["base"]: r for r in rows if r["sky"] == "overcast" and r["base"] in fine}
    plans = sorted(fine)
    usual = np.array([float(default[p]["mean"]) for p in plans])
    finer = np.array([float(fine[p]["mean"]) for p in plans])
    gap = float(np.median(np.abs(usual - finer) / np.abs(finer)))
    rho = float(scipy_stats.spearmanr(usual, finer).statistic)
    return f"{len(plans)}; {rho:.2f}; {100 * gap:.0f} %"


def _p62_ranking(root: Path) -> list[Claim]:
    """6.2: ranking under five skies and reference convergence, ``v4/readings.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        Rho per sky, the seasonal lit-fraction rho, and the fine-settings check.
    """
    source = P62 / "v4" / "readings.csv"
    rows = _rows(root / source)
    oracle = "pred_oracle_split_flux"
    per_sky = " / ".join(
        f"{_within_family_rho([r for r in rows if r['sky'] == sky], oracle, 'mean'):+.2f}"
        for sky in P62_SKIES
    )
    seasonal = _seasonal(rows)
    convergence = _convergence(rows)
    unit = "plan, 15 per family, ranked within its family"
    return [
        _claim(
            "6.2",
            "Spearman rho, oracle vs Radiance mean lux (overcast / Mar 10:00 / Mar 14:00 / "
            "Jun 12:00 / Dec 12:00)",
            "+0.18 / -0.13 / -0.52 / -0.40 / -0.40",
            per_sky,
            source=source.as_posix(),
            formula="scipy Spearman within each geometry family, averaged over families",
            unit=unit,
        ),
        _claim(
            "6.2",
            "Spearman rho, oracle vs lit fraction averaged over the four clear skies",
            "-0.36",
            f"{_within_family_rho(seasonal, oracle, 'lit_fraction'):+.2f}",
            source=source.as_posix(),
            formula="area share >= 300 lux per trace, averaged per plan over the four sun skies",
            unit=unit,
        ),
        _claim(
            "6.2",
            "reference convergence, fine vs default settings (plans; Spearman; median gap)",
            "15; 0.41; 43 %",
            convergence,
            source=source.as_posix(),
            formula="mean lux of the same plan, overcast, default vs finer -aa/-ad/-as/-ar/snap",
            unit="plan, 15 plans of three families",
            note="the finer run also snaps the geometry at 0.05 m: the gap mixes sampling "
            "and geometry",
        ),
    ]


def _valid(rows: Sequence[dict[str, str]], **equal: str) -> str:
    """``k/n`` of valid rows among those matching ``equal``.

    Parameters
    ----------
    rows : Sequence[dict[str, str]]
        Rows of ``p65_repair_baselines_raw.csv``.
    **equal : str
        Column values to keep.

    Returns
    -------
    str
        ``valid/total``.
    """
    kept = _where(rows, **equal)
    return f"{sum(_true(r['valid']) for r in kept)}/{len(kept)}"


def _order_cost(rows: Sequence[dict[str, str]]) -> str:
    """Paired L1 cost of archlux's fixed order against the MILP, guillotine main.

    Parameters
    ----------
    rows : Sequence[dict[str, str]]
        Rows of ``p65_repair_baselines_raw.csv``.

    Returns
    -------
    str
        Mean difference, relative cost and cases within 1 mm, on cases both repair.
    """
    by: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    for r in rows:
        if (r["set"], r["config"]) == ("guillotine", "main") and _true(r["valid"]):
            by[r["case"]][r["method"]] = r
    pairs = [
        (float(m["archlux"]["l1_m"]), float(m["milp"]["l1_m"]))
        for m in by.values()
        if {"archlux", "milp"} <= m.keys()
    ]
    ours, milp = np.array(pairs).T
    near = int((ours - milp <= 1e-3).sum())
    relative = 100 * (ours.mean() - milp.mean()) / milp.mean()
    return (
        f"{float((ours - milp).mean()):+.3f} m ({relative:+.1f} %) on {len(pairs)} cases; "
        f"archlux within 1 mm of the MILP on {near}/{len(pairs)}"
    )


def _p65(root: Path) -> list[Claim]:
    """6.5: repair baselines and ablations, ``p65_repair_baselines_raw.csv``.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        Validity per method, cost of the fixed order, the tiling ablation.
    """
    rows = _rows(root / P65)
    guillotine = " / ".join(
        _valid(rows, set="guillotine", config="main", method=m)
        for m in ("archlux", "grid_snap", "milp")
    )
    tiling = " / ".join(
        _valid(rows, set=s, config="no_tiling", method="archlux")
        for s in ("two_by_two", "guillotine")
    )
    unit = "case = synthetic plan; 90 2 x 2 plans, 40 guillotine plans"
    return [
        _claim(
            "6.5",
            "valid repairs, guillotine (archlux / grid / MILP)",
            "39/40 ; 27/40 ; 40/40",
            guillotine,
            formula="valid (exact proof and validator) over config=main",
            source=P65,
            unit=unit,
        ),
        _claim(
            "6.5",
            "cost of the fixed relative order, guillotine",
            "+0.200 m (+6.7 %), within 1 mm on 29/39",
            _order_cost(rows),
            formula="paired l1_m archlux - milp on cases both repair",
            note="the MILP is optimal on its 0.10 m grid only, and 10/40 runs hit the "
            "time limit: the cost is a lower bound on the price of the fixed order",
            source=P65,
            unit=unit,
        ),
        _claim(
            "6.5",
            "valid without tiling, 2 x 2 / guillotine",
            "37/90 ; 0/40",
            tiling,
            formula="valid over config=no_tiling, method=archlux",
            source=P65,
            unit=unit,
        ),
    ]


def _graph2plan(root: Path) -> list[Claim]:
    """Graph2Plan, milestone-8 protocol on 320 raw outputs (lab, ``graph2plan_raw.csv``).

    Parameters
    ----------
    root : Path
        The ``results/`` directory; the lab file is read from its parent.

    Returns
    -------
    list of Claim
        Validity before, repair at budget 16, and the summary-only arbitrated count.
    """
    src = G2P.as_posix()
    rows = _rows(root.parent / G2P)
    base = [r for r in rows if r["mode"] == "base"]
    best = [r for r in rows if (r["mode"], r["budget"], r["min_width"]) == ("pavage", "16", "0.50")]
    repaired = sum(_true(r["valid_after"]) for r in best)
    unit = "generated plan, 320 (first RPLAN test items of Graph2Plan's split)"
    note = "Graph2Plan's input carries coarse positions and areas of the real plan"
    return [
        _claim(
            "Graph2Plan",
            "valid before correction",
            "0/320",
            _pct(sum(_true(r["valid_before"]) for r in base), len(base)),
            source=src,
            formula="valid_before over mode=base",
            unit=unit,
        ),
        _claim(
            "Graph2Plan",
            "repaired at B=16 (tiling)",
            "32.8 % [27.9 ; 38.1]",
            f"{_pct(repaired, len(best))} Wilson {_wilson(repaired, len(best))}",
            source=src,
            formula="valid_after over mode=pavage, budget 16, min_width 0.50",
            unit=unit,
            note=note,
        ),
        _claim(
            "Graph2Plan",
            "certified / every room kept (arbitrated grid)",
            "317/320 ; 313/320",
            "no raw row (graph2plan.md summary only)",
            source="graph2plan.md",
            formula="run_arbitrated in lab/archlux_by_models/box_bench.py",
            unit=unit,
            note=note,
            verdict="cannot_verify",
        ),
    ]


def phase6_claims(root: Path) -> list[Claim]:
    """Every phase-6 claim, in PLAN order.

    Parameters
    ----------
    root : Path
        The ``results/`` directory.

    Returns
    -------
    list of Claim
        6.1 to 6.6 and Graph2Plan.
    """
    return [
        *_p61(root),
        *_p62_optimisation(root),
        *_p62_ranking(root),
        *_p63(root),
        *_p64(root),
        *_p65(root),
        *_p66(root),
        *_graph2plan(root),
    ]
