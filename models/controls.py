"""Time-gated lineup research. No link into the frozen production or league predictors."""

from datetime import datetime
from math import isfinite
import numpy as np
import pandas as pd
from pathlib import Path
from .archive import read


def utc(x):
    t = datetime.fromisoformat(x)
    if t.tzinfo is None:
        raise ValueError("timezone required")
    return t


def lineup(players, cutoff, kickoff):
    if not players or utc(cutoff) >= utc(kickoff):
        raise ValueError("unverifiable lineup")
    seen = set()
    result = dict.fromkeys(
        [
            "attack",
            "defence",
            "keeper",
            "midfield",
            "subs",
            "return",
            "fatigue",
            "cohesion",
        ],
        0.0,
    )
    for p in players:
        if (
            not p["source"]
            or not p["role"]
            or not p["confirmed"]
            or utc(p["published"]) > utc(cutoff)
            or utc(p["observed"]) > utc(cutoff)
            or utc(p["published"]) > utc(p["observed"])
        ):
            raise ValueError("unknown/late source")
        if p["id"] in seen:
            raise ValueError("conflicting player rows")
        seen.add(p["id"])
        if "actual_minutes" in p:
            raise ValueError("postmatch field")
        exp, normal = p["expected_min"], p["normal_min"]
        if not (
            0 <= exp <= 90
            and 0 <= normal <= 90
            and all(0 <= p[z] <= 1 for z in ["recovery", "fit", "fatigue", "cohesion"])
        ):
            raise ValueError("range")
        for k in ["attack", "defence", "keeper", "midfield", "subs"]:
            a, b = p[k], p["replacement_" + k]
            if not isfinite(a + b):
                raise ValueError("missing skill")
            result[k] += (
                exp * p["recovery"] * a + (normal - exp) * p["fit"] * b - normal * a
            ) / 90
        result["return"] += (p["recovery"] - 1) * exp / 90
        result["fatigue"] += p["fatigue"] * exp / 90
        result["cohesion"] += (p["cohesion"] - 1) * exp / 90
    return result


def event_groups(d):
    # Missing flags never imply absence of an incident.
    names = [
        "red",
        "penalty",
        "own_goal",
        "injury",
        "VAR",
        "keeper",
        "finishing",
        "stoppage",
        "weather",
    ]
    ev = d.reindex(columns=names).astype("boolean")
    flags = ev.fillna(False)
    return {
        **{k: flags[k] for k in names},
        "all": np.ones(len(d), bool),
        "multiple": flags.sum(axis=1) >= 2,
        "clean": ev.notna().all(axis=1) & ~flags.any(axis=1),
        "incomplete": ev.isna().any(axis=1),
    }


def event_audit():
    d = pd.read_pickle(".cache/features.pkl")
    start, end = read("config/validation_policy.json")["holdout"]
    d = d[(d.Date >= start) & (d.Date < end)]
    rows = pd.read_csv("validation/league_matches.csv.gz")
    assert list(d.key) == list(rows.key)
    ev = pd.DataFrame({"red": (d.HR + d.AR > 0).values})
    out = []
    for name, mask in event_groups(ev).items():
        out.append(
            dict(
                group=name,
                observed=int(ev[name].notna().sum()) if name in ev else None,
                n=int(mask.sum()),
                **rows.loc[mask, ["base_s_ll", "new_s_ll", "base_w_top1", "new_w_top1"]]
                .mean()
                .to_dict(),
            )
        )
    pd.DataFrame(out).to_csv("validation/event_iso.csv", index=False)
    # Known incidents only. The archive is not a complete event feed.
    label = read(next(Path("research").glob("*audit/*SETTLED.json")))
    events = []
    for r in label["matches"]:
        events.append(
            dict(
                id=r["id"],
                goals=r["goals"],
                additional=r["notable_extra_events"],
                incomplete=True,
            )
        )
    pd.DataFrame(events).to_csv("validation/dec10_events.csv", index=False)


if __name__ == "__main__":
    event_audit()
