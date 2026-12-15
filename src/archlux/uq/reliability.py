"""Reliability diagrams and CRPS score — with no matplotlib figure whatsoever.

The diagnostic is an array ``(nominal, empirique)``. Plotting it is the job of the
experiment notebook, not of the core.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from archlux._deprecation import Alias, lazy_aliases, renamed_parameters
from archlux.errors import InvariantViolation
from archlux.types import Regime
from archlux.uq.conformal import ConformalCalibrator, conformal_quantile

__all__ = [
    "ACCEPTANCE_BAND",
    "CoverageReport",
    "crps",
    "measure_coverage",
    "reliability_diagram",
    "stratify_by_orientation",
]

_SIGMA_MIN = 1e-12
_N_SECTORS = 8


@renamed_parameters({"verites": "truths", "incertitudes": "uncertainties"})
def crps(predictions: np.ndarray, truths: np.ndarray, uncertainties: np.ndarray) -> float:
    """Mean Gaussian CRPS (Gneiting & Raftery), in the unit of the indicator.

    Parameters
    ----------
    predictions, truths, uncertainties : numpy.ndarray
        ``mu``, ``y``, ``sigma`` point by point.

    Returns
    -------
    float
        Smaller is better. A ``sigma`` too wide or too narrow degrades the score.
    """
    mu = np.asarray(predictions, dtype=float).ravel()
    y = np.asarray(truths, dtype=float).ravel()
    sigma = np.maximum(np.asarray(uncertainties, dtype=float).ravel(), _SIGMA_MIN)
    if mu.size != y.size or mu.size != sigma.size or mu.size == 0:
        raise InvariantViolation(("CRPS arrays have incompatible lengths",))
    from scipy.special import erf  # lazy: scipy.special costs 0.8 s at import

    z = (y - mu) / sigma
    pdf = np.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)
    cdf = 0.5 * (1.0 + erf(z / math.sqrt(2.0)))
    terms = sigma * (z * (2.0 * cdf - 1.0) + 2.0 * pdf - 1.0 / math.sqrt(math.pi))
    return float(np.mean(terms))


def _check_diagram_inputs(targets: np.ndarray, reference: np.ndarray) -> None:
    """Raise on caller errors, so that ``nan`` only ever means "n too small".

    Parameters
    ----------
    targets
        Nominal levels.
    reference
        Reference non-conformity scores.
    """
    if not bool(np.all((targets > 0.0) & (targets < 1.0))):
        raise InvariantViolation(("nominal levels outside ]0, 1[",))
    if reference.size == 0 or not bool(np.all(np.isfinite(reference))):
        raise InvariantViolation(("reference scores empty or non-finite",))


@renamed_parameters({"verites": "truths", "incertitudes": "uncertainties", "niveaux": "levels"})
def reliability_diagram(
    predictions: np.ndarray,
    truths: np.ndarray,
    uncertainties: np.ndarray,
    levels: np.ndarray | None = None,
    *,
    scores_calibration: np.ndarray | None = None,
) -> np.ndarray:
    """Empirical coverage as a function of the nominal coverage.

    Parameters
    ----------
    predictions, truths, uncertainties : numpy.ndarray
        Same convention as :func:`crps`. These are the **evaluated** points.
    levels : numpy.ndarray or None, optional
        Nominal levels in ``(0, 1)``. Default: 20 points from 0.50 to 0.99.
    scores_calibration : numpy.ndarray or None, optional
        Non-conformity scores from a **disjoint** calibration set. If given, the
        conformal quantiles are drawn from it and coverage is measured out of
        sample: the diagram becomes informative. If absent (default), the historical
        behavior is kept — see the notes.

    Returns
    -------
    numpy.ndarray
        Shape ``(n_niveaux, 2)``: column 0 = nominal, column 1 = empirical. Levels too
        demanding for ``n`` receive ``nan``.

    Raises
    ------
    InvariantViolation
        If the arrays have incompatible lengths, a level lies outside ``]0, 1[``, or
        the reference scores are empty or non-finite (e.g. a ``nan`` truth).

    Notes
    -----
    **Without ``scores_calibration``, the empirical column is a tautology.** The
    quantile ``q_hat`` is then computed on the very scores whose coverage is being
    measured; by construction, ``mean(scores <= q_hat) = ceil((n + 1)(1 - alpha)) / n``,
    regardless of the quality of ``sigma_hat``. A constant, aberrant, or randomly
    drawn ``sigma_hat`` gives exactly the same curve. This mode is therefore only
    useful to check the quantile arithmetic, never to validate calibration: any
    published figure must pass a disjoint calibration set.
    """
    pred = np.asarray(predictions, dtype=float).ravel()
    truth = np.asarray(truths, dtype=float).ravel()
    sigma = np.maximum(np.asarray(uncertainties, dtype=float).ravel(), _SIGMA_MIN)
    if pred.size != truth.size or pred.size != sigma.size or pred.size == 0:
        raise InvariantViolation(("diagram arrays have incompatible lengths",))
    if levels is None:
        targets = np.linspace(0.50, 0.99, 20)
    else:
        targets = np.asarray(levels, dtype=float).ravel()
    scores = np.abs(truth - pred) / sigma
    reference = (
        scores
        if scores_calibration is None
        else np.asarray(scores_calibration, dtype=float).ravel()
    )
    _check_diagram_inputs(targets, reference)
    n_reference = int(reference.size)
    lines: list[list[float]] = []
    for gamma in targets:
        alpha = 1.0 - float(gamma)
        if math.ceil((n_reference + 1) * (1.0 - alpha)) > n_reference:
            lines.append([float(gamma), float("nan")])  # documented: n too small
            continue
        q_hat = conformal_quantile(reference, alpha)
        empirical = float(np.mean(scores <= q_hat))
        lines.append([float(gamma), empirical])
    return np.asarray(lines, dtype=float)


@renamed_parameters({"degres": "degrees", "n_secteurs": "n_sectors"})
def stratify_by_orientation(
    degrees: np.ndarray, *, n_sectors: int = _N_SECTORS
) -> dict[int, np.ndarray]:
    """Indices per azimuth sector, for stratified coverage.

    Parameters
    ----------
    degrees : numpy.ndarray
        Azimuths in degrees.
    n_sectors : int, optional
        Number of sectors (default 8).

    Returns
    -------
    dict of int to numpy.ndarray
        Sector -> indices. Sector ``k`` covers ``[k*360/n, (k+1)*360/n[``.

    Notes
    -----
    Sectors are **edge-aligned**, not centered: sector 0 is ``[0deg, 45deg[`` and not
    the "N" compass rose ``[-22.5deg, 22.5deg[``. Two azimuths close to north (1deg
    and 359deg) therefore fall in different sectors.
    :func:`archlux.orient.circular.stratify` centers its sectors instead and names
    them ``N, NE, ...``: the two partitions are **not** interchangeable. Here only the
    partition matters (coverage by stratum), not the sector's name.
    """
    if n_sectors < 2:
        raise InvariantViolation(("n_secteurs must be >= 2",))
    angles = np.asarray(degrees, dtype=float).ravel() % 360.0
    width = 360.0 / float(n_sectors)
    bins = np.floor(angles / width).astype(int)
    bins = np.clip(bins, 0, n_sectors - 1)
    return {k: np.flatnonzero(bins == k) for k in range(n_sectors)}


ACCEPTANCE_BAND: tuple[float, float] = (0.86, 0.94)
"""Two-sided acceptance band of the empirical coverage at ``alpha = 0.10``, fixed a priori."""


@dataclass(frozen=True, slots=True)
class CoverageReport:
    """Empirical coverage of conformal intervals on a sample, and how wide they are.

    Attributes
    ----------
    n : int
        Sample size.
    coverage : float
        Share of truths inside ``[borne_inf, borne_sup]``.
    mean_width : float
        Mean interval width, in the unit of the indicator.
    target_std : float
        Standard deviation of the truths (``ddof=1``): an interval wider than this says
        less than "somewhere in the usual range" (PLAN.md phase 2, J5).
    alpha : float
        Level of the calibrator the intervals came from.
    coverage_low, coverage_high : float
        Clopper-Pearson 95 % interval of ``coverage`` (``ARCHITECTURE.md`` §7: a metric
        is never a bare scalar). It is about this sample only, given the calibration.
    """

    n: int
    coverage: float
    mean_width: float
    target_std: float
    coverage_low: float
    coverage_high: float
    alpha: float = 0.10

    def within(self, band: tuple[float, float] | None = None) -> bool:
        """Two-sided acceptance: coverage inside ``band``, bounds included.

        Over-coverage is as much a calibration failure as under-coverage: an interval
        that covers 99 % when 90 % is announced is too wide to say anything.

        Parameters
        ----------
        band : tuple of float, optional
            ``(low, high)``. Default :data:`ACCEPTANCE_BAND`, which was fixed a priori
            for ``alpha = 0.10`` only: at any other level the band must be given.

        Returns
        -------
        bool
            ``low <= coverage <= high``.

        Raises
        ------
        InvariantViolation
            If ``band`` is not ``0 <= low <= high <= 1``, or if it is omitted while the
            report was computed at another level than ``alpha = 0.10``.
        """
        if band is None:
            if not math.isclose(self.alpha, 0.10):
                raise InvariantViolation(
                    (f"no default acceptance band at alpha={self.alpha}: pass band=",)
                )
            band = ACCEPTANCE_BAND
        low, high = band
        if not 0.0 <= low <= high <= 1.0:
            raise InvariantViolation((f"invalid acceptance band: {band}",))
        return low <= self.coverage <= high

    @property
    def width_over_std(self) -> float:
        """Mean width in units of the target spread; ``inf`` for a constant target.

        Returns
        -------
        float
            Mean width divided by the standard deviation of the targets; ``inf`` for a constant
            target.
        """
        return self.mean_width / self.target_std if self.target_std > 0.0 else math.inf


def measure_coverage(
    calibrator: ConformalCalibrator,
    predictions: np.ndarray,
    truths: np.ndarray,
    uncertainties: np.ndarray,
    *,
    regime: Regime,
) -> CoverageReport:
    """Bound every prediction and count the truths inside (AUDIT.md M12).

    Parameters
    ----------
    calibrator : ConformalCalibrator
        Fitted calibrator.
    predictions, truths, uncertainties : numpy.ndarray
        ``mu``, the oracle value and ``sigma``, point by point (the order of
        :meth:`ConformalCalibrator.fit`), on a sample **never used for calibration**.
    regime : {"exchangeable", "selected"}
        Regime of the sample: ``"selected"`` when an optimizer chose the plans.

    Returns
    -------
    CoverageReport

    Raises
    ------
    InvariantViolation
        Arrays of different lengths, fewer than two points, a non-finite value, or an
        uncertainty that is not strictly positive (``bound`` would refuse it midway).
    """
    mu, sigma, y = (
        np.asarray(a, dtype=float).ravel() for a in (predictions, uncertainties, truths)
    )
    _check_coverage_sample(mu, sigma, y)
    bounds = [
        calibrator.bound(float(m), float(s), regime=regime) for m, s in zip(mu, sigma, strict=True)
    ]
    inside = [b.lower <= t <= b.upper for b, t in zip(bounds, y, strict=True)]
    from scipy.stats import beta  # lazy: scipy.stats costs 1.3 s at import

    k, n = int(np.sum(inside)), int(mu.size)
    return CoverageReport(
        n=n,
        coverage=k / n,
        mean_width=float(np.mean([b.upper - b.lower for b in bounds])),
        target_std=float(np.std(y, ddof=1)),
        coverage_low=float(beta.ppf(0.025, k, n - k + 1)) if k > 0 else 0.0,
        coverage_high=float(beta.ppf(0.975, k + 1, n - k)) if k < n else 1.0,
        alpha=calibrator.alpha,
    )


def _check_coverage_sample(mu: np.ndarray, sigma: np.ndarray, y: np.ndarray) -> None:
    """Refuse a sample :func:`measure_coverage` cannot bound point by point.

    Parameters
    ----------
    mu, sigma, y
        Predictions, uncertainties and truths, flattened.

    Raises
    ------
    InvariantViolation
        Different lengths, fewer than two points, a non-finite value, or an
        uncertainty that is not strictly positive.
    """
    if not mu.size == sigma.size == y.size or mu.size < 2:
        raise InvariantViolation(
            (f"need >= 2 aligned points, got {mu.size}, {sigma.size}, {y.size}",)
        )
    if not all(np.isfinite(a).all() for a in (mu, y, sigma)):
        raise InvariantViolation(("predictions, truths and uncertainties must be finite",))
    if (sigma <= 0.0).any():
        raise InvariantViolation(("every uncertainty must be strictly positive",))


__getattr__ = lazy_aliases(
    __name__,
    {
        "diagramme_fiabilite": Alias(
            reliability_diagram, "archlux.uq.reliability.reliability_diagram"
        ),
        "stratifier_par_orientation": Alias(
            stratify_by_orientation, "archlux.uq.reliability.stratify_by_orientation"
        ),
    },
)
