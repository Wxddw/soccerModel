import re
from pathlib import Path
from collections import defaultdict
import numpy as np
import pandas as pd
from .archive import read, settle, side


def load(live=False):
    records = {}
    paths = (
        [
            Path(".cache") / n
            for n in ["today.html", "live270.html", "live271.html", "live272.html"]
        ]
        if live
        else sorted(Path(".cache").glob("2026-*.html"))
    )
    for p in paths:
        for row in re.split(
            r"(?=<tr [^>]*data-fixtureid=)", p.read_bytes().decode("gb18030", "replace")
        )[1:]:
            a = dict(re.findall('data-([a-z]+)="([^"]*)"', row.split(">")[0]))
            day = a["processdate"]
            if (not live and day != p.name[:10]) or (
                live and (day != "2026-12-14" or a["isend"] != "0")
            ):
                continue
            ft = re.search(r'class="score"[^>]*>(\d+:\d+)<', row)
            if (not live and not ft) or not re.fullmatch(r"[+-]?\d+", a["rangqiu"]):
                continue
            id = a["matchnum"][-3:]
            k = (day, id)
            meta = dict(
                day=day,
                id=id,
                fid=a["fixtureid"],
                league=a["simpleleague"],
                home=a["homesxname"],
                away=a["awaysxname"],
                kickoff=a["matchdate"] + "T" + a["matchtime"] + ":00+08:00",
                line=int(a["rangqiu"]),
                ft=ft[1] if not live else None,
            )
            r = records.setdefault(
                k, dict(meta, prices=defaultdict(dict), hf=None, conflict=False)
            )
            if any(r[z] != v for z, v in meta.items()):
                r["conflict"] = True
            for ok, game, code, odd in re.findall(
                r'class="s?betbtn([^"]*)" +data-type="(\w+)" data-value="([^"]+)" data-sp="([\d.]+)"',
                row,
            ):
                r["prices"][game][code] = float(odd)
                if not live and "betbtn-ok" in ok and game == "bqc":
                    r["hf"] = "".join(
                        dict(zip("310", "胜平负"))[i] for i in code.split("-")
                    )
                if not live and "betbtn-ok" in ok and game == "spf":
                    h, b = map(int, ft[1].split(":"))
                    if side(h - b + meta["line"]) != dict(zip("310", "胜平负"))[code]:
                        r["conflict"] = True
    return records


def check():
    records = load()
    data = pd.DataFrame(
        [{k: v for k, v in r.items() if k != "prices"} for r in records.values()]
    )
    print(len(data), data.conflict.sum(), data.hf.count())
    rows = []
    for day, hour in [("10", "2051"), ("11", "1524")]:
        date = "2026-12-" + day
        d = read(f"data/chat_archive/202612{day}_{hour}_reference.json")
        for r in d["rows"]:
            m = records[date, r["id"]]
            print(
                m["id"],
                m["home"],
                m["away"],
                m["ft"],
                m["hf"],
                m["line"],
                r["handicap"],
            )
            assert m["line"] == r["handicap"] and not m["conflict"]
            if day == "10":
                s = read("data/chat_archive/20261210_reported_settled.json")["rows"][
                    int(r["id"]) - 1
                ]
                a, b = map(int, s["ht"].split(":"))
                x, y = map(int, s["ft"].split(":"))
                assert s["ft"] == m["ft"] and m["hf"] == side(a - b) + side(x - y)
            else:
                assert pd.Timestamp(d["original_snapshot"]) < pd.Timestamp(m["kickoff"])
            rows.append(
                dict(
                    day=date,
                    hour=hour,
                    id=r["id"],
                    fid=m["fid"],
                    ft=m["ft"],
                    hf=m["hf"],
                    **settle(r, m["ft"], m["hf"]),
                )
            )
    tab = pd.DataFrame(rows)
    print(tab.groupby("day").sum(numeric_only=True).T)
    tab.to_csv("validation/chat.csv", index=False)
    days = data[data.day >= "2026-12-05"].copy()
    days["group"] = np.where(
        days.day == "2026-12-13", np.where(days.id <= "004", "early", "late"), "other"
    )
    days[["day", "group", "id", "fid", "league", "kickoff", "line", "conflict"]].to_csv(
        "validation/fixture_keys.csv", index=False
    )
    print(days.groupby("day").size())
    print(days[days.day == "2026-12-13"][["home", "away", "ft", "hf", "line"]])
    print("line counts", data.line.value_counts())


if __name__ == "__main__":
    check()
