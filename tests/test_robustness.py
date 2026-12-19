"""Cluster-aware helpers: the design effect and the paired cluster bootstrap."""

import numpy as np
import pytest

from archlux.bench.robustness import cluster_difference, design_effect


def test_design_effect_is_one_without_clustering() -> None:
    rng = np.random.default_rng(0)
    y = rng.random(2000) < 0.4
    clusters = [str(i // 2) for i in range(2000)]
    assert design_effect(y, clusters) == pytest.approx(1.0, abs=0.3)


def test_design_effect_grows_when_clusters_are_homogeneous() -> None:
    clusters = [str(i // 10) for i in range(1000)]
    y = [(i // 10) % 2 == 0 for i in range(1000)]
    assert design_effect(y, clusters) > 5.0


def test_cluster_difference_recovers_a_constant_gap() -> None:
    clusters = [str(i // 4) for i in range(200)]
    first = [True] * 200
    second = [i % 2 == 0 for i in range(200)]
    diff, low, high = cluster_difference(first, second, clusters, seed=1, n_replications=500)
    assert diff == pytest.approx(0.5)
    assert low <= diff <= high
