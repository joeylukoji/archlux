"""Active against random acquisition, preregistration 6.6 (``experiments/p66_active.py``).

``docs/preregistration/6.6-active-learning.md`` fixes everything this module does:
959 paired campaigns of :func:`archlux.bench.active_campaign.campaign_width` (pool 48,
budget 24), campaign ``k`` on seed ``derive(17, "6.6/<k>")`` for both strategies; the
effect is the mean of ``width_random - width_active`` (positive: active is narrower)
with its paired bootstrap 95 % interval; paired Wilcoxon, two-sided, alpha = 0.05, then
TOST with margin 0.528 if it is not significant.

The old B5 script (``experiments/j6_active.py``) drew its campaigns from
``derive(17, "campaign/<k>")``; the preregistered seeds are a fresh set, so the 30 B5
campaigns that sized this study are not reused in it.
"""

from __future__ import annotations

import csv
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.stats import wilcoxon

from archlux.active import RandomStrategy, UncertaintyTimesDensity
from archlux.bench import repro
from archlux.bench.active_campaign import campaign_width
from archlux.bench.stats import Interval, paired_bootstrap, tost
from archlux.light.protocol import Surrogate
from archlux.seeds import derive

__all__ = [
    "ActiveResult",
    "CampaignPair",
    "analyse",
    "campaign_seed",
    "run_active_study",
    "run_pairs",
    "to_markdown",
    "write_rows",
]

ROOT_SEED = 17
"""Root seed of the preregistration."""
DELTA = 0.528
"""TOST margin: 5 % of the mean random width of B5 (preregistration 6.6)."""
ALPHA = 0.05
"""Level of the Wilcoxon test and of each one-sided TOST test."""


@dataclass(frozen=True)
class CampaignPair:
    """One campaign run with both strategies on the same seed.

    Attributes
    ----------
    k : int
        Campaign number.
    seed : int
        ``derive(17, "6.6/<k>")``.
    width_random, width_active : float
        Final mean conformal width of each strategy (narrower is better).
    """

    k: int
    seed: int
    width_random: float
    width_active: float


@dataclass(frozen=True)
class ActiveResult:
    """Analysis of the paired campaigns, as the preregistration reports it.

    Attributes
    ----------
    n : int
        Number of campaigns.
    effect : Interval
        Mean of ``width_random - width_active`` and its paired bootstrap interval.
    wins : int
        Campaigns where the active width is strictly narrower.
    wilcoxon_p : float
        Two-sided paired Wilcoxon signed-rank p-value.
    equivalent : bool
        TOST verdict at margin ``delta``.
    tost_p : float
        TOST p-value, ``max`` of the two one-sided tests.
    verdict : str
        ``"active narrower"``, ``"active is worse"``, ``"equivalent"`` or
        ``"no measurable effect"``.
    """

    n: int
    effect: Interval
    wins: int
    wilcoxon_p: float
    equivalent: bool
    tost_p: float
    verdict: str


def campaign_seed(k: int, root: int = ROOT_SEED) -> int:
    """Seed of campaign ``k``: ``derive(root, "6.6/<k>")``.

    Parameters
    ----------
    k : int
        Campaign number.
    root : int, optional
        Root seed (default 17).

    Returns
    -------
    int
        The campaign seed, shared by both strategies.
    """
    return derive(root, f"6.6/{k}")


def run_pairs(n: int, oracle: Surrogate, *, root: int = ROOT_SEED) -> list[CampaignPair]:
    """Run ``n`` paired campaigns, random then active, on the same seed each.

    Parameters
    ----------
    n : int
        Number of campaigns.
    oracle : Surrogate
        Simulator that labels the acquired plans (the frozen ``SplitFluxOracle``).
    root : int, optional
        Root seed (default 17).

    Returns
    -------
    list of CampaignPair
        One pair per campaign, in order of ``k``.
    """
    pairs = []
    for k in range(n):
        seed = campaign_seed(k, root)
        random_width = campaign_width(RandomStrategy(), oracle, seed)
        active_width = campaign_width(UncertaintyTimesDensity(), oracle, seed)
        pairs.append(CampaignPair(k, seed, random_width, active_width))
    return pairs


def _verdict(mean: float, p: float, equivalent: bool, alpha: float) -> str:
    if p < alpha:
        return "active narrower" if mean > 0 else "active is worse"
    return "equivalent" if equivalent else "no measurable effect"


def analyse(
    pairs: Sequence[CampaignPair], *, delta: float = DELTA, seed: int, alpha: float = ALPHA
) -> ActiveResult:
    """Effect, Wilcoxon, TOST and verdict of the paired campaigns.

    Parameters
    ----------
    pairs : Sequence[CampaignPair]
        Output of :func:`run_pairs`.
    delta : float, optional
        TOST equivalence margin (default 0.528, preregistered).
    seed : int
        Seed of the bootstrap.
    alpha : float, optional
        Level of the tests (default 0.05).

    Returns
    -------
    ActiveResult
        The verdict follows the success criterion: a significant Wilcoxon decides by the
        sign of the mean; otherwise TOST says equivalent or no measurable effect.
    """
    rand = [p.width_random for p in pairs]
    act = [p.width_active for p in pairs]
    effect = paired_bootstrap(rand, act, seed=seed)
    gains = np.asarray(rand) - np.asarray(act)
    p_value = float(wilcoxon(gains).pvalue)
    equivalent, tost_p = tost(rand, act, delta=delta, alpha=alpha)
    return ActiveResult(
        n=len(pairs),
        effect=effect,
        wins=int((gains > 0).sum()),
        wilcoxon_p=p_value,
        equivalent=equivalent,
        tost_p=tost_p,
        verdict=_verdict(effect.value, p_value, equivalent, alpha),
    )


def write_rows(path: Path, pairs: Sequence[CampaignPair]) -> None:
    """Write one row per campaign: ``k, seed, width_random, width_active``.

    Parameters
    ----------
    path : Path
        Output CSV.
    pairs : Sequence[CampaignPair]
        Output of :func:`run_pairs`.
    """
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(("k", "seed", "width_random", "width_active"))
        for p in pairs:
            writer.writerow((p.k, p.seed, f"{p.width_random:.6f}", f"{p.width_active:.6f}"))


def to_markdown(result: ActiveResult, pairs: Sequence[CampaignPair], *, delta: float) -> str:
    """Render the result page.

    Parameters
    ----------
    result : ActiveResult
        Output of :func:`analyse`.
    pairs : Sequence[CampaignPair]
        The campaigns, for the mean widths.
    delta : float
        TOST margin, quoted on the page.

    Returns
    -------
    str
        Markdown page.
    """
    e = result.effect
    mean_random = float(np.mean([p.width_random for p in pairs]))
    mean_active = float(np.mean([p.width_active for p in pairs]))
    return "\n".join(
        (
            "# 6.6: active against random acquisition\n",
            "Preregistered in `docs/preregistration/6.6-active-learning.md`. "
            f"{result.n} paired campaigns (pool 48, budget 24 in batches of 4, 16 "
            'calibration and 30 hold-out plans), seeds `derive(17, "6.6/<k>")`, '
            "oracle `SplitFluxOracle`. Raw rows: `p66_active_raw.csv`.\n",
            "| quantity | value |",
            "|---|---|",
            f"| mean width, random | {mean_random:.3f} |",
            f"| mean width, active | {mean_active:.3f} |",
            f"| mean of width_random - width_active | **{e.value:+.3f}** |",
            f"| paired bootstrap 95 % interval | [{e.low:+.3f}, {e.high:+.3f}] |",
            f"| active narrower | {result.wins} / {result.n} |",
            f"| Wilcoxon signed-rank p (two-sided) | {result.wilcoxon_p:.3g} |",
            f"| TOST p (margin ±{delta}) | {result.tost_p:.3g} |",
            f"| TOST equivalent at alpha 0.05 | {result.equivalent} |",
            f"\n**Verdict: {result.verdict}.**\n",
            "## Deviations from the preregistration\n",
            "None in the protocol, the sample size, the seeds, the tests or the margin. "
            "Two details the preregistration leaves open are fixed here: the bootstrap "
            'uses 9999 replications on seed `derive(17, "6.6/bootstrap")`.\n',
        )
    )


def run_active_study(
    out: Path,
    oracle: Surrogate,
    *,
    n: int,
    command: str,
    root: int = ROOT_SEED,
    delta: float = DELTA,
) -> ActiveResult:
    """Run the campaigns and write ``p66_active_raw.csv``, ``.md`` and ``_manifest.json``.

    Parameters
    ----------
    out : Path
        Output directory.
    oracle : Surrogate
        Simulator that labels the acquired plans.
    n : int
        Number of campaigns (959 in the preregistration).
    command : str
        Command line recorded in the manifest.
    root : int, optional
        Root seed (default 17).
    delta : float, optional
        TOST margin (default 0.528).

    Returns
    -------
    ActiveResult
        The analysis written on the page.
    """
    pairs = run_pairs(n, oracle, root=root)
    result = analyse(pairs, delta=delta, seed=derive(root, "6.6/bootstrap"))
    raw, page = out / "p66_active_raw.csv", out / "p66_active.md"
    write_rows(raw, pairs)
    page.write_text(to_markdown(result, pairs, delta=delta), encoding="utf-8")
    params: dict[str, object] = {
        "campaigns": n,
        "pool": 48,
        "budget": 24,
        "batch": 4,
        "calibration": 16,
    }
    params |= {"holdout": 30, "delta": delta, "alpha": ALPHA, "oracle": type(oracle).__name__}
    params |= {
        "seeds": 'derive(root, "6.6/<k>")',
        "bootstrap_seed": 'derive(root, "6.6/bootstrap")',
        "bootstrap_replications": 9999,
    }
    run = repro.record(seed=root, command=command, parameters=params, outputs=[raw, page])
    repro.write_record(out / "p66_active_manifest.json", run)
    return result
