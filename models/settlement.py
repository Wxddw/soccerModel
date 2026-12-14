"""Read-only replay of a prospective batch. Write labels separately after verification."""

import csv
import gzip
import json
import sys
import numpy as np
from .controls import utc
from .joint import N, G, W, M, aggregate
from .research import evaluate


def settle(snapshot, results):
    frozen = utc(snapshot["frozen_utc"])
    required = {(r["track"], r["fixture"]): r for r in snapshot["rows"]}
    if len(required) != len(snapshot["rows"]):
        raise ValueError("duplicate forecast")
    rows = []
    seen = set()
    for x in results:
        key = x["track"], x["fixture"]
        if key not in required or key in seen:
            raise ValueError("unknown/duplicate")
        seen.add(key)
        r = required[key]
        if (
            x["home"] != r["home"]
            or x["away"] != r["away"]
            or str(r.get("line", "")) != x["line"]
        ):
            raise ValueError("fixture mismatch")
        if not x["source"].startswith("https://") or x["basis"] != "90+stoppage":
            raise ValueError("result evidence")
        if not frozen < utc(r["kickoff"]) == utc(x["kickoff"]) < utc(x["verified_at"]):
            raise ValueError("timing")
        h, a, hh, aa = [int(x[k]) for k in ("home90", "away90", "home45", "away45")]
        if not (0 <= hh <= h < N and 0 <= aa <= a < N):
            raise ValueError("invalid score")
        s = np.array([h * N + a])
        y = dict(w=W[s], g=G[s], m=M[s], s=s, t=(1 - np.sign(hh - aa)) * 3 + W[s])
        if "line" in r:
            y["j"] = np.array([1 - np.sign(h - a + r["line"])])
        row = dict(track=key[0], fixture=key[1])
        for arm in ("base", "shadow"):
            p = aggregate(np.array([r[arm]["s"]["p"]]), None, r.get("line"))
            for k in p:
                np.testing.assert_allclose(p[k][0], r[arm][k]["p"], atol=1e-9)
            row[arm] = evaluate(p, y).to_dict("records")[0]
        rows.append(row)
    return dict(
        settled=rows, pending=sorted(required.keys() - seen), automatic_promotion=False
    )


if __name__ == "__main__":
    snapshot = json.load(gzip.open("data/frozen_snapshots/20261214.json.gz"))
    with open(sys.argv[1]) as f:
        res = settle(snapshot, list(csv.DictReader(f)))
    with open(sys.argv[2], "x") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
