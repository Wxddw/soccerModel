"""Separate research arm for a full lottery board, never pooled with league proxies."""

import subprocess, json, datetime as dt, gzip
from pathlib import Path
import numpy as np
import pandas as pd
from .jc import load
from .joint import N, D, A, H, W, G, M, group, devig, aggregate, norm, seed, overflow
from .archive import read, save
from .research import evaluate, ablate, fit, policy


def board(live=False):
    inputs = []
    meta = []
    excluded = []
    for r in load(live).values():
        p = r["prices"]
        if (
            r["conflict"]
            or not live
            and r["hf"] is None
            or [len(p[n]) for n in ["nspf", "spf", "jqs", "bf", "bqc"]]
            != [3, 3, 8, 31, 9]
        ):
            excluded.append((r["fid"], "incomplete/conflict"))
            continue
        if (
            not live
            and r["league"]
            not in "英超 意甲 欧冠 德甲 西甲 欧国联 欧罗巴 日职 法甲 英冠 荷甲 澳超 亚冠 葡超 巴甲 挪超 韩职 德乙 日乙 欧协联 荷乙 瑞超 法乙 亚洲冠军乙级联赛".split()
        ):
            excluded.append((r["fid"], "competition scope"))
            continue
        assert list(p["nspf"]) == list(p["spf"]) == list("310") and list(
            p["jqs"]
        ) == list("01234567")
        assert list(p["bqc"]) == [i + "-" + j for i in "310" for j in "310"]
        get = lambda k: list(p[k].values())
        cutoff = (
            dt.datetime.now(dt.timezone.utc).isoformat()
            if live
            else r["day"] + "T00:00:00+08:00"
        )
        inputs.append(
            dict(
                cutoff=cutoff,
                id=r["id"],
                kickoff=r["kickoff"],
                line=r["line"],
                w=get("nspf"),
                j=get("spf"),
                g=get("jqs"),
                score=list(p["bf"].items()),
                hf=get("bqc"),
            )
        )
        meta.append({k: v for k, v in r.items() if k != "prices"})
    legacy = json.loads(
        subprocess.check_output(
            ["node", "models/replay.cjs"], input=json.dumps(inputs).encode()
        )
    )
    valid = []
    for i, r in enumerate(legacy):
        if "error" in r:
            excluded.append((meta[i]["fid"], r["error"]))
        else:
            valid.append(i)
    if not live:
        save("validation/jc_exclusions.json", excluded)
    print("eligible", len(valid), "excluded", len(excluded))

    def select(a):
        return [a[i] for i in valid]

    return select(inputs), pd.DataFrame(select(meta)), select(legacy)


def solve(inputs):
    # Minimize KL(q|seed) + sum KL(marginal(q)|market) via damped mirror updates.
    w, j, g = [devig([r[k] for r in inputs]) for k in ("w", "j", "g")]
    lines = np.array([r["line"] for r in inputs])
    mu = g @ np.r_[np.arange(7), 7.6]
    skew = np.clip(0.5 + 0.46 * (w[:, 0] - w[:, 2]), 0.15, 0.85)
    raw = seed(mu * skew, mu * (1 - skew), "dc", 0.03)
    tail = overflow(raw)
    prior = norm(raw)
    for i, r in enumerate(inputs):
        sc = dict(r["score"])
        idx = {k: v for v, k in enumerate(sc)}
        codes = np.array(
            [
                idx.get(f"{h}:{a}", idx["胜平负"[out] + "其它"])
                for h, a, out in zip(H, A, W)
            ]
        )
        sp = devig([list(sc.values())])[0]
        prior[i] *= (sp / np.bincount(codes, weights=prior[i]))[codes]
    q = prior.copy()
    jc = (1 - np.sign(D + lines[:, None])).astype(int)
    for it in range(200):
        jp = np.column_stack([(q * (jc == k)).sum(1) for k in range(3)])
        ratio = (
            (w / group(q, W))[:, W]
            * (g / group(q, G))[:, G]
            * np.take_along_axis(j / jp, jc, axis=1)
        )
        new = norm(q * (ratio * prior / q) ** 0.25)
        changes = abs(new - q).max(1)
        q = new
        if changes.max() < 1e-12:
            break
    if changes.max() > 1e-9:
        raise RuntimeError("projection failed")
    out = aggregate(q, None, lines)
    err = {k: abs(out[k] - v).max(1) for k, v in zip("wjg", [w, j, g])}
    return out, pd.DataFrame(
        dict(
            **err,
            raw_overflow=tail,
            TV=abs(q - prior).sum(1) * 0.5,
            conflict=np.maximum.reduce(list(err.values())) > 0.01,
            step=changes,
            iterations=it + 1,
        )
    )


def compare(live=False):
    inputs, d, old = board(live)
    lines = d.line.values
    old_q = np.array([r["q"] for r in old])
    old_tail = 1 - old_q[:, :N, :N].sum((1, 2))
    assert max(abs(old_tail)) < 1e-10
    orig = aggregate(norm(old_q[:, :N, :N].reshape(len(d), -1)), None, lines)
    np.testing.assert_allclose(
        orig["t"], np.array([[p for k, p in r["ht"]] for r in old]), atol=1e-10
    )
    fresh, err = solve(inputs)
    if live:
        return d, orig, fresh, err
    err.insert(0, "fid", d.fid)
    err.to_csv("validation/jc_residuals.csv", index=False)
    h, a = np.array([x.split(":") for x in d.ft], int).T
    s = h * N + a
    y = dict(
        w=W[s],
        j=1 - np.sign(h - a + lines),
        s=s,
        g=G[s],
        m=M[s],
        t=np.array(["胜平负".index(v[0]) * 3 + "胜平负".index(v[1]) for v in d.hf]),
    )
    a0 = evaluate(orig, y)
    # Legacy OLC can override WDL Top2, preserve original published rule.
    for i, r in enumerate(old):
        for k in ("w", "j", "g", "ht"):
            picks = r["rank"][k]
            lab = "t" if k == "ht" else k
            actual = {
                "w": "胜平负"[y["w"][i]],
                "j": "让" + "胜平负"[y["j"][i]],
                "g": str(y["g"][i]) if y["g"][i] < 7 else "7+",
                "ht": d.hf[i],
            }[k]
            for n in range(1, 1 + (3 if k == "g" else 2)):
                a0.loc[i, lab + "_top" + str(n)] = int(actual in picks[:n])
    a1 = evaluate(fresh, y)
    print(pd.DataFrame({"R6321": a0.mean(), "JC_soft": a1.mean()}))
    with open(".cache/jc.pkl", "wb") as f:
        import pickle

        pickle.dump((d, orig, fresh, y, a0, a1, [r["rank"] for r in old]), f)
    return d, orig, fresh, err


def snapshot(out, i):
    return {
        k: dict(
            p=v[i].tolist(),
            rank=np.argsort(-v[i], kind="stable")[
                : {"s": 5, "g": 3}.get(k, 2)
            ].tolist(),
        )
        for k, v in out.items()
    }


def freeze():
    file = Path("data/frozen_snapshots/20261214.json.gz")
    file.parent.mkdir(exist_ok=True)
    if file.exists():
        raise FileExistsError(file)
    d, orig, fresh, err = compare(True)
    assert len(d) == 6
    store = []
    for i, r in d.iterrows():
        store.append(
            dict(
                track="JC_soft",
                fixture=r.fid,
                id=r.id,
                home=r.home,
                away=r.away,
                line=r.line,
                kickoff=r.kickoff,
                base=snapshot(orig, i),
                shadow=snapshot(fresh, i),
                projection=err.iloc[i].to_dict(),
            )
        )
    df = pd.read_pickle(".cache/features.pkl")
    tr = df[
        (df.Date >= policy["warmup_end_exclusive"]) & (df.Date < policy["holdout"][0])
    ]
    te = df[df.tier == "future"]
    p = fit(tr, te)
    g = ablate(p, read("experiments/locked.json"))
    old = aggregate(*g["A"])
    new = aggregate(*g["L"])
    for i, r in enumerate(te.itertuples()):
        ts = pd.Timestamp(str(r.Date.date()) + " " + r.Time, tz="Europe/London")
        store.append(
            dict(
                track="league",
                fixture=r.key,
                home=r.HomeTeam,
                away=r.AwayTeam,
                kickoff=ts.isoformat(),
                base=snapshot(old, i),
                shadow=snapshot(new, i),
                independent_w=p["outcome"]["independent"][i].tolist(),
            )
        )
    now = dt.datetime.now(dt.timezone.utc)
    assert all(pd.Timestamp(v["kickoff"]) > now for v in store)
    data = dict(
        frozen_utc=now.isoformat(),
        FR=1,
        production=False,
        formal_core=[],
        stake=0,
        rows=store,
    )
    with gzip.open(file, "xt", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False)
    print(len(store), now)


if __name__ == "__main__":
    import sys

    if "freeze" in sys.argv:
        freeze()
    else:
        compare()
