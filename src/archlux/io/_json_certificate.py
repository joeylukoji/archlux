"""JSON reading and writing of the certificate, its proof, bound, manifest and statuses.

Split from :mod:`archlux.io.json_io` (tech-debt D1); import from there.
"""

from __future__ import annotations

import math
from typing import Any

from archlux._deprecation import renamed_parameters
from archlux.errors import InvariantViolation
from archlux.types import (
    INDICATOR_SENSE,
    REGIMES,
    Certificate,
    GeometricProof,
    Manifest,
    ModelTrace,
    OptimizationStatus,
    PerformanceBound,
    Point,
    Regime,
    ValidationSummary,
)


def _real(value: Any, where: str) -> float:
    """Read a **finite** float.

    ``json.loads`` accepts the literals ``NaN`` and ``Infinity``. Without this guard, a
    file produced by another tool would bring non-finite values into the solver, where
    they propagate silently up to an absurd certificate. ``write`` already refuses to
    write them, so reading must refuse to read them.

    Parameters
    ----------
    value
        Value read from JSON.
    where
        Location of the value, for the error message.

    Returns
    -------
    float
        The value as a finite float; raises ``InvariantViolation`` otherwise.
    """
    real = float(value)
    if not math.isfinite(real):
        raise InvariantViolation((f"{where}: non-finite value ({value!r})",))
    return real


def _point(value: Any, where: str = "point") -> Point:
    """Read a point ``[x, y]``, refusing anything that is not one.

    Parameters
    ----------
    value
        Value read from JSON, expected ``[x, y]``.
    where
        Location of the point, for the error message.

    Returns
    -------
    Point
        The point as two finite floats; raises ``InvariantViolation`` otherwise.
    """
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise InvariantViolation((f"expected a point as [x, y], got {value!r}",))
    return (_real(value[0], f"{where}.x"), _real(value[1], f"{where}.y"))


def _pairs(value: Any) -> tuple[tuple[str, str], ...]:
    """Normalize a JSON list of pairs into a tuple of string pairs.

    Parameters
    ----------
    value
        JSON list of two-element lists.

    Returns
    -------
    tuple of tuple of str
        Each pair with both members as strings.
    """
    return tuple((str(json_key), str(val)) for json_key, val in value)


def _proof_to_dict(proof: GeometricProof) -> dict[str, Any]:
    """Serialize a geometric proof; no probability field enters it.

    Parameters
    ----------
    proof
        Geometric proof to serialize.

    Returns
    -------
    dict
        The JSON form of the proof.
    """
    return {
        "valid": proof.valid,
        "overlap": proof.overlap,
        "gaps": proof.gaps,
        "areas_ok": proof.areas_ok,
        "structure_kept": proof.structure_kept,
        "max_displacement": proof.max_displacement,
        "violations": list(proof.violations),
    }


def _proof_from_dict(data: Any) -> GeometricProof:
    """Rebuild a geometric proof from its JSON form.

    Parameters
    ----------
    data
        JSON form of a geometric proof.

    Returns
    -------
    GeometricProof
        The rebuilt proof.
    """
    return GeometricProof(
        valid=bool(data["valid"]),
        overlap=bool(data["overlap"]),
        gaps=bool(data["gaps"]),
        areas_ok=bool(data["areas_ok"]),
        structure_kept=bool(data["structure_kept"]),
        max_displacement=_real(data["max_displacement"], "preuve.deplacement_max"),
        violations=tuple(str(v) for v in data["violations"]),
    )


def _bound_to_dict(bound: PerformanceBound) -> dict[str, Any]:
    """Serialize a performance bound, coverage and n_calibration included.

    Parameters
    ----------
    bound
        Performance bound to serialize.

    Returns
    -------
    dict
        The JSON form of the bound, coverage and calibration size included.
    """
    return {
        "indicator": bound.indicator,
        "value": bound.value,
        "lower": bound.lower,
        "upper": bound.upper,
        "coverage": bound.coverage,
        "n_calibration": bound.n_calibration,
        "regime": bound.regime,
    }


def _regime(data: Any) -> Regime:
    """The regime of a serialized bound; missing or unknown is refused.

    Parameters
    ----------
    data
        JSON form of a performance bound.

    Returns
    -------
    Regime
        The bound's regime; raises ``InvariantViolation`` when missing or unknown.
    """
    regime = data.get("regime") if isinstance(data, dict) else None
    if regime not in REGIMES:
        raise InvariantViolation((f"bound.regime: expected one of {REGIMES}, got {regime!r}",))
    return regime  # type: ignore[no-any-return]


def _bound_from_dict(data: Any) -> PerformanceBound:
    """Rebuild a performance bound; refuse an unknown indicator.

    Parameters
    ----------
    data
        JSON form of a performance bound.

    Returns
    -------
    PerformanceBound
        The rebuilt bound.
    """
    indicator = data["indicator"]
    if indicator not in INDICATOR_SENSE:
        raise InvariantViolation((f"unknown indicator: {indicator!r}",))
    return PerformanceBound(
        indicator=indicator,
        value=_real(data["value"], "bound.valeur"),
        lower=_real(data["lower"], "bound.borne_inf"),
        upper=_real(data["upper"], "bound.borne_sup"),
        coverage=_real(data["coverage"], "bound.couverture"),
        n_calibration=int(data["n_calibration"]),
        # Files written before batch 1.6 carry no regime. They could only come from a
        # hand-built bound (legalize never filled one), so none is assumed: reading
        # such a bound as "exchangeable" would upgrade an unknown guarantee.
        regime=_regime(data),
    )


@renamed_parameters({"manifeste": "manifest"})
def manifest_to_dict(manifest: Manifest) -> dict[str, Any]:
    """Serialize a :class:`~archlux.types.Manifest` (single JSON / benchmark form).

    Parameters
    ----------
    manifest
        Manifest to serialize.

    Returns
    -------
    dict
        The JSON form of the manifest.
    """
    model = manifest.model
    return {
        "version": manifest.version,
        "timestamp": manifest.timestamp,
        "seed": manifest.seed,
        "data_fingerprint": manifest.data_fingerprint,
        "split": manifest.split,
        "environment": [list(p) for p in manifest.environment],
        "parameters": [list(p) for p in manifest.parameters],
        "model": None
        if model is None
        else {
            "weights_fingerprint": model.weights_fingerprint,
            "calibration_n": model.calibration_n,
            "alpha": model.alpha,
        },
    }


def _manifest_from_dict(data: Any) -> Manifest:
    """Rebuild a manifest, ``ModelTrace`` included if present.

    Parameters
    ----------
    data
        JSON form of a manifest.

    Returns
    -------
    Manifest
        The rebuilt manifest, its ``ModelTrace`` included if present.
    """
    raw = data.get("model")
    model = None
    if raw is not None:
        model = ModelTrace(
            weights_fingerprint=str(raw["weights_fingerprint"]),
            calibration_n=int(raw["calibration_n"]),
            alpha=float(raw["alpha"]),
        )
    return Manifest(
        version=str(data["version"]),
        timestamp=str(data["timestamp"]),
        seed=int(data["seed"]),
        data_fingerprint=data["data_fingerprint"],
        split=data["split"],
        environment=_pairs(data["environment"]),
        parameters=_pairs(data["parameters"]),
        model=model,
    )


def _certificate_to_dict(certificate: Certificate | None) -> dict[str, Any] | None:
    """Serialize a certificate; ``None`` for performance stays explicit.

    Parameters
    ----------
    certificate
        Certificate to serialize, or ``None``.

    Returns
    -------
    dict or None
        The JSON form of the certificate, or ``None`` when there is none.
    """
    if certificate is None:
        return None
    performance = certificate.performance
    manifest = certificate.manifest
    out: dict[str, Any] = {
        "geometry": _proof_to_dict(certificate.geometry),
        # An explicit `None` rather than an absent key: "no performance guarantee" is
        # information, not a serialization oversight.
        "performance": None if performance is None else _bound_to_dict(performance),
        "duals": [[label, cost] for label, cost in certificate.duals],
        "manifest": None if manifest is None else manifest_to_dict(manifest),
    }
    # Written only when present, so that certificates without them keep their bytes.
    if certificate.validation is not None:
        out["validation"] = _validation_to_dict(certificate.validation)
    if certificate.optimization is not None:
        out["optimization"] = _optimization_to_dict(certificate.optimization)
    return out


def _validation_to_dict(summary: ValidationSummary) -> dict[str, Any]:
    """Serialize the validator's summary.

    Parameters
    ----------
    summary
        Summary to serialize.

    Returns
    -------
    dict
        Its JSON form, lists for the tuples.
    """
    return {
        "evidence": summary.evidence,
        "plan_fingerprint": summary.plan_fingerprint,
        "checked": list(summary.checked),
        "failing": list(summary.failing),
        "not_applicable": list(summary.not_applicable),
        "scope": list(summary.scope),
    }


def _validation_from_dict(data: Any) -> ValidationSummary:
    """Rebuild the validator's summary; its invariants are re-checked.

    Parameters
    ----------
    data
        JSON form of a summary.

    Returns
    -------
    ValidationSummary
        The summary.
    """
    return ValidationSummary(
        evidence=data["evidence"],
        plan_fingerprint=str(data["plan_fingerprint"]),
        checked=tuple(str(c) for c in data["checked"]),
        failing=tuple(str(c) for c in data["failing"]),
        not_applicable=tuple(str(c) for c in data["not_applicable"]),
        scope=tuple(str(c) for c in data["scope"]),
    )


def _optimization_to_dict(status: OptimizationStatus) -> dict[str, Any]:
    """Serialize the Frank-Wolfe stop status; an infinite gap becomes ``None``.

    Parameters
    ----------
    status
        Status to serialize.

    Returns
    -------
    dict
        Its JSON form (strict JSON has no infinity).
    """
    gap = status.gap if math.isfinite(status.gap) else None
    return {"status": status.status, "iterations": status.iterations, "gap": gap}


def _optimization_from_dict(data: Any) -> OptimizationStatus:
    """Rebuild the Frank-Wolfe stop status; ``None`` gap reads back as ``inf``.

    Parameters
    ----------
    data
        JSON form of a status.

    Returns
    -------
    OptimizationStatus
        The status.
    """
    gap = math.inf if data["gap"] is None else _real(data["gap"], "optimization.gap")
    return OptimizationStatus(
        status=str(data["status"]), iterations=int(data["iterations"]), gap=gap
    )


def _certificate_from_dict(data: Any) -> Certificate | None:
    """Rebuild a certificate, or ``None`` if the plan carries none.

    Parameters
    ----------
    data
        JSON form of a certificate, or ``None``.

    Returns
    -------
    Certificate or None
        The rebuilt certificate, or ``None`` when the plan carries none.
    """
    if data is None:
        return None
    performance = data["performance"]
    manifest = data["manifest"]
    validation, optimization = data.get("validation"), data.get("optimization")
    return Certificate(
        geometry=_proof_from_dict(data["geometry"]),
        performance=None if performance is None else _bound_from_dict(performance),
        duals=tuple((str(label), _real(cost, f"dual {label}")) for label, cost in data["duals"]),
        manifest=None if manifest is None else _manifest_from_dict(manifest),
        validation=None if validation is None else _validation_from_dict(validation),
        optimization=None if optimization is None else _optimization_from_dict(optimization),
    )
