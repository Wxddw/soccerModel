"""Render Chinese tables from the scored ledger, without raw third-party feeds."""

from pathlib import Path
import gzip, json
import pandas as pd


def table(header, rows):
    return (
        "| "
        + " | ".join(header)
        + " |\n|"
        + "---|" * len(header)
        + "\n"
        + "".join("| " + " | ".join(map(str, row)) + " |\n" for row in rows)
    )


def dec():
    names = [
        "普通单挑",
        "普通保护",
        "让球单挑",
        "让球保护",
        "进球Top1",
        "进球Top3",
        "进球双选",
        "比分Top1",
        "比分Top3",
        "半全场Top1",
        "半全场Top2",
    ]
    cols = "wdl_single wdl_double hcp_single hcp_double goal_top1 goal_top3 goal_double score_top1 score_top3 htft_top1 htft_top2".split()
    d = pd.read_csv("validation/1213.csv", dtype={"id": str}).set_index("id")
    e = pd.read_csv("validation/1638.csv", dtype={"id": str}).set_index("id")
    refs = [
        r.split()
        for r in Path("data/manifests/reference_1213.txt").read_text().splitlines()
    ]

    def rate(x):
        return f"{x.sum()}/{len(x)}"

    def fmt(v):
        return "、".join(v) or "—"

    rows = []
    for name, k in zip(names, cols):
        a, b = d[k].iloc[:4], d[k].iloc[4:]
        c = e[k]
        rows.append(
            [
                name,
                rate(a),
                rate(b),
                f"{rate(d[k])} ({d[k].mean():.0%})",
                rate(c),
                fmt(c.index[c > b]),
                fmt(c.index[c < b]),
            ]
        )
    out = """# 12 月 13 日逐场复算

首版按用户原文第六节，第二版按 16:38 信息截止表。首版的 09:54 是采集时刻，12:28 是检索起点。第二版未提供可独立核验的完整 ZIP 字节。两个版本均缺发布时刻证明。001–004 在第二个截点已开赛，不能回填。全部只计开发诊断。晚场更改同时涉及数据和规则，不能归因为某个模块。

""" + table(
        [
            "指标",
            "首版早场",
            "首版晚场",
            "首版合计",
            "16:38 晚场",
            "晚场新增",
            "晚场损失",
        ],
        rows,
    )
    out += """
两版相同的 16 场只配对一次。首版 11 项均与任务报告一致。011 窄差保留原主胜，012、015 同概率第二候选固定胜负，16:38 的 008 和 017 进球并列按原序。比赛按主队视角结算。命中串依次对应上表 11 行，1 为中，0 为未中。比赛标识见 validation/fixture_keys.csv。

"""
    details = []
    for r in refs:
        i = r[0]
        v = d.loc[i]
        details.append(
            [
                i,
                r[2],
                r[3] + "/" + r[4],
                r[5] + "/" + r[6],
                r[7] + "/" + r[8],
                r[9],
                r[10],
                v.ft,
                v.jc,
                v.hf,
                "".join(map(str, v[cols].tolist())),
                "".join(map(str, e.loc[i, cols].tolist())) if i in e.index else "—",
            ]
        )
    out += table(
        [
            "编号",
            "盘",
            "普",
            "让",
            "球",
            "比分",
            "半全",
            "实况",
            "让果",
            "半全果",
            "首版命中",
            "16:38命中",
        ],
        details,
    )
    out += """
比分候选两位数字分别为主客进球。原文 SHA256、候选与概率逐项核对结果见 data/manifests/paste_check.json。首版普通单挑 20/20 与去水市场第一相同，16/20 首选 2 球，19/20 比分三选含 1比1，11/20 将其排第一，实际出现两次。全日 79 球，不能由这一日推断长期强度。001、008、014、015 普通单挑正确而让球单挑失败。015 维拉净胜六球，后版将让球胜负换为胜平，失去原覆盖。

## 对照 12 月 10–11 日

|快照|普通单/双|让球单/双|球三/双|比分三|半全二|
|---|---|---|---|---|---|
|10 日 14:12 原 ZIP|5/9、8/9|6/10、7/10|7/10、5/10|2/10|4/10|
|10 日 20:51 转录|5/9、8/9|6/10、6/10|6/10、5/10|2/10|4/10|
|11 日 15:24 转录|3/8、7/8|6/8、6/8|4/8、2/8|4/8|3/8|

原 ZIP 的进球双选取概率前二。10 日 009 普通停售，不进分母。数据见 validation/archive.json、chat.csv、1213.csv、1638.csv。12 月 10 日 UEFA [欧联](https://www.uefa.com/uefaeuropaleague/news/02a8-2174cafa5bb6-82bbc20c9b92-1000--2026-11-europa-league-all-the-league-phase-fixtures-and-re/) 和[欧协联](https://www.uefa.com/uefaconferenceleague/news/02ac-2246ba8db3f8-6e71141c9200-1000--uefa-conference-league-matchday-5-highlights-and-round-up-m/)覆盖这 10 场。12 月 13 日结算取自 [500](https://trade.500.com/jczq/?date=2026-12-13) 的全场比分及半全场标记。
"""
    Path("reports/DECEMBER_AUDIT.md").write_text(out)


def compare():
    out = "# 同场对照和不确定性\n\n命中项为百分比，差和区间为百分点。概率评分为原始单位，越小越好。差均为新版减基准。每行给出比赛日分块配对 95% 区间，单臂区间在 paired.csv 与 jc_paired.csv。盘口缺失不造盘。\n"
    labels = dict(w="普通", j="让球", g="进球", s="比分", m="净胜差", t="半全场")
    for file, arm, base in [
        ("paired", "L", "联赛市场代理"),
        ("jc_paired", "JC_soft", "R6.3.21"),
    ]:
        t = pd.read_csv("validation/" + file + ".csv")
        t = t[t.model == arm].set_index("metric")
        out += f"\n## {base} 对 R6.3.24 {arm}（{t.n.iloc[0]} 场）\n\n"
        out += (
            "留出重建。缺真实竞彩盘与完整 SP，R6.3.21 无法同口径执行。\n\n"
            if arm == "L"
            else "事后市场诊断。此处使用完整 SP，缺可认证发布时间。此轨不同于联赛 L，禁止合并。\n\n"
        )
        rows = []
        for k, name in labels.items():
            for suffix in ["top1", "top2", "top3", "top5", "ll", "brier"]:
                idx = k + "_" + suffix
                if idx not in t.index:
                    continue
                r = t.loc[idx]

                def fmt(v):
                    return f"{100 * v:.3f}" if "top" in suffix else f"{v:.5f}"

                rows.append(
                    [
                        name + " " + suffix,
                        fmt(r.base),
                        fmt(r.value),
                        fmt(r.delta),
                        f"[{fmt(r.delta_low)}, {fmt(r.delta_high)}]",
                    ]
                )
        out += table(["指标", base, arm, "变化", "差值区间"], rows)
    out += "\nTop2 即固定双选。联赛普通 Top1 的 7 个并列及 Top2 的 15 个边界并列，另按 9 位小数固定排序复核。R6.3.21 普通双选保留原 OLC，附带原选项；CPS 研究用纯概率顺序，分母相同，原候选集可不同。\n"
    Path("reports/MODEL_COMPARISON.md").write_text(out)


def prospective():
    d = json.load(gzip.open("data/frozen_snapshots/20261214.json.gz"))
    rows = []
    for v in d["rows"]:
        p = v["shadow"]

        def pct(k):
            return "/".join(f"{x * 100:.2f}" for x in p[k]["p"])

        rows.append(
            [
                v["track"],
                v.get("id", v["fixture"]),
                v["home"] + "–" + v["away"],
                pd.Timestamp(v["kickoff"])
                .tz_convert("Asia/Shanghai")
                .strftime("%m-%d %H:%M"),
                pct("w"),
                v.get("line", "—"),
                pct("j") if "j" in p else "—",
                pct("g"),
            ]
        )
    text = (
        "# 新前向批次 · 未结算\n\n冻结 UTC "
        + d["frozen_utc"]
        + "。FR 一级、精选为空。下表仅供核对赛前快照，概率按主胜/平/客胜和 0 至 7+ 顺序，以百分数显示。5 场交集按两轨单独保存，15 条预测只对应 10 场比赛。联赛时间按英国当地时间转换，结算前须核对实际开球。\n\n"
    )
    Path("reports/FORWARD.md").write_text(
        text
        + table(
            ["轨道", "编号", "对阵", "北京时间", "普通", "盘", "让球", "八档进球"], rows
        )
    )


if __name__ == "__main__":
    dec()
    compare()
    prospective()
