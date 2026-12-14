"""Paired inference, class diagnostics and complete candidate-change ledger."""

import pickle
import pandas as pd
import numpy as np
from scipy.stats import binomtest
from .research import read, ablate, targets, evaluate, score, policy, cfg
from .joint import aggregate, H, A, N, D, W, G


def top(p, k):
    return np.argsort(-p, kind="stable")[:, :k]


def hit(idx, y):
    return (idx == y[:, None]).any(1)


def holm(table):
    d = table.sort_values("p").copy()
    d["holm"] = np.minimum(
        1, np.maximum.accumulate(d.p.values * np.arange(len(d), 0, -1))
    )
    return d


def paired(day, frames):
    tab = []
    labels, idx = np.unique(day, return_inverse=True)
    count = np.bincount(idx)
    rng = np.random.default_rng(cfg["seed"])
    boot = rng.multinomial(
        len(count), np.ones(len(count)) / len(count), cfg["bootstrap"]
    )

    def summarize(data):
        by = pd.DataFrame(data).groupby(idx).sum().values
        sim = (boot @ by) / (boot @ count)[:, None]
        return np.quantile(sim, [0.025, 0.975], axis=0), sim

    ref = next(iter(frames.values()))
    ref_ci, _ = summarize(ref)
    for model, d in list(frames.items())[1:]:
        ci, _ = summarize(d)
        diff = d - ref
        bounds, sim = summarize(diff)
        for i, k in enumerate(d.columns):
            delta = diff[k].mean()
            # Paired, null-centered bootstrap by day.
            pv = (1 + (abs(sim[:, i] - delta) >= abs(delta) - 1e-15).sum()) / (
                len(sim) + 1
            )
            tab.append(
                dict(
                    model=model,
                    metric=k,
                    n=len(d),
                    base=ref[k].mean(),
                    base_low=ref_ci[0, i],
                    base_high=ref_ci[1, i],
                    value=d[k].mean(),
                    low=ci[0, i],
                    high=ci[1, i],
                    delta=delta,
                    delta_low=bounds[0, i],
                    delta_high=bounds[1, i],
                    p=pv,
                )
            )
    return holm(pd.DataFrame(tab))


def diagnostics(tag, groups, y):
    bins = []
    curve = []
    path = []
    for name, ps in groups.items():
        for k, p in ps.items():
            target = y[k]
            rank = top(p, 3)
            for i in range(p.shape[1]):
                actual = target == i
                sel = rank[:, 0] == i
                in3 = hit(rank, np.full(len(p), i))
                prob = p[:, i]
                bins.append(
                    dict(
                        arm=name,
                        market=k,
                        label=f"{i // N}:{i % N}" if k == "s" else i,
                        n=actual.sum(),
                        pred=prob.mean(),
                        freq=actual.mean(),
                        bias=prob.mean() - actual.mean(),
                        brier=((prob - actual) ** 2).mean(),
                        top1=sel.sum(),
                        top3=in3.sum(),
                        recall1=sel[actual].mean() if actual.any() else None,
                        recall3=in3[actual].mean() if actual.any() else None,
                        precision=actual[sel].mean() if sel.any() else None,
                    )
                )
                if k == "s" and max(prob) < 0.01:
                    continue
                for b in np.unique((prob * 10).astype(int)):
                    mask = (prob * 10).astype(int) == b
                    curve.append(
                        dict(
                            arm=name,
                            market=k,
                            label=i,
                            decile=b,
                            n=mask.sum(),
                            p=prob[mask].mean(),
                            freq=actual[mask].mean(),
                        )
                    )
        ht, ft = y["t"] // 3, y["t"] % 3
        for desc, mask in {
            "turn": ht != ft,
            "equalizer": (ht != 1) & (ft == 1),
            "reversal": abs(ht - ft) == 2,
            "draw": (ht == 1) & (ft == 1),
            "hold": (ht == ft) & (ht != 1),
            "break": (ht == 1) & (ft != 1),
        }.items():
            path.append(
                dict(
                    arm=name,
                    event=desc,
                    n=mask.sum(),
                    recall=hit(top(ps["t"], 2), y["t"])[mask].mean(),
                )
            )
    for f, arr in [("classes", bins), ("curves", curve), ("transitions", path)]:
        pd.DataFrame(arr).to_csv(f"validation/{tag}_{f}.csv", index=False)


def cps(tag, ids, p0, p1, y):
    # One slot at a time, greatest advantage over last incumbent. No fresh independent evidence.
    rows = []
    ledger = []
    for k, n in [("w", 2), ("j", 2), ("g", 3), ("s", 3), ("t", 2)]:
        if k not in p0:
            continue
        old = top(p0[k], n)
        new = top(p1[k], n)
        orig = hit(old, y[k])
        pool = p1[k].copy()
        np.put_along_axis(pool, old, -1, axis=1)
        alt = pool.argmax(1)
        ix = np.arange(len(alt))
        gap = 100 * (p1[k][ix, alt] - p1[k][ix, old[:, -1]])
        for i in ix:
            ledger.append(
                dict(
                    id=ids[i],
                    market=k,
                    original=old[i].tolist(),
                    new=new[i].tolist(),
                    alternative=alt[i],
                    advantage_pp=gap[i],
                    tie=abs(gap[i]) < 1e-10,
                    evidence_families=0,
                    reason="model_change_only",
                    original_hit=orig[i],
                    if_swapped=bool(y[k][i] in [*old[i, :-1], alt[i]]),
                )
            )
        for threshold in policy["cps_pp"]:
            mask = gap >= threshold
            trial = old.copy()
            trial[mask, -1] = alt[mask]
            after = hit(trial, y[k])
            win = (after & ~orig).sum()
            loss = (orig & ~after).sum()
            rows.append(
                dict(
                    market=k,
                    pp=threshold,
                    n=len(alt),
                    swaps=mask.sum(),
                    old=orig.sum(),
                    new=after.sum(),
                    gain=win,
                    harm=loss,
                    net=win - loss,
                    p=binomtest(int(win), int(win + loss)).pvalue if win + loss else 1,
                )
            )
    holm(pd.DataFrame(rows)).to_csv("validation/" + tag + "_cps.csv", index=False)
    pd.DataFrame(ledger).to_csv(
        "validation/" + tag + "_changes.csv.gz",
        index=False,
        compression={"method": "gzip", "mtime": 0},
    )


def ledger(tag, ids, day, y, old, new, first, last, legacy=None):
    # Store full matrices separately for exact replay. No raw feed or bulk odds.
    out = dict(key=ids, date=day, actual_score=[f"{i // N}:{i % N}" for i in y["s"]])
    for k, t in y.items():
        out[k + "_actual"] = t
        for name, pr in [("base", old), ("shadow", new)]:
            out[name + "_" + k + "_rank"] = top(
                pr[k], {"s": 5, "g": 3}.get(k, 2)
            ).tolist()
            out[name + "_" + k + "_p"] = (
                pr[k].round(9).tolist() if k != "s" else pr[k][np.arange(len(ids)), t]
            )
            if k == "s":
                best = pr[k].argmax(1)
                out[name + "_wdl_conflict"] = W[best] != pr["w"].argmax(1)
                out[name + "_goal_conflict"] = G[best] != pr["g"].argmax(1)
                out[name + "_olc_watch"] = (
                    (best == N + 1)
                    & (abs(pr["w"][:, 0] - pr["w"][:, 2]) <= 0.05)
                    & (pr["w"].argmin(1) == 1)
                )
    if legacy is not None:
        for key in ("w", "j", "ht", "g"):
            out["published_rule_" + key] = [v[key] for v in legacy]
    df = pd.concat(
        [
            pd.DataFrame(out),
            first.add_prefix("base_"),
            last.add_prefix("new_"),
            (last - first).add_prefix("delta_"),
        ],
        axis=1,
    )
    df.to_csv(
        "validation/" + tag + "_matches.csv.gz",
        index=False,
        compression={"method": "gzip", "mtime": 0},
    )
    np.savez_compressed(
        "validation/" + tag + "_joint.npz",
        key=np.array(ids, dtype=str),
        base=old["s"],
        shadow=new["s"],
    )


def compare(tag, ids, day, y, p0, p1, r0, r1, legacy=None):
    print(tag, len(ids))
    diagnostics(tag, {"A": p0, "L": p1}, y)
    ledger(tag, ids, day, y, p0, p1, r0, r1, legacy)
    cps(tag, ids, p0, p1, y)


def holdout():
    with open(".cache/test.pkl", "rb") as f:
        d, p = pickle.load(f)
    choice = read("experiments/locked.json")
    y = targets(d)
    arms = ablate(p, choice)
    p0, p1 = [aggregate(*arms[k]) for k in "AL"]
    scores = {k: evaluate(aggregate(*v), y) for k, v in arms.items()}
    r0, r1 = scores["A"], scores["L"]
    family = np.array(
        [
            f"{min(h, a)}_{max(h, a)}" if abs(h - a) < 4 else "large"
            for h, a in zip(H, A)
        ]
    )
    picks = top(p0["s"], 20)
    diverse = []
    for rank in picks:
        selected = []
        for i in rank:
            if family[i] not in family[selected]:
                selected.append(i)
            if len(selected) == 3:
                break
        diverse.append(selected)
    j = r0.copy()
    j["s_top3"] = hit(np.array(diverse), y["s"]).astype(int)
    scores["J"] = j
    paired(d.Date.values, scores).to_csv("validation/paired.csv", index=False)
    compare("league", d.key.values, d.Date.values, y, p0, p1, r0, r1)
    table = []
    tracks = {"key": d.key.values}
    for name, vals in [("w", p["outcome"]), ("s", p["gs"]), ("g", p["cal"])]:
        for k, v in vals.items():
            table.append(
                dict(
                    market=name,
                    variant=k,
                    n=len(d),
                    **{m: t.mean() for m, t in score(v, y[name]).items()},
                )
            )
            if name == "w":
                tracks[k] = v.tolist()
    pd.DataFrame(table).to_csv("validation/challengers.csv", index=False)
    pd.DataFrame(tracks).to_csv(
        "validation/outcome.csv.gz",
        index=False,
        compression={"method": "gzip", "mtime": 0},
    )
    regime = p["gate"] @ np.array(p["weights"]["regime_multipliers"])
    env = np.digitize(regime, np.array([0.80, 0.90, 1.05, 1.15, 1.30]))
    win = p0["w"].max(1)
    h, a = d.FTHG.values, d.FTAG.values
    factors = dict(
        league=d.Div.values,
        month=d.Date.dt.month.values,
        regime=env,
        team_home=d.HomeTeam.values,
        team_away=d.AwayTeam.values,
        red=(d.HR + d.AR).values,
        complete=(d.lag_h_fin10_n + d.lag_a_fin10_n >= 20).values,
        favorite=np.digitize(win, [0.4, 0.5, 0.6, 0.7]),
        conflict=p0["w"].argmax(1) != p["outcome"]["independent"].argmax(1),
        asymmetric=np.abs(p0["s"] @ D) > 1,
        mutual=p0["s"] @ ((H > 0) & (A > 0)) > 0.6,
        collapse=p0["s"] @ (abs(D) >= 3) > 0.25,
    )
    grouped = []
    for k, labels in factors.items():
        for v in np.unique(labels):
            m = labels == v
            row = dict(
                factor=k,
                value=v,
                n=m.sum(),
                draw=(h[m] == a[m]).mean(),
                goals=np.bincount(y["g"][m], minlength=8).tolist(),
                margin=np.bincount(y["m"][m], minlength=9).tolist(),
                true_score=pd.Series(y["s"][m]).value_counts().to_dict(),
            )
            for name, r, pr in [("A", r0, p0), ("L", r1, p1)]:
                row.update({name + key: t for key, t in r[m].mean().items()})
                row[name + "score_top3"] = (
                    pd.Series(top(pr["s"][m], 3).ravel()).value_counts().to_dict()
                )
            grouped.append(row)
    pd.DataFrame(grouped).to_csv(
        "validation/stability.csv.gz",
        index=False,
        compression={"method": "gzip", "mtime": 0},
    )
    for k in ["g", "s"]:
        for n in (2, 3):
            u, v = top(p0[k], n), top(p1[k], n)
            print(
                k,
                n,
                "retained sets",
                np.all(np.sort(u) == np.sort(v), axis=1).sum(),
                "losses",
                (hit(u, y[k]) & ~hit(v, y[k])).sum(),
            )
    print("family", j.s_top3.mean(), "red", sum(d.HR + d.AR > 0))


def jc():
    with open(".cache/jc.pkl", "rb") as f:
        d, p0, p1, y, r0, r1, legacy = pickle.load(f)
    d[["fid", "day", "id", "line", "league"]].to_csv(
        "validation/jc_index.csv", index=False
    )
    paired(d.day.values, {"R6321": r0, "JC_soft": r1}).to_csv(
        "validation/jc_paired.csv", index=False
    )
    compare("jc", d.fid.values, d.day.values, y, p0, p1, r0, r1, legacy)
    pd.concat(
        [d[["fid", "line", "league"]], r0.add_prefix("A"), r1.add_prefix("L")], axis=1
    ).groupby("line").agg(
        {
            **{"fid": "count"},
            **{
                k + c: "mean"
                for k in "AL"
                for c in ["j_top1", "j_top2", "j_ll", "j_brier"]
            },
        }
    ).to_csv("validation/jc_lines.csv")


if __name__ == "__main__":
    holdout()
    jc()
