"""The ablation study of spec 1.9, end to end (``experiments/ablations.py``).

One fixed input set: the 2 x 2 synthetic plans of the milestone 2 review, one fault at
0.25 m, ``n_inits`` corruption seeds each, one azimuth per source, the B1 context of
each plan at that azimuth. Every configuration of :func:`archlux.bench.ablation.configurations`
sees the same inputs. The reference is the frozen split-flux oracle, not Radiance.

A second pass repeats the surrogate configurations with a bootstrap ensemble of
``k`` :class:`~archlux.light.base.DenseSurrogate`, trained on ``pool`` four-room plans
and calibrated on ``cal`` others, both disjoint from the ablation sources: the
uncertainty penalty then sees a sigma_hat that varies.
"""

from __future__ import annotations

from pathlib import Path

from archlux.bench import ablation as ab, repro, room_selection as rs
from archlux.bench.ensemble import EnsembleSurrogate, fit_dense_ensemble
from archlux.data.synthetic import b1_context, generate_corpus, two_room_vectors
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.objective import Daylight
from archlux.light.split_flux import SplitFluxOracle
from archlux.types import Context, Orientation, Plan

__all__ = ["calibrated_ensemble", "run_ablation_study"]

_BUDGETS = (0.5, 1.0, 2.0, 3.0)


def _context(plan: Plan, orientation: Orientation) -> Context:
    """B1 context of ``plan`` at ``orientation``.

    Parameters
    ----------
    plan : Plan
        A corpus plan (it has a room ``sw``).
    orientation : Orientation
        Azimuth of the case.

    Returns
    -------
    Context
        :func:`archlux.data.synthetic.b1_context` at that azimuth.
    """
    return b1_context(plan, orientation=orientation)


def calibrated_ensemble(
    reference: SplitFluxOracle, *, seed: int, k: int, pool: int, cal: int
) -> tuple[EnsembleSurrogate, float]:
    """Bootstrap ensemble of the second pass and its conformal ``q_hat``.

    Parameters
    ----------
    reference : SplitFluxOracle
        Oracle that labels the training and calibration plans.
    seed : int
        Root seed of the study: training plans use ``seed + 2``, calibration plans
        ``seed + 3``, the members :func:`~archlux.bench.ensemble.fit_dense_ensemble` with
        ``seed``.
    k : int
        Members of the ensemble.
    pool : int
        Four-room plans the members are trained on.
    cal : int
        Four-room plans ``q_hat`` is calibrated on.

    Returns
    -------
    tuple of (EnsembleSurrogate, float)
        The ensemble and its ``q_hat``. The latter is recorded as ``q_ensemble`` in
        ``ablations_manifest.json``, a fingerprint of the ensemble's training.
    """
    trained = rs.four_room_variants(pool, seed=seed + 2, n_azimuths=1, prefix="pool")
    truths = [reference.evaluate(v.x, v.orientation) for v in trained]
    ensemble = fit_dense_ensemble(
        [v.x for v in trained], truths, [v.orientation for v in trained], k=k, seed=seed
    )
    held = rs.four_room_variants(cal, seed=seed + 3, n_azimuths=1, prefix="cal")
    q_ens = ab.calibrate_q(ensemble, reference, [(v.x, v.orientation) for v in held])
    return ensemble, q_ens


def run_ablation_study(
    out: Path,
    legalize_trace: ab.LegalizeTrace,
    *,
    n_plans: int,
    n_inits: int,
    command: str,
    seed: int = 17,
    k: int = 5,
    pool: int = 200,
    cal: int = 100,
) -> None:
    """Run both passes and write their raw rows, summary and manifest into ``out``.

    Parameters
    ----------
    out : pathlib.Path
        Output directory: ``ablations_raw.csv``, ``ablations_ensemble_raw.csv``,
        ``ablations.md`` and ``ablations_manifest.json``.
    legalize_trace : callable
        :func:`archlux.legalize_trace`, passed in because ``bench`` may not import
        ``api``.
    n_plans : int
        Number of synthetic source plans.
    n_inits : int
        Corruption seeds per source plan.
    command : str
        The command line recorded in the manifest.
    seed : int, optional
        Root seed (default 17).
    k : int, optional
        Members of the bootstrap ensemble (default 5).
    pool : int, optional
        Four-room plans the members are trained on (default 200).
    cal : int, optional
        Four-room plans the ensemble interval is calibrated on (default 100).
    """
    model, reference = AnalyticSurrogate(), SplitFluxOracle()
    calibration = list(zip(*two_room_vectors(200, seed=seed + 1), strict=True))  # disjoint
    q_hat = ab.calibrate_q(model, reference, calibration)
    plans = dict(sorted(generate_corpus(n_plans, seed=seed).items()))
    cases = ab.make_cases(plans, _context, seed=seed, n_inits=n_inits)
    configs = ab.configurations(model, reference, q_hat, budgets=_BUDGETS, gradient_free=True)
    rows = ab.run_ablations(
        cases, configs, legalize_trace=legalize_trace, model=model, reference=reference
    )
    ab.write_ablation_rows(out / "ablations_raw.csv", rows)

    ensemble, q_ens = calibrated_ensemble(reference, seed=seed, k=k, pool=pool, cal=cal)
    ens_configs = {
        "repair": configs["repair"],
        "fw_ensemble": {"tiling": True, "objective": Daylight(ensemble, q_hat=q_ens)},
        "fw_ensemble_no_penalty": {
            "tiling": True,
            "objective": Daylight(ensemble, q_hat=q_ens, pessimistic=False),
        },
    }
    ens_rows = ab.run_ablations(
        cases, ens_configs, legalize_trace=legalize_trace, model=ensemble, reference=reference
    )
    ab.write_ablation_rows(out / "ablations_ensemble_raw.csv", ens_rows)

    head = f"# Ablations\n\n{len(plans)} source plans x {n_inits} initialisations, seed {seed}, "
    head += (
        f"q_hat {q_hat:.3f}. Gains are paired against `repair`. Raw rows: `ablations_raw.csv`.\n\n"
    )
    ens = f"\n## Uncertainty penalty with a varying sigma_hat\n\nSame {len(cases)} cases. "
    ens += f"Surrogate = bootstrap ensemble of {k} `DenseSurrogate` (trained on {pool} other "
    ens += f"four-room plans, q_hat {q_ens:.3f} calibrated on {cal} more), sigma_hat = spread "
    ens += "of the members. Surrogate gains are the ensemble's, paired against `repair`. Raw "
    ens += "rows: `ablations_ensemble_raw.csv`.\n\n"
    body = ab.summarize_ablations(rows, seed=seed) + ens
    body += ab.summarize_ablations(ens_rows, seed=seed)
    (out / "ablations.md").write_text(head + body, encoding="utf-8")

    params: dict[str, object] = {"n_plans": n_plans, "n_inits": n_inits, "amplitude_m": 0.25}
    params |= {"q_hat": q_hat, "alpha": 0.10, "budgets_m": _BUDGETS, "configs": list(configs)}
    params |= {"ensemble_k": k, "ensemble_pool": pool, "ensemble_calibration": cal}
    params |= {"q_ensemble": q_ens}
    outputs = [out / "ablations_raw.csv", out / "ablations_ensemble_raw.csv", out / "ablations.md"]
    run = repro.record(seed=seed, command=command, parameters=params, outputs=outputs)
    repro.write_record(out / "ablations_manifest.json", run)
