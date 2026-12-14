import json, gzip
import numpy as np
import pytest
import pandas as pd
from models.data import clean
from models.features import features
from models.joint import (
    N,
    O,
    seed,
    norm,
    check,
    devig,
    overflow,
    ipf,
    group,
    aggregate,
    handicap,
    transition,
)
from models.controls import lineup, event_groups
from models.research import score
from models.archive import read


def fixture():
    return pd.DataFrame(
        [
            dict(
                Date=pd.Timestamp("2025-01-01") + pd.Timedelta(days=i),
                key=str(i),
                tier="B",
                Div="A",
                Time="10:00",
                HomeTeam="home",
                AwayTeam="away",
                FTHG=2,
                FTAG=1,
                HTHG=0,
                HTAG=1,
                FTR="H",
                HTR="A",
                HS=11,
                AS=9,
                HST=5,
                AST=2,
                HC=2,
                AC=1,
                HxG=1.0,
                AxG=0.8,
                AvgH=2.0,
                AvgD=3.0,
                AvgA=3.0,
                **{"Avg>2.5": 2.0, "Avg<2.5": 1.9},
            )
            for i in range(3)
        ]
    )


def test_duplicates_invalid_ht_and_missing_odds():
    d = fixture()
    d.loc[1, "HTHG"] = 4
    d.loc[2, "AvgH"] = np.nan
    t, n = clean(pd.concat([d, d.iloc[:1]]))
    assert n == 2 and list(t.tier) == list("DDCD")


def test_temporal_leakage():
    d = fixture()
    d.loc[1, "Date"] = d.loc[0, "Date"]
    a = features(d)
    d.loc[0, ["FTHG", "HS", "HxG"]] = [4, 18, 8]
    b = features(d)
    np.testing.assert_equal(a.values[:2], b.values[:2])
    assert not np.allclose(a.values[2], b.values[2])
    d.loc[:, "AvgH"] = 12.0
    np.testing.assert_equal(b.values, features(d).values)


@pytest.mark.parametrize("how", ["inverse", "power", "or", "shin"])
def test_devig(how):
    p = devig([[2, 3, 4], [3, 3, 3]], how)
    check(p)
    np.testing.assert_allclose(p[1], 1 / 3)
    with pytest.raises(ValueError):
        devig([[0, 3, 2]], how)


@pytest.mark.parametrize(
    "kind,v", [("pois", 0), ("zip", 0.03), ("biv", 0.05), ("nb", 20), ("dc", 0.03)]
)
def test_gs(kind, v):
    raw = seed(np.array([1.6, 3.9]), np.array([0.9, 1.1]), kind, v)
    assert max(overflow(raw)) < 1e-5
    q = norm(raw)
    w = devig([[2, 3, 4], [1.2, 7, 12]])
    o = devig([[2, 2], [1.4, 3]])
    new = ipf(q, w, o)
    scores = aggregate(new, transition(fixture()), [-1, 1])
    np.testing.assert_allclose(scores["w"], w, atol=1e-9)
    np.testing.assert_allclose(group(new, O), o)
    assert scores["g"][1, -1] > 0
    assert scores["m"].shape == (2, 9)


def test_handicap():
    q = np.eye(N * N)[[2 * N + 1, 1, 0, 6 * N + 1, 2]]
    assert np.array_equal(handicap(q, [-1, 1, -1, -2, 1]).argmax(1), [1, 1, 2, 0, 2])
    with pytest.raises(ValueError):
        handicap(q, 0.5)
    with pytest.raises(ValueError):
        handicap(q, 4)


def test_exact_scores_high_tail():
    q = np.eye(N * N)[[0, 1, 6, 7, 6 * N + 5]]
    p = aggregate(q)
    assert p["g"].argmax(1).tolist() == [0, 1, 6, 7, 7]
    np.testing.assert_allclose(p["t"].reshape(-1, 3, 3).sum(1), p["w"])


def test_negative_or_nan():
    for val in (-1, np.nan, np.inf):
        with pytest.raises(ValueError):
            check(np.array([[val, 1 - val]]))


def test_independent_time_gate():
    a = "2026-01-01T00:00:00+00:00"
    b = "2026-01-01T01:00:00+00:00"
    player = dict(
        id="p",
        source="s",
        role="GK",
        confirmed=True,
        published=a,
        observed=a,
        normal_min=90,
        expected_min=0,
        recovery=1,
        fit=1,
        fatigue=0,
        cohesion=0.5,
    )
    for k in ["attack", "defence", "keeper", "midfield", "subs"]:
        player[k] = 1
        player["replacement_" + k] = 0.5
    assert lineup([player], a, b)["keeper"] == -0.5
    for group0 in [
        [],
        [player, player],
        [dict(player, observed=b)],
        [dict(player, actual_minutes=10)],
    ]:
        with pytest.raises(ValueError):
            lineup(group0, a, b)


def test_event_unknown():
    e = event_groups(pd.DataFrame({"red": [0, 1, 1], "penalty": [0, None, 1]}))
    assert sum(e["clean"]) == 0 and sum(e["multiple"]) == 1 and sum(e["all"]) == 3


def test_holdout_and_freeze():
    policy = read("config/validation_policy.json")
    assert policy["validation_folds"][-1] == policy["holdout"][0]
    assert pd.Timestamp(read("experiments/weights.json")["cutoff"]) < pd.Timestamp(
        policy["holdout"][0]
    )
    snap = json.load(gzip.open("data/frozen_snapshots/20261214.json.gz"))
    assert len(snap["rows"]) == 15 and not snap["formal_core"]
    for r in snap["rows"]:
        assert pd.Timestamp(snap["frozen_utc"]) < pd.Timestamp(r["kickoff"])
        for model in ["base", "shadow"]:
            pr = r[model]
            out = aggregate(np.array([pr["s"]["p"]]), None, r.get("line"))
            for k, v in out.items():
                np.testing.assert_allclose(v[0], pr[k]["p"], atol=1e-9)


@pytest.mark.parametrize("tag,n", [("league", 3917), ("jc", 308)])
def test_read_back(tag, n):
    arr = np.load("validation/" + tag + "_joint.npz", allow_pickle=False)
    ledger = pd.read_csv("validation/" + tag + "_matches.csv.gz", dtype={"key": str})
    assert len(arr["key"]) == len(ledger) == n and np.array_equal(
        arr["key"], ledger.key
    )
    for m, c in [("base", "base"), ("shadow", "new")]:
        q = arr[m]
        check(q)
        res = score(q, ledger.s_actual.values)
        np.testing.assert_allclose(res["ll"], ledger[c + "_s_ll"])
        np.testing.assert_equal(res["top3"], ledger[c + "_s_top3"].values)


def test_chat_tables():
    t = pd.read_csv("validation/1213.csv")
    assert len(t) == 20 and t.wdl_single.sum() == 4 and t.hcp_double.sum() == 18
    assert t.loc[t.group == "late", "score_top3"].sum() == 2
    assert pd.read_csv("validation/1638.csv").score_top3.sum() == 3


def test_settlement_checks():
    from models.settlement import settle

    snap = json.load(gzip.open("data/frozen_snapshots/20261214.json.gz"))
    r = snap["rows"][0]
    # Isolated synthetic outcome tests. No persisted result or changes to the snapshot.
    result = {k: r[k] for k in ["track", "fixture", "home", "away", "kickoff"]}
    result.update(
        line=str(r["line"]),
        home90="1",
        away90="0",
        home45="0",
        away45="0",
        basis="90+stoppage",
        verified_at="2026-12-16T00:00:00Z",
        source="https://example.invalid/",
    )
    assert len(settle(snap, [result])["pending"]) == 14
    for batch in [
        [result, result],
        [dict(result, basis="extra")],
        [dict(result, verified_at=snap["frozen_utc"])],
        [dict(result, line="0")],
    ]:
        with pytest.raises(ValueError):
            settle(snap, batch)
