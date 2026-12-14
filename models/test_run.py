from .joint import aggregate, O, W, group
from .research import fit, ablate, targets, evaluate, market
from .data import policy
from .archive import read, save
import pandas as pd
import pickle


def run():
    d = pd.read_pickle(".cache/features.pkl")
    start, end = policy["holdout"]
    tr = d[(d.Date >= policy["warmup_end_exclusive"]) & (d.Date < start)]
    te = d[(d.Date >= start) & (d.Date < end)]
    choice = read("experiments/locked.json")
    p = fit(tr, te)
    save("experiments/weights.json", p["weights"])
    groups = ablate(p, choice)
    rows = []
    y = targets(te)
    for k, (q, par) in groups.items():
        pr = aggregate(q, par)
        r = evaluate(pr, y)
        rows.append(dict(module=k, n=len(te), **r.mean().to_dict()))
        print(k, len(te), r.s_ll.mean(), r.w_top1.mean(), flush=True)
    pd.DataFrame(rows).to_csv("validation/ablation.csv", index=False)
    w, o = market(te)
    audit = pd.DataFrame(
        dict(
            key=te.key.values,
            **p["overflow"],
            w_error=abs(group(p["q"], W) - w).max(1),
            ou_error=abs(group(p["q"], O) - o).max(1),
            tv_A_L=abs(groups["L"][0] - p["q"]).sum(1) * 0.5,
            final_w_shift=abs(group(groups["L"][0], W) - w).max(1),
            final_ou_shift=abs(group(groups["L"][0], O) - o).max(1),
        )
    )
    audit.to_csv(
        "validation/projections.csv.gz",
        index=False,
        compression={"method": "gzip", "mtime": 0},
    )
    with open(".cache/test.pkl", "wb") as f:
        pickle.dump((te, p), f)


if __name__ == "__main__":
    run()
