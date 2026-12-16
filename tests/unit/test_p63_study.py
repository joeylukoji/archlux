"""6.3 study pieces on synthetic apartments: no corpus (PLAN.md 6.3)."""

from __future__ import annotations

import numpy as np
import pytest

from archlux.bench.p63_study import (
    MODELS,
    RoomTable,
    build_table,
    cap_splits,
    cluster_bootstrap,
    fit_and_predict,
    score,
)
from archlux.data.sd_rooms import SDApartment
from archlux.light.room_model import PerceptronConfig
from archlux.types import Opening, Orientation, Room, Wall

FAST = PerceptronConfig(hidden=6, epochs=20, batch=64)


def _apartment(k: int, rng: np.random.Generator) -> SDApartment:
    w1, w2 = rng.uniform(2.0, 6.0, size=2)
    rooms = (
        Room(id="r0", type="room", x=0.0, y=0.0, w=w1, h=4.0),
        Room(id="r1", type="room", x=w1, y=0.0, w=w2, h=3.0),
    )
    wall = Wall(id="w0", a=(0.5, 0.0), b=(1.5, 0.0))
    return SDApartment(
        id=f"a{k}",
        site_id=f"s{k // 3}",
        area_ids=("1", "2"),
        rooms=rooms,
        walls=(wall,),
        openings=(Opening(id="o0", wall_id="w0", s=0.5, relative_width=1.0),),
        orientation=Orientation(deg=float(rng.uniform(0, 360))),
    )


def _corpus(n: int = 60) -> tuple[list[SDApartment], dict[tuple[str, str], tuple[float, float]]]:
    rng = np.random.default_rng(0)
    apartments = [_apartment(k, rng) for k in range(n)]
    labels = {}
    for a in apartments:
        # Room 1 has the window: brighter. Room 2 (unlabelled for every 4th apartment).
        labels[(a.id, "1")] = (2.0 + 0.1 * a.rooms[0].area + rng.normal(0, 0.1), 1.0)
        if int(a.id[1:]) % 4:
            labels[(a.id, "2")] = (0.5 + 0.05 * a.rooms[1].area + rng.normal(0, 0.1), 1.0)
    return apartments, labels


def test_build_table_keeps_only_labelled_rooms_with_their_keys() -> None:
    apartments, labels = _corpus()
    table = build_table(apartments, labels)
    assert len(table) == len(labels)
    assert table.features.shape[0] == len(table)
    first = table.apartment.tolist().index("a0")
    assert (table.site[first], table.room[first]) == ("s0", "1")
    assert table.area[first] == pytest.approx(apartments[0].rooms[0].area)
    assert np.all(np.isfinite(table.analytic))


def test_cap_splits_reaches_the_test_count_and_keeps_proportions() -> None:
    apartments, _ = _corpus(90)
    rooms = dict.fromkeys((a.id for a in apartments), 2)
    train, calib, test = apartments[:54], apartments[54:72], apartments[72:]
    capped = cap_splits(
        (train, calib, test), rooms, min_test_rooms=12, proportions=(2, 1, 1), seed=0
    )
    n_test = sum(rooms[a.id] for a in capped[2])
    assert n_test >= 12
    assert len(capped[0]) >= 2 * len(capped[2]) - 3  # whole sites: up to one site over
    assert {a.site_id for a in capped[2]} <= {a.site_id for a in test}


def test_cap_splits_keeps_everything_when_the_test_split_is_too_small() -> None:
    apartments, _ = _corpus(30)
    rooms = dict.fromkeys((a.id for a in apartments), 2)
    splits = (apartments[:18], apartments[18:24], apartments[24:])
    capped = cap_splits(splits, rooms, min_test_rooms=10**6, proportions=(2, 1, 1), seed=0)
    assert [len(s) for s in capped] == [len(s) for s in splits]


def test_fit_and_predict_returns_every_model_and_a_varying_sigma() -> None:
    apartments, labels = _corpus()
    table = build_table(apartments, labels)
    train = table.select(np.arange(len(table)) < 60)
    test = table.select(np.arange(len(table)) >= 60)
    predictions = fit_and_predict(train, test, seed=17, config=FAST, n_members=3)
    assert tuple(predictions) == MODELS
    for values in predictions.values():
        assert values.mean.shape == (len(test),)
    sigma = predictions["ensemble"].sigma
    assert sigma is not None and float(np.ptp(sigma)) > 0.0
    rho = score(predictions["floor area alone"].mean, test.target)["rho"]
    assert rho > 0.0


def test_score_leaves_rho_undefined_for_a_constant() -> None:
    metrics = score(np.ones(5), np.arange(5.0))
    assert np.isnan(metrics["rho"])
    assert metrics["mae"] == pytest.approx(1.4)


def test_cluster_bootstrap_brackets_the_point_estimate_and_is_seeded() -> None:
    rng = np.random.default_rng(1)
    target = rng.normal(size=200)
    sites = np.repeat(np.arange(40), 5).astype(str)
    good = target + rng.normal(0, 0.3, size=200)
    bad = target + rng.normal(0, 3.0, size=200)
    pair = [("good", "bad")]
    out = cluster_bootstrap(
        {"good": good, "bad": bad}, target, sites, n=200, seed=3, differences=pair
    )
    assert out["good"]["rho"].low <= out["good"]["rho"].value <= out["good"]["rho"].high
    assert out["good"]["rho"].low > out["bad"]["rho"].high
    again = cluster_bootstrap(
        {"good": good, "bad": bad}, target, sites, n=200, seed=3, differences=pair
    )
    assert again["good"]["rho"] == out["good"]["rho"]
    diff = out["good - bad"]["rho"]
    assert diff.low > 0.0


def test_room_table_select_is_a_row_mask() -> None:
    apartments, labels = _corpus()
    table: RoomTable = build_table(apartments, labels)
    sub = table.select(table.site == "s0")
    assert set(sub.site.tolist()) == {"s0"}
