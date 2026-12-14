"""Rebuild the locked L and independent WDL from derived, price-free snapshots."""

import sys
import numpy as np
import pandas as pd
from scipy.special import softmax
from .joint import G, W, M, ipf, norm, project, seed, rates, group, devig
from .data import prices, policy
from .archive import read

file = "validation/prematch.npz"


def export():
    d = pd.read_pickle(".cache/features.pkl")
    start, end = policy["holdout"]
    d = d[(d.Date >= start) & (d.Date < end)]
    weights = read("experiments/weights.json")
    X = d[weights["features"]].values
    coef = weights["strength"]
    np.savez_compressed(
        file,
        key=d.key.values.astype(str),
        market=devig(d[prices[:3]].values),
        over_under=devig(d[prices[3:]].values),
        power=devig(d[prices[:3]].values, "power"),
        strength_z=(X - coef["mean"]) / coef["scale"],
    )


def rebuild():
    inp = np.load(file, allow_pickle=False)
    orig = np.load("validation/league_joint.npz", allow_pickle=False)
    np.testing.assert_array_equal(inp["key"], orig["key"])
    par = read("experiments/locked.json")
    weights = read("experiments/weights.json")
    if not (
        par["gs"] == "dc0.03"
        and par["outcome"] == "power"
        and par["emc"]
        and par["cal"] == "temp0.94"
        and not par["srg"]
        and par["fin"] == "off"
    ):
        raise ValueError("not this release")
    w, o = inp["market"], inp["over_under"]
    mu = rates(w, o)
    a = ipf(seed(*mu), w, o)
    dc = ipf(seed(*mu, "dc", 0.03), w, o)
    m = norm(a * np.array(weights["margin" + par["margin"]])[M])
    l = norm(dc * (m / a))
    l = project(l, W, inp["power"])
    l = project(l, G, norm(group(a, G) ** (1 / 0.94)))
    coef = weights["strength"]
    v = softmax(
        inp["strength_z"] @ np.array(coef["coef"]).T + coef["intercept"], axis=1
    )
    import json

    b = np.stack(pd.read_csv("validation/outcome.csv.gz").independent.map(json.loads))
    for p, t in [(a, orig["base"]), (l, orig["shadow"]), (v, b)]:
        np.testing.assert_allclose(p, t, atol=1e-11, rtol=1e-11)
        print(p.shape, "max error", abs(p - t).max())


if __name__ == "__main__":
    if "--export" in sys.argv:
        export()
    rebuild()
