"""Verify every serialized prediction against its scored outcomes without network or raw prices."""

import pandas as pd
import numpy as np
from .joint import aggregate, N, W, G, M
from .research import evaluate


def validate(tag):
    obj = np.load("validation/" + tag + "_joint.npz", allow_pickle=False)
    df = pd.read_csv("validation/" + tag + "_matches.csv.gz", dtype={"key": str})
    np.testing.assert_array_equal(obj["key"], df.key)
    lines = None
    if tag == "jc":
        # Older lines are retained separately for offline validation.
        lines = (
            pd.read_csv("validation/jc_index.csv", dtype={"fid": str})
            .set_index("fid")
            .loc[df.key, "line"]
            .values
        )
    for arm, label in [("base", "base"), ("shadow", "new")]:
        out = aggregate(obj[arm], None, lines)
        y = {k: df[k + "_actual"].values for k in out}
        for k, ids in zip("wgm", (W, G, M)):
            np.testing.assert_equal(y[k], ids[y["s"]])
        if lines is not None:
            np.testing.assert_equal(
                y["j"], 1 - np.sign(y["s"] // N - y["s"] % N + lines)
            )
        np.testing.assert_equal(y["w"], y["t"] % 3)
        scores = evaluate(out, y)
        for k in scores:
            # Legacy OLC and union ranking are stored and checked separately from probability order.
            if (
                tag == "jc"
                and arm == "base"
                and "_top" in k
                and k[0] in "wjgt"
                and int(k[-1]) <= ({"g": 3}.get(k[0], 2))
            ):
                import ast

                name = k[0]
                n = int(k[-1])
                names = {
                    "w": list("胜平负"),
                    "j": ["让" + x for x in "胜平负"],
                    "g": list("0123456") + ["7+"],
                    "t": [i + j for i in "胜平负" for j in "胜平负"],
                }
                choices = df["published_rule_" + ("ht" if name == "t" else name)]
                scores[k] = [
                    int(names[name][i] in ast.literal_eval(r)[:n])
                    for i, r in zip(y[name], choices)
                ]
            np.testing.assert_allclose(scores[k], df[label + "_" + k], atol=1e-9)
        print(tag, arm, len(df), "score LL", scores.s_ll.mean())


if __name__ == "__main__":
    validate("league")
    validate("jc")
