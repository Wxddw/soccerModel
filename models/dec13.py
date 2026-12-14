from .jc import load, side, settle, Path, pd, np


def replay():
    fixtures = load()
    rows = []
    for i, line in enumerate(
        Path("data/manifests/reference_1213.txt").read_text().splitlines(), 1
    ):
        key, time, j, w, ww, h, hh, g, gg, s, t, *p = line.split()
        m = fixtures["2026-12-13", key]
        assert key == f"{i:03}" and not m["conflict"] and m["line"] == int(j)
        kickoff = pd.Timestamp(m["kickoff"])
        if kickoff.strftime("%H%M") != time:
            print(key, "different kickoff", time, kickoff)
        p = np.array(p, float).reshape(2, 3)
        assert all(abs(p.sum(1) - 100) < 0.16) and [w, h] == [
            "胜平负"[k] for k in p.argmax(1)
        ]
        ref = dict(
            handicap=int(j),
            wdl_single=w,
            wdl_double=ww,
            hcp_single=h,
            hcp_double=hh,
            goal_top3=list(map(int, g)),
            goal_double=list(map(int, gg)),
            score_top3=[":".join(x) for x in s.split(",")],
            htft_top2=t.split(","),
        )
        x, y = map(int, m["ft"].split(":"))
        hit = settle(ref, m["ft"], m["hf"])
        hit.update(
            goal_top1=int(x + y == int(g[0])),
            score_top1=int(m["ft"] == ref["score_top3"][0]),
            htft_top1=int(m["hf"] == t.split(",")[0]),
        )
        rows.append(
            dict(
                id=key,
                group="early" if i <= 4 else "late",
                flag={11: "narrow", 12: "tie", 15: "tie"}.get(i, ""),
                fid=m["fid"],
                ft=m["ft"],
                hf=m["hf"],
                jc=side(x - y + int(j)),
                **hit,
            )
        )
    d = pd.DataFrame(rows)
    assert len(d) == 20
    d.to_csv("validation/1213.csv", index=False)
    print(d.groupby("group").sum(numeric_only=True).T, d.sum(numeric_only=True))
    return d


if __name__ == "__main__":
    replay()


def late():
    fixtures = load()
    rows = []
    for i, line in enumerate(
        Path("data/manifests/reference_1638.txt").read_text().splitlines(), 5
    ):
        key, j, w, ww, h, hh, g, gg, s, t, p, prob = line.split()
        m = fixtures["2026-12-13", key]
        assert key == f"{i:03}" and not m["conflict"] and m["line"] == int(j)
        ref = dict(
            handicap=int(j),
            wdl_single=w,
            wdl_double=ww,
            hcp_single=h,
            hcp_double=hh,
            goal_top3=list(map(int, g.split("/"))),
            goal_double=list(map(int, gg.split("/"))),
            score_top3=s.split("、"),
            htft_top2=t.split("、"),
        )
        x, y = map(int, m["ft"].split(":"))
        hit = settle(ref, m["ft"], m["hf"])
        hit.update(
            goal_top1=int(x + y == int(g[0])),
            score_top1=int(m["ft"] == ref["score_top3"][0]),
            htft_top1=int(m["hf"] == t.split("、")[0]),
        )
        rows.append(dict(id=key, flag="goal_tie" if i in (8, 17) else "", **hit))
    d = pd.DataFrame(rows)
    assert len(d) == 16
    d.to_csv("validation/1638.csv", index=False)
    print(d.sum(numeric_only=True))
    return d


if __name__ == "__main__":
    late()
