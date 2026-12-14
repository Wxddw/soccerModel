"""Only the prior date state is visible, including for concurrent kickoffs."""

from collections import defaultdict
import numpy as np
import pandas as pd
from .data import load, policy


def features(d):
    hist = defaultdict(list)
    elo = defaultdict(float)
    avg = defaultdict(lambda: [0, 0, 0])
    results = []
    for date, group in d.groupby("Date", sort=True):
        pending = []
        for m in group.itertuples():
            teams = [(m.Div, m.HomeTeam), (m.Div, m.AwayTeam)]
            league = avg[m.Div]
            x = {
                "league_mean": (league[0] + 54) / (league[1] + 20),
                "home_diff": (league[2] + 5) / (league[1] + 20),
            }
            p = 1 / (1 + 10 ** ((elo[teams[1]] - elo[teams[0]] - 55) / 400))
            x["expected"] = p
            for k, team in enumerate(teams):
                a = hist[team]
                n = len(a)
                pref = "ha"[k]
                rest = (date - a[-1][0]).days if n else None
                assert not n or rest > 0
                f = dict(
                    elo=elo[team],
                    uncertainty=(1 + n) ** -0.5,
                    cold=int(not n),
                    rest=min(rest, 21) if n else 0,
                    busy=sum((date - v[0]).days <= 14 for v in a[-8:]),
                )
                for window in (5, 10, 20, 40):
                    seq = a[-window:]
                    count = len(seq)
                    if window < 40:
                        for j, key in enumerate(
                            [
                                "gf",
                                "ga",
                                "pts",
                                "cs",
                                "blank",
                                "opp",
                                "ht_for",
                                "ht_against",
                            ],
                            2,
                        ):
                            f[key + str(window)] = sum(r[j] for r in seq) / (count + 5)
                    valid = [r for r in seq if np.isfinite(r[10:15]).all()]

                    # Shrunk deviations; missingness tracked separately.
                    def total(col):
                        return sum(v[col] for v in valid)

                    z = len(valid)
                    fin = dict(
                        n=z,
                        volume=total(10) / (z + 8),
                        target=(total(11) - 0.33 * total(10)) / (total(10) + 80),
                        conversion=(total(2) - 0.3 * total(11)) / (total(11) + 35),
                        save_proxy=(0.3 * total(13) - total(3)) / (total(13) + 35),
                        corners=total(14) / (z + 8),
                    )
                    f.update(
                        {"fin" + str(window) + "_" + name: v for name, v in fin.items()}
                    )
                    vs = [v for v in seq if np.isfinite(v[15:]).all()]
                    f["xg" + str(window) + "_n"] = len(vs)
                    for j in range(2):
                        f["xg" + str(window) + "_mean" + str(j)] = sum(
                            v[15 + j] for v in vs
                        ) / (len(vs) + 8)
                        f["xg" + str(window) + "_res" + str(j)] = sum(
                            v[2 + j] - v[15 + j] for v in vs
                        ) / (len(vs) + 8)
                loc = [v for v in a[-20:] if v[1] == k]
                for j in [2, 3]:
                    f["venue" + str(j)] = sum(v[j] for v in loc) / (len(loc) + 5)
                x.update({pref + "_" + name: v for name, v in f.items()})
            results.append((m.key, x))
            if m.tier != "future":
                pending.append((m, teams, p, [elo[t] for t in teams]))
        for m, teams, p, rating in pending:
            h, b = m.FTHG, m.FTAG
            for k, t in enumerate(teams):
                gf, ga, ht, ha, s, st, os, ost, c, xg, xa = (
                    (h, b, m.HTHG, m.HTAG, m.HS, m.HST, m.AS, m.AST, m.HC, m.HxG, m.AxG)
                    if k == 0
                    else (
                        b,
                        h,
                        m.HTAG,
                        m.HTHG,
                        m.AS,
                        m.AST,
                        m.HS,
                        m.HST,
                        m.AC,
                        m.AxG,
                        m.HxG,
                    )
                )
                hist[t].append(
                    (
                        date,
                        k,
                        gf,
                        ga,
                        3 if gf > ga else int(gf == ga),
                        int(ga == 0),
                        int(gf == 0),
                        rating[1 - k],
                        ht,
                        ha,
                        s,
                        st,
                        os,
                        ost,
                        c,
                        xg,
                        xa,
                    )
                )
                elo[t] += (
                    24 * ((1 if h > b else 0.5 if h == b else 0) - p) * (1 - 2 * k)
                )
            z = avg[m.Div]
            z[0] += h + b
            z[1] += 1
            z[2] += h - b
    return pd.DataFrame.from_dict(dict(results), orient="index").add_prefix("lag_")


def build():
    d = load()[0].query("tier=='B'").copy()
    fixtures = pd.read_csv(".cache/fixtures.csv")
    fixtures["Date"] = pd.to_datetime(fixtures.Date, dayfirst=True)
    fixtures = fixtures[fixtures.Date > pd.Timestamp(policy["last"])].copy()
    fixtures["key"] = "future_" + fixtures.index.astype(str)
    fixtures["tier"] = "future"
    d = pd.concat([d, fixtures.reindex(columns=d.columns)], ignore_index=True)
    d = d.join(features(d), on="key")
    d.to_pickle(".cache/features.pkl")
    print(len(d), len(fixtures))


if __name__ == "__main__":
    build()
