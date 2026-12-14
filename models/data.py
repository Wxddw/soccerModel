from pathlib import Path
import pandas as pd
import numpy as np
from .archive import read, save

policy = read("config/validation_policy.json")
prices = ["AvgH", "AvgD", "AvgA", "Avg>2.5", "Avg<2.5"]
basic = [
    "Date",
    "Time",
    "HomeTeam",
    "AwayTeam",
    "FTHG",
    "FTAG",
    "HTHG",
    "HTAG",
    "FTR",
    "HTR",
    "Div",
]
stats = "HS AS HST AST HC AC HR AR HxG AxG".split()


def clean(d):
    keys = ["Div", "Date", "HomeTeam", "AwayTeam"]
    dup = d.duplicated(keys, keep=False)
    valid = ~dup & d[basic].notna().all(axis=1) & (d.HomeTeam != d.AwayTeam)
    for p in ("FT", "HT"):
        h, a = d[p + "HG"], d[p + "AG"]
        valid &= (
            (h >= 0)
            & (a >= 0)
            & (h % 1 == 0)
            & (a % 1 == 0)
            & (np.where(h > a, "H", np.where(h == a, "D", "A")) == d[p + "R"])
        )
    valid &= (d.HTHG <= d.FTHG) & (d.HTAG <= d.FTAG)
    d = d.copy()
    d["tier"] = np.where(
        ~valid,
        "D",
        np.where(((d[prices] > 1) & np.isfinite(d[prices])).all(axis=1), "B", "C"),
    )
    return d, int(dup.sum())


def load():
    tables = []
    for p in sorted(Path(".cache").glob("????_*.csv")):
        raw = pd.read_csv(
            p, encoding="utf-8-sig", encoding_errors="replace", low_memory=False
        )
        x = raw.reindex(
            columns=basic
            + prices
            + stats
            + ["AHh", "B365H", "B365D", "B365A", "AvgAHH", "AvgAHA"]
        )
        x["Date"] = pd.to_datetime(
            x.Date, dayfirst=True, format="mixed", errors="coerce"
        )
        x["season"] = p.stem[:4]
        x["source_row"] = x.index + 2
        tables.append(x)
    d = pd.concat(tables, ignore_index=True)
    d = (
        d[d.Date.between(policy["start"], policy["last"])]
        .sort_values(["Date", "Div", "Time", "HomeTeam"])
        .reset_index(drop=True)
    )
    d, dup = clean(d)
    d["key"] = d.season + "_" + d.Div + "_" + d.source_row.astype(str)
    assert not d.key.duplicated().any()
    return d, dup


def audit():
    d, dup = load()
    print(d.tier.value_counts(), dup, d.Date.max())
    t = d[d.tier == "B"]
    print(t.groupby("season")[stats].count(), t.groupby("Div").size())
    print(t.groupby(pd.Grouper(key="Date", freq="QS")).size())
    print(d[d.tier == "D"].head())
    extra = {}
    for code in ["JPN", "KOR"]:
        f = pd.read_csv(".cache/" + code + ".csv")
        extra[code] = int(
            pd.to_datetime(f.Date, format="mixed", dayfirst=True)
            .between(policy["start"], policy["last"])
            .sum()
        )
    save(
        "data/manifests/quality.json",
        dict(
            tiers=d.tier.value_counts().to_dict(),
            duplicates=dup,
            C_supplemental=extra,
            first=str(d.Date.min()),
            last=str(d.Date.max()),
            by_league=t.groupby("Div").size().to_dict(),
            availability=t[stats + prices + ["AHh", "AvgAHH", "AvgAHA"]]
            .count()
            .to_dict(),
        ),
    )
    d[["key", "tier"]].to_csv("data/manifests/eligibility.csv", index=False)


if __name__ == "__main__":
    audit()
