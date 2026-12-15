"""Dense perceptron and checkpoint: `MILESTONE-4.md` §4–7."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from archlux.errors import InvariantViolation
from archlux.light.analytic import AnalyticSurrogate
from archlux.light.base import DenseSurrogate
from archlux.light.learned import MAX_PARAMETERS, LearnedSurrogate
from archlux.light.protocol import Surrogate
from archlux.light.split_flux import SplitFluxOracle
from archlux.light.validation import validate_gradient
from archlux.types import Fingerprintable, Orientation
from archlux.uq.registry import DataManagement, _model_fingerprint, freeze_and_issue

_SIM = SplitFluxOracle()
_ANA = AnalyticSurrogate()


def _dataset(
    *, seed: int, n: int = 40
) -> tuple[tuple[np.ndarray, ...], np.ndarray, tuple[Orientation, ...]]:
    rng = np.random.default_rng(seed)
    xs: list[np.ndarray] = []
    ys: list[float] = []
    orients: list[Orientation] = []
    for _ in range(n):
        cut = float(rng.uniform(4.0, 8.0))
        x = np.array([0.0, 0.0, cut, 4.5, cut, 0.0, 12.0 - cut, 4.5])
        deg = float(rng.uniform(0.0, 360.0))
        ori = Orientation(deg=deg)
        xs.append(x)
        orients.append(ori)
        ys.append(_SIM.evaluate(x, ori))
    return tuple(xs), np.array(ys), tuple(orients)


def _trained(tmp_path: Path) -> LearnedSurrogate:
    xs, ys, oris = _dataset(seed=17, n=48)
    dense = DenseSurrogate()
    dense.fit(xs, ys, oris, seed=17, epochs=40, lr=0.12)
    path = tmp_path / "dense.npz"
    fingerprint = dense.save(path)
    return LearnedSurrogate(path, fingerprint, frozen=True)


def test_dense_respects_the_protocol() -> None:
    assert isinstance(DenseSurrogate(), Surrogate)


def test_better_than_analytic(tmp_path: Path) -> None:
    network = _trained(tmp_path)
    xs, ys, oris = _dataset(seed=99, n=24)

    def mae(model) -> float:
        return float(
            np.mean([abs(model.evaluate(x, o) - y) for x, o, y in zip(xs, oris, ys, strict=True)])
        )

    assert mae(network) < mae(_ANA)


def test_reasonable_size(tmp_path: Path) -> None:
    network = _trained(tmp_path)
    assert network.n_parameters() < MAX_PARAMETERS


def test_error_stratified_by_orientation(tmp_path: Path) -> None:
    network = _trained(tmp_path)
    xs, ys, oris = _dataset(seed=5, n=32)
    names = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
    errors: dict[str, list[float]] = {name: [] for name in names}
    for x, y, ori in zip(xs, ys, oris, strict=True):
        sector = names[int(((ori.deg % 360.0) + 22.5) // 45.0) % 8]
        errors[sector].append(abs(network.evaluate(x, ori) - y))
    for sector, vals in errors.items():
        if not vals:
            continue
        assert float(np.mean(vals)) < 25.0, f"failure on {sector}"


def test_sign_agreement_checkpoint(tmp_path: Path) -> None:
    network = _trained(tmp_path)
    south = Orientation(deg=180.0)
    points = np.stack(
        [np.array([0.0, 0.0, c, 4.5, c, 0.0, 12.0 - c, 4.5]) for c in (4.5, 5.5, 6.5, 7.5)]
    )
    report = validate_gradient(
        network,
        points,
        south,
        seed=17,
        reference=_SIM,
        step=0.10,
        sign_threshold=0.80,
    )
    assert report.sign_agreement > 0.80
    assert report.passed


def test_a_diverging_fingerprint_raises(tmp_path: Path) -> None:
    xs, ys, oris = _dataset(seed=3, n=12)
    dense = DenseSurrogate()
    dense.fit(xs, ys, oris, seed=3, epochs=8, lr=0.12)
    path = tmp_path / "dense.npz"
    dense.save(path)
    network = LearnedSurrogate(path, "0" * 64, frozen=True)
    with pytest.raises(InvariantViolation):
        network.n_parameters()


def test_dense_implements_fingerprintable() -> None:
    """PLAN.md phase 4, block 6, item 23: an explicit fingerprint, not attribute guessing."""
    xs, ys, oris = _dataset(seed=5, n=12)
    dense = DenseSurrogate()
    dense.fit(xs, ys, oris, seed=5, epochs=8, lr=0.12)
    assert isinstance(dense, Fingerprintable)
    # Same bytes as the old guessing fallback in ``uq.registry._model_fingerprint``,
    # run on a plain object without ``weights_fingerprint``: tokens issued before the
    # protocol existed still verify.
    legacy = SimpleNamespace(
        W1=dense.W1, b1=dense.b1, W2=dense.W2, b2=dense.b2, W3=dense.W3, b3=float(dense.b3)
    )
    assert dense.weights_fingerprint == _model_fingerprint(legacy)


def test_freezing_an_untrained_dense_model_raises(tmp_path: Path) -> None:
    """Behaviour change (block 6): no token from an untrained model, no silent mismatch."""
    with pytest.raises(InvariantViolation):
        freeze_and_issue(DenseSurrogate(), timestamp="2026-09-29T00:00:00Z")
    xs, ys, oris = _dataset(seed=7, n=12)
    dense = DenseSurrogate()
    dense.fit(xs, ys, oris, seed=7, epochs=8, lr=0.12)
    token = freeze_and_issue(dense, timestamp="2026-09-29T00:00:00Z")
    with pytest.raises(InvariantViolation):
        DataManagement(tmp_path).for_calibration(token, DenseSurrogate())


def test_an_untrained_model_refuses_to_fingerprint() -> None:
    with pytest.raises(InvariantViolation):
        _ = DenseSurrogate().weights_fingerprint


def test_freeze_and_issue_uses_the_explicit_fingerprint(tmp_path: Path) -> None:
    """``uq.registry._model_fingerprint`` takes the ``weights_fingerprint`` fast path."""
    xs, ys, oris = _dataset(seed=7, n=12)
    dense = DenseSurrogate()
    dense.fit(xs, ys, oris, seed=7, epochs=8, lr=0.12)
    token = freeze_and_issue(dense, timestamp="2026-09-29T00:00:00Z")
    assert token.weights_fingerprint == dense.weights_fingerprint


# --- untrained model and file refusals (branch coverage, PLAN.md phase 4 gate) -------


def test_an_untrained_model_has_no_parameters_and_falls_back_on_its_base() -> None:
    dense = DenseSurrogate()
    xs, _, oris = _dataset(seed=1, n=1)
    assert dense.n_parameters() == 0
    feat = np.arange(3.0)
    assert dense._normalize(feat) is feat
    assert np.isfinite(dense.evaluate(xs[0], oris[0]))
    with pytest.raises(InvariantViolation, match="untrained"):
        dense._forward(feat)
    with pytest.raises(InvariantViolation, match="saving an untrained model"):
        dense.save(Path("never.npz"))


def test_fit_refuses_misaligned_data() -> None:
    xs, ys, oris = _dataset(seed=2, n=4)
    with pytest.raises(InvariantViolation, match="same length"):
        DenseSurrogate().fit(xs, ys[:3], oris, seed=2, epochs=1, lr=0.1)


def test_fit_on_a_constant_analytic_base_keeps_a_zero_scale() -> None:
    xs, ys, oris = _dataset(seed=4, n=6)
    same_x = tuple(xs[0] for _ in xs)
    same_o = tuple(oris[0] for _ in oris)
    dense = DenseSurrogate()
    dense.fit(same_x, ys, same_o, seed=4, epochs=1, lr=0.1)
    assert dense.base_scale == 0.0


def test_save_adds_the_suffix_and_load_refuses_an_unknown_indicator(tmp_path: Path) -> None:
    xs, ys, oris = _dataset(seed=6, n=12)
    dense = DenseSurrogate()
    dense.fit(xs, ys, oris, seed=6, epochs=2, lr=0.1)
    dense.save(tmp_path / "weights")
    saved = tmp_path / "weights.npz"
    assert saved.is_file()
    with np.load(saved) as archive:
        content = {key: archive[key] for key in archive.files}
    content["indicateur"] = np.array("lux")
    forged = tmp_path / "forged.npz"
    np.savez(forged, **content)
    with pytest.raises(InvariantViolation, match="unknown indicator in the weights"):
        DenseSurrogate.load(forged)
    del content["echelle_base"]
    content["indicateur"] = np.array(dense.target_indicator)
    legacy = tmp_path / "legacy.npz"
    np.savez(legacy, **content)
    assert DenseSurrogate.load(legacy).base_scale == DenseSurrogate().base_scale
