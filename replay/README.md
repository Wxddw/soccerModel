# 逐场复盘

在仓库根目录使用 Python 3.10+。历史核对只需标准库。

```sh
python replay/history.py
python replay/history.py audit-v1.json
python -m unittest replay.test_history
```

第一条打印下表，第二条另存输入 SHA256、汇总和逐场明细，已有文件拒绝覆盖。查错时按 batch 和 id 找到 rows 中的记录，核对 fid、原候选 picks、主队盘口 handicap、全场 ft、半全场方向 hf 和 hits。1 表示命中，0 表示未中，null 不入分母。脚本逐项对照台账已有列，差异会中止并给出批次、编号、指标、复算值和原值。输入哈希用于追踪版本，不能证明发布时刻。

## 历史诊断

|销售日与版本|赛前候选|结果及原计分|
|---|---|---|
|12 月 10 日 20:51、11 日 15:24|[聊天转录](../data/chat_archive/)|[按日期、时间、编号匹配](../validation/chat.csv)|
|12 月 13 日首版|[首版](../data/manifests/reference_1213.txt)|[赛果与计分](../validation/1213.csv)|
|12 月 13 日 16:38|[修订版](../data/manifests/reference_1638.txt)|沿用首版赛果，仅核对[晚场](../validation/1638.csv)|

|指标|20261210_2051|20261211_1524|20261213_first|20261213_1638|
|---|---:|---:|---:|---:|
|wdl_single|5/9|3/8|4/20|3/16|
|wdl_double|8/9|7/8|15/20|12/16|
|hcp_single|6/10|6/8|15/20|12/16|
|hcp_double|6/10|6/8|18/20|14/16|
|goal_top3|6/10|4/8|11/20|10/16|
|goal_double|5/10|2/8|9/20|8/16|
|score_top3|2/10|4/8|2/20|3/16|
|htft_top2|4/10|3/8|8/20|7/16|
|goal_top1|1/10|1/8|4/20|5/16|
|score_top1|1/10|1/8|1/20|2/16|
|htft_top1|3/10|2/8|1/20|1/16|

wdl 为普通胜平负，hcp 按主队净胜球加盘口，goal 为总进球（7 代表 7+），score 为精确比分，htft 为半全场。single、double 分别为单挑与双选，topN 按原顺序取前 N 项。12 月 10 日 009 普通候选缺失。14:12 冻结包单独保留。12 月 13 日两版有 16 场重叠，修订版排除已开赛的 001–004。四批共 38 场，禁止合并计算独立样本命中率。详见[版本差异](../reports/DECEMBER_AUDIT.md)。

## 前向结算

按 [R6.3.24 环境说明](../README.R6324.md) 安装依赖。现有结算器限定 [12 月 14 日冻结批次](../reports/FORWARD.md)，10 场对应 15 条分轨预测。复制[表头](results.template.csv) 后仅填写已核实的行，按 track 与 fixture 唯一匹配，主客名、开球时刻与盘口须与快照一致，无盘留空。home90、away90 含补时，排除加时和点球大战，home45、away45 为半场进球。basis 填 90+stoppage，source 填已人工核对的 HTTPS 赛果链接，kickoff 与 verified_at 带时区。

```sh
cp replay/results.template.csv results-v1.csv
# 填入已核验赛果后执行
python -m models.settlement results-v1.csv forward-v1.json
```

查看 settled 和 pending。更正时保留旧版，另存新输入和输出，注明原因。新增销售日需独立冻结并适配结算器。生产模型保持冻结。
