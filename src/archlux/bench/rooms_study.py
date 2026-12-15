"""Coverage by room type and with a varying sigma_hat, end to end (``experiments/j5_rooms.py``).

Paper B4, second pass. Two protocols on typed four-room plans (12 x 9 m, continuous
cuts) x 4 azimuths, split by source plan, fresh split per repetition, reference = the
frozen split-flux oracle (a closed form, not a simulation):

1. per room: an interval on every room, the analytic surrogate rescaled per room,
   coverage by room type and by orientation (:mod:`archlux.bench.room_selection`);
2. per plan, with a bootstrap ensemble of ``k`` :class:`~archlux.light.base.DenseSurrogate`
   trained on a disjoint pool of sources: the first sigma_hat of the bench that varies
   (:mod:`archlux.bench.ensemble`).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from archlux.bench import repro, room_selection as rs, selection as sel
from archlux.bench.ensemble import fit_dense_ensemble
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.split_flux import SplitFluxOracle
from archlux.types import Plan, Regulation

__all__ = ["run_rooms_study"]


def run_rooms_study(
    out: Path,
    legalize: Callable[..., Plan],
    *,
    n_sources: int,
    repetitions: int,
    command: str,
    seed: int = 17,
    alpha: float = 0.10,
    k: int = 5,
    pool: int = 200,
) -> None:
    """Run both protocols and write their raw rows, summary and manifest into ``out``.

    Parameters
    ----------
    out : pathlib.Path
        Output directory: ``j5_rooms_raw.csv``, ``j5_ensemble_raw.csv``,
        ``j5_rooms.md`` and ``j5_rooms_manifest.json``.
    legalize : callable
        :func:`archlux.legalize`, the selection policy; passed in because ``bench`` may
        not import ``api``.
    n_sources : int
        Number of typed four-room source plans.
    repetitions : int
        Fresh splits per protocol.
    command : str
        The command line recorded in the manifest.
    seed : int, optional
        Root seed (default 17).
    alpha : float, optional
        Miscoverage level (default 0.10).
    k : int, optional
        Members of the bootstrap ensemble (default 5).
    pool : int, optional
        Source plans the members are trained on, never in any split (default 200).
    """
    oracle = SplitFluxOracle()
    variants = rs.four_room_variants(n_sources, seed=seed)
    policy = sel.legalize_policy(
        legalize, rs.four_room_plan, rs.FOUR_ROOM_OUTLINE, Regulation((), 1.0)
    )
    rooms, room_info = rs.run_room_protocol(
        variants,
        base=AnalyticSurrogate(),
        oracle=oracle,
        make_policy=policy,
        seed=seed,
        repetitions=repetitions,
        alpha=alpha,
    )
    rs.write_room_rows(out / "j5_rooms_raw.csv", rooms)

    trained = rs.four_room_variants(pool, seed=seed + 1, n_azimuths=1, prefix="pool")
    ensemble = fit_dense_ensemble(
        [v.x for v in trained],
        [oracle.evaluate(v.x, v.orientation) for v in trained],
        [v.orientation for v in trained],
        k=k,
        seed=seed,
    )
    plans, plan_info = sel.run_selection_protocol(
        variants,
        base=ensemble,
        oracle=oracle,
        make_policy=policy,
        seed=seed,
        repetitions=repetitions,
        alpha=alpha,
    )
    sel.write_rows(out / "j5_ensemble_raw.csv", plans)

    head = "# Coverage by room type, and with a varying sigma_hat\n\n"
    head += f"{n_sources} typed four-room source plans x 4 azimuths, {repetitions} repetitions, "
    head += f"alpha = {alpha}, seed {seed}. Reference: frozen `SplitFluxOracle` (closed form, "
    head += "**not** a simulation). Synthetic plans only.\n\n"
    part1 = "## 1. Per room (analytic surrogate rescaled per room, constant sigma_hat)\n\n"
    part1 += "Raw rows: `j5_rooms_raw.csv`. Unit = one room; clusters = repetition x source.\n\n"
    room_summary = sel.summarize(rooms, seed=seed, keys=("room_type", "sector", "level"))
    part1 += sel.to_markdown(room_summary, room_info, alpha=alpha)
    part2 = f"\n## 2. Per plan, bootstrap ensemble of {k} DenseSurrogate (varying sigma_hat)\n\n"
    part2 += f"Members trained on {pool} other source plans (`pool-*`, one azimuth each), "
    part2 += "never in any split. Raw rows: `j5_ensemble_raw.csv`.\n\n"
    part2 += sel.to_markdown(sel.summarize(plans, seed=seed), plan_info, alpha=alpha)
    (out / "j5_rooms.md").write_text(head + part1 + part2, encoding="utf-8")

    params: dict[str, object] = {"n_sources": n_sources, "azimuths": 4}
    params |= {"repetitions": repetitions, "alpha": alpha, "policy": "legalize"}
    params |= {"fractions": (0.4, 0.1, 0.25, 0.25), "ensemble_k": k, "ensemble_pool": pool}
    outputs = [out / "j5_rooms_raw.csv", out / "j5_ensemble_raw.csv", out / "j5_rooms.md"]
    run = repro.record(seed=seed, command=command, parameters=params, outputs=outputs)
    records = {"rooms": room_info.records, "ensemble": plan_info.records}
    repro.write_record(out / "j5_rooms_manifest.json", {**run, "runs": records})
