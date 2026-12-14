"""Diagnostics only; never alter locked choices or freeze."""

import pickle
import pandas as pd
import numpy as np
from sklearn.linear_model import PoissonRegressor
from sklearn.preprocessing import StandardScaler
from .archive import read, save
from .analysis import holm, top, hit
from .research import targets, ablate, market, score
from .joint import aggregate, rates, seed, norm, G, H, A, D


def xg():
    d = pd.read_pickle(".cache/features.pkl")
    d = d[(d.tier == "B") & (d.Date >= "2026-07-01")]
    # Selection by earlier xG availability only.
    d = d[(d.lag_h_xg20_n >= 3) & (d.lag_a_xg20_n >= 3)]
    tr = d[d.Date < "2026-11-01"]
    te = d[d.Date >= "2026-11-01"]
    out = []
    params = {}
    for w in (0, 5, 10, 20, 40):
        cols = [k for k in d if k.startswith("lag_") and ("_xg" + str(w) + "_") in k]
        pred = []
        for i, name in enumerate(("FTHG", "FTAG")):
            offset = rates(*market(tr))[i]
            test = rates(*market(te))[i]
            if w:
                z = StandardScaler().fit(tr[cols])
                model = PoissonRegressor(alpha=3).fit(
                    z.transform(tr[cols]), tr[name] / offset, sample_weight=offset
                )
                test = test * model.predict(z.transform(te[cols])).clip(0.7, 1.4)
                params[name + str(w)] = [
                    cols,
                    z.mean_.tolist(),
                    z.scale_.tolist(),
                    model.coef_.tolist(),
                    model.intercept_,
                ]
            pred.append(test)
        q = norm(seed(*pred))
        out.append(
            dict(
                window=w,
                train=len(tr),
                eval=len(te),
                **{k: r.mean() for k, r in score(q, targets(te)["s"]).items()},
            )
        )
    print(out)
    pd.DataFrame(out).to_csv("experiments/xg.csv", index=False)
    save("experiments/xg_weights.json", params)


def extra():
    with open(".cache/test.pkl", "rb") as f:
        d, p = pickle.load(f)
    y = targets(d)
    arms = ablate(p, read("experiments/locked.json"))
    a, b = [aggregate(*arms[k]) for k in "AL"]
    res = []
    candidates = []
    for name, o in [("A", a), ("L", b)]:
        raw = o["w"]
        order = np.argsort(-raw.round(9), kind="stable")
        for n in (1, 2):
            tie = (
                abs(
                    np.take_along_axis(raw, order, axis=1)[:, n - 1]
                    - np.take_along_axis(raw, order, axis=1)[:, n]
                )
                < 1e-9
            )
            res.append(
                dict(
                    arm=name,
                    metric="wdl_top" + str(n),
                    ties=int(tie.sum()),
                    hits=int(hit(order[:, :n], y["w"]).sum()),
                    n=len(raw),
                )
            )
        candidates.append(hit(order[:, :1], y["w"]))
    print(res)
    save("validation/numerical_ties.json", res)
    # Calibration and error breakdown for all prespecified score families.
    rows = []
    for k, pr in [("A", a), ("L", b)]:
        q = pr["s"]
        pairs = np.sort([H, A], axis=0)
        for i, j in [
            (0, 0),
            (0, 1),
            (1, 1),
            (0, 2),
            (1, 2),
            (2, 2),
            (0, 3),
            (1, 3),
            (2, 3),
            (3, 3),
            (0, 4),
        ]:
            mask = ((pairs[0] == i) & (pairs[1] == j)) if j != 4 else (abs(D) >= 4)
            obs = mask[y["s"]]
            rows.append(
                dict(
                    arm=k,
                    family=f"{i}:{j}" if j != 4 else "4+ margin",
                    actual=obs.sum(),
                    expected=(q @ mask).sum(),
                    top3_family=mask[top(q, 3)][obs].any(1).sum(),
                    exact=hit(top(q, 3), y["s"])[obs].sum(),
                )
            )
        for name, mask in [
            ("home_blank", H == 0),
            ("away_blank", A == 0),
            ("both_blank", G == 0),
            ("G4", G == 4),
            ("G5", G == 5),
            ("G6", G == 6),
            ("G7+", G == 7),
        ]:
            obs = mask[y["s"]]
            rows.append(
                dict(
                    arm=k,
                    family=name,
                    actual=obs.sum(),
                    expected=(q @ mask).sum(),
                    top3_family=mask[top(q, 3)][obs].any(1).sum(),
                    exact=hit(top(q, 3), y["s"])[obs].sum(),
                )
            )
    pd.DataFrame(rows).to_csv("validation/families.csv", index=False)
    # Avoid a resolution floor under Holm for many comparisons; preserve the first run as well.
    for label in ("league", "jc"):
        if label == "league":
            from .research import evaluate

            r = {k: evaluate(aggregate(*val), y) for k, val in arms.items()}
            picks = top(a["s"], 20)
            fam = np.array(
                [
                    f"{min(h, v)}_{max(h, v)}" if abs(h - v) < 4 else "large"
                    for h, v in zip(H, A)
                ]
            )
            j = r["A"].copy()
            hits = []
            for rank, t in zip(picks, y["s"]):
                vals = {}
                for i in rank:
                    vals.setdefault(fam[i], i)
                hits.append(int(t in list(vals.values())[:3]))
            j["s_top3"] = hits
            r["J"] = j
            day = d.Date.to_numpy()
        else:
            with open(".cache/jc.pkl", "rb") as f:
                jd, _, _, _, ja, jb, _ = pickle.load(f)
            r = dict(R6321=ja, JC_soft=jb)
            day = jd.day.values
        base = next(iter(r.values()))
        table = pd.concat({k: v - base for k, v in list(r.items())[1:]}, axis=1)
        labels, idx = np.unique(day, return_inverse=True)
        counts = np.bincount(idx)
        blocks = table.groupby(idx).sum().values
        delta = table.mean().values
        exceed = np.zeros_like(delta)
        rng = np.random.default_rng(6324)
        for _ in range(100):
            mult = rng.multinomial(
                len(counts), np.ones(len(counts)) / len(counts), 1000
            )
            samples = (mult @ blocks) / (mult @ counts)[:, None]
            exceed += (abs(samples - delta) >= abs(delta) - 1e-15).sum(0)
        tt = table.columns.to_frame(index=False, name=["model", "metric"])
        tt["p"] = (exceed + 1) / 100001
        tt["delta"] = delta
        final = holm(tt)
        final.to_csv("validation/" + label + "_holm100k.csv", index=False)
        print(final.head(10))


if __name__ == "__main__":
    xg()
    extra()
