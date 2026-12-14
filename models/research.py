"""Expanding-window fitting. No label accesses in inference."""

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression, PoissonRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.isotonic import IsotonicRegression
from .joint import (
    W,
    M,
    G,
    N,
    check,
    devig,
    group,
    htft,
    ipf,
    norm,
    overflow,
    project,
    rates,
    seed,
    transition,
)
from .archive import read, save
from .data import prices, policy

cfg = read("config/research_parameters.json")


def targets(d):
    h, a, hh, aa = d[["FTHG", "FTAG", "HTHG", "HTAG"]].values.astype(int).T
    assert max(h.max(), a.max()) < N
    s = h * N + a
    return dict(w=W[s], g=G[s], m=M[s], s=s, t=(1 - np.sign(hh - aa)) * 3 + W[s])


def market(d):
    return devig(d[prices[:3]].values), devig(d[prices[3:]].values)


def base(d):
    w, o = market(d)
    return ipf(seed(*rates(w, o)), w, o)


def fit(tr, te):
    assert tr.Date.max() < te.Date.min()
    from catboost import CatBoostClassifier
    from xgboost import XGBClassifier
    from lightgbm import LGBMClassifier
    import warnings

    y = targets(tr)
    tw, to = market(tr)
    w, o = market(te)
    h, a = rates(w, o)
    q = ipf(seed(h, a), w, o)
    trq = base(tr)
    weights = dict(n=len(tr), cutoff=str(tr.Date.max()), state=transition(tr))
    preds = {}
    outcome = {}

    def learn(name, x, z, label, c=0.01, pois=False, offset=None):
        scaler = StandardScaler()
        x = scaler.fit_transform(x)
        z = scaler.transform(z)
        model = (
            PoissonRegressor(alpha=c, max_iter=500)
            if pois
            else LogisticRegression(C=c, max_iter=500)
        )
        if offset is not None:
            model.fit(x, label / offset, sample_weight=offset)
        else:
            model.fit(x, label)
        weights[name] = dict(
            mean=scaler.mean_.tolist(),
            scale=scaler.scale_.tolist(),
            coef=model.coef_.tolist(),
            intercept=np.asarray(model.intercept_).tolist(),
        )
        return model.predict(z) if pois else model.predict_proba(z)

    cols = [
        k for k in tr if k.startswith("lag_") and "_fin" not in k and "_xg" not in k
    ]
    weights["features"] = cols
    x, z = tr[cols].values, te[cols].values
    independent = learn("strength", x, z, y["w"])
    outcome["independent"] = independent
    lh, la = [
        learn("goals" + side, x, z, tr["FT" + side + "G"].values, 1, True).clip(
            0.15, 4.5
        )
        for side in "HA"
    ]
    preds["strength"] = norm(seed(lh, la))
    preds["strengthMarket"] = ipf(preds["strength"], w, o)
    for how in cfg["devig"]:
        outcome[how] = devig(te[prices[:3]].values, how)

    def stacked(d):
        v, u = market(d)
        return np.c_[np.log(v), u[:, 0], d[cols].values]

    tx, tz = stacked(tr), stacked(te)
    for c in cfg["regularization"]:
        outcome["logit" + str(c)] = learn("logit" + str(c), tx, tz, y["w"], c)
    # Time-split stacking, base learner sees strictly earlier rows.
    split = tr.Date.quantile(0.6)
    left = (tr.Date < split).values
    if left.sum() > 100 and (~left).sum() > 100:
        p = learn("stack_base", x[left], np.r_[x[~left], z], y["w"][left])
        sx = np.log(np.c_[np.r_[tw[~left], w], p])
        outcome["stack"] = learn(
            "stack", sx[: -len(te)], sx[-len(te) :], y["w"][~left], 0.1
        )
    trees = dict(
        light=LGBMClassifier(
            n_estimators=60,
            max_depth=3,
            num_leaves=7,
            learning_rate=0.05,
            verbosity=-1,
            n_jobs=1,
            random_state=6324,
        ),
        xgb=XGBClassifier(
            n_estimators=60,
            max_depth=3,
            learning_rate=0.05,
            n_jobs=1,
            random_state=6324,
        ),
        cat=CatBoostClassifier(
            iterations=60,
            depth=3,
            learning_rate=0.05,
            thread_count=1,
            random_seed=6324,
            allow_writing_files=False,
            verbose=False,
        ),
    )
    for name, m in trees.items():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            outcome[name] = norm(m.fit(tx, y["w"]).predict_proba(tz).astype(float))
        if len(tr) > 4000:
            m.save_model(
                ".cache/" + name + ".json"
            ) if name != "light" else m.booster_.save_model(".cache/light.txt")
    # Bayesian evidence weights of a discrete prior on convex pools using chronological training suffix.
    if "stack" in outcome:
        grid = np.linspace(0, 1, 21)
        evidence = np.array(
            [
                np.log(
                    ((1 - b) * tw[~left] + b * p[: -len(te)])[
                        np.arange((~left).sum()), y["w"][~left]
                    ]
                ).sum()
                for b in grid
            ]
        )
        alpha = np.average(grid, weights=np.exp(evidence - evidence.max()))
        weights["pool_strength"] = float(alpha)
        outcome["pool"] = (1 - alpha) * w + alpha * p[-len(te) :]
    # Conditional mixture. Component ratios and gating learned in train only.
    goals = tr.FTHG.values + tr.FTAG.values
    cls = np.digitize(goals, [2, 4])
    gate = learn("srg", tx, tz, cls)
    mult = [
        (goals[cls == k].sum() + 100 * goals.mean())
        / ((sum(cls == k) + 100) * goals.mean())
        for k in range(3)
    ]
    weights["regime_multipliers"] = mult
    raw = sum(gate[:, k, None] * seed(h * m, a * m) for k, m in enumerate(mult))
    losses = {"mix": overflow(raw)}
    preds["mix"] = ipf(raw, w, o)
    for kind, values in cfg["gs"].items():
        for v in values:
            raw = seed(h, a, kind, v)
            name = kind + str(v)
            losses[name] = overflow(raw)
            preds[name] = ipf(raw, w, o)
    preds["unconstrained"] = norm(seed(h, a))
    losses["strength"] = overflow(seed(lh, la))
    # FIN: penalized multiplicative residual relative to market intensity.
    for window in cfg["fin_windows"]:
        col = [k for k in tr if "_fin" + str(window) + "_" in k]
        factors = []
        for side, offset in zip("HA", rates(tw, to)):
            f = learn(
                "fin" + str(window) + side,
                tr[col].values,
                te[col].values,
                tr["FT" + side + "G"].values,
                3,
                True,
                offset,
            )
            factors.append(f.clip(0.7, 1.4))
        preds["fin" + str(window)] = norm(seed(h * factors[0], a * factors[1]))
    gp = group(q, G)
    tgp = group(trq, G)
    cal = {"none": gp}
    for t in cfg["temp"]:
        cal["temp" + str(t)] = norm(gp ** (1 / t))
    for c in cfg["dirichlet_C"]:
        name = "dir" + str(c)
        cal[name] = learn(name, np.log(tgp), np.log(gp), y["g"], c)
    iso = []
    for i in range(8):
        model = IsotonicRegression(out_of_bounds="clip", y_min=0.001).fit(
            tgp[:, i], (y["g"] == i).astype(float)
        )
        iso.append(model.predict(gp[:, i]))
        weights["iso" + str(i)] = [
            model.X_thresholds_.tolist(),
            model.y_thresholds_.tolist(),
        ]
    cal["iso"] = norm(np.array(iso).T)
    margin = {}
    for n in cfg["margin_pseudo_n"]:
        ratio = (np.bincount(y["m"], minlength=9) + n) / (group(trq, M).sum(0) + n)
        weights["margin" + str(n)] = ratio.tolist()
        margin[str(n)] = norm(q * ratio[M])
    return dict(
        q=q,
        gs=preds,
        outcome=outcome,
        cal=cal,
        margin=margin,
        weights=weights,
        overflow=losses,
        gate=gate,
    )


def score(p, y):
    check(p)
    actual = p[np.arange(len(y)), y]
    idx = np.argsort(-p, kind="stable")[:, :5]
    res = {"ll": -np.log(actual.clip(1e-300)), "brier": 1 + (p * p).sum(1) - 2 * actual}
    for k in (1, 2, 3, 5):
        if k < p.shape[1]:
            res["top" + str(k)] = (idx[:, :k] == y[:, None]).any(1).astype(int)
    return res


def evaluate(p, y):
    return pd.DataFrame(
        {
            k + "_" + metric: v
            for k, arr in p.items()
            for metric, v in score(arr, y[k]).items()
        }
    )


def ablate(pack, choice):
    q = pack["q"]
    b = pack["outcome"][choice["outcome"]]
    d = pack["gs"][choice["gs"]]
    f = pack["cal"][choice["cal"]]
    m = pack["margin"][choice["margin"]]
    c = pack["gs"]["mix"]
    # Combine only accepted modules, sequentially at joint level.
    l = d.copy()
    if choice["srg"]:
        l = norm(l * (c / q))
    if choice["fin"] != "off":
        l = norm(l * (pack["gs"][choice["fin"]] / q))
    if choice["emc"]:
        l = norm(l * (m / q))
    if choice["outcome"] != "inverse":
        l = project(l, W, b)
    if choice["cal"] != "none":
        l = project(l, G, f)
    state = pack["weights"]["state"]
    return {
        "A": (q, None),
        "B": (project(q, W, b), None),
        "C": (c, None),
        "D": (d, None),
        "E": (pack["gs"][choice["fin_probe"]], None),
        "F": (project(q, G, pack["cal"][choice["cal_probe"]]), None),
        "G": (m, None),
        "I": (q, state),
        "L": (l, state if choice["ht"] else None),
    }


def tune(d):
    folds = policy["validation_folds"]
    rows = []
    packs = []
    for start, end in zip(folds, folds[1:]):
        tr = d[(d.Date >= policy["warmup_end_exclusive"]) & (d.Date < start)]
        te = d[(d.Date >= start) & (d.Date < end)]
        print(start, len(tr), len(te), flush=True)
        p = fit(tr, te)
        y = targets(te)
        packs.append((p, y))
        for family, key in [
            ("outcome", "w"),
            ("cal", "g"),
            ("gs", "s"),
            ("margin", "s"),
            ("ht", "t"),
        ]:
            group_p = (
                p[family]
                if family != "ht"
                else dict(fixed=htft(p["q"]), state=htft(p["q"], p["weights"]["state"]))
            )
            for name, arr in group_p.items():
                rows.append(
                    dict(
                        fold=start,
                        n=len(te),
                        family=family,
                        name=name,
                        **{k: v.mean() for k, v in score(arr, y[key]).items()},
                    )
                )
    tab = pd.DataFrame(rows)
    tab.to_csv("experiments/walk_forward.csv", index=False)
    vals = {
        (f, k): float(np.average(g.ll, weights=g.n))
        for (f, k), g in tab.groupby(["family", "name"])
    }

    def best(f, keys=None):
        return min(
            (k for ff, k in vals if f == ff and (keys is None or k in keys)),
            key=lambda k: vals[f, k],
        )

    baseline = vals["gs", "pois0"]
    fin = best("gs", [f"fin{n}" for n in cfg["fin_windows"]])
    cal = best("cal", [k for f, k in vals if f == "cal" and k != "none"])
    margin = best("margin")
    choice = dict(
        outcome=best(
            "outcome", [k for f, k in vals if f == "outcome" and k != "independent"]
        ),
        gs=best(
            "gs",
            [
                k
                for f, k in vals
                if f == "gs"
                and k not in ["mix", "strength", "unconstrained"]
                and not k.startswith("fin")
            ],
        ),
        cal=best("cal"),
        cal_probe=cal,
        margin=margin,
        emc=vals["margin", margin] < baseline,
        ht=best("ht") == "state",
        srg=vals["gs", "mix"] < baseline,
        fin_probe=fin,
        fin=fin if vals["gs", fin] < baseline else "off",
    )
    both = []
    for p, y in packs:
        l, par = ablate(p, choice)["L"]
        both.append(score(l, y["s"])["ll"])
    choice.update(
        validation_ll=float(np.concatenate(both).mean()), baseline_ll=baseline
    )
    choice["accept_combination"] = choice["validation_ll"] < baseline
    print(choice)
    save("experiments/locked.json", choice)


if __name__ == "__main__":
    d = pd.read_pickle(".cache/features.pkl")
    tune(d[d.Date < policy["holdout"][0]])
