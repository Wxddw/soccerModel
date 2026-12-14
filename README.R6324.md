# R6.3.24 · 研究分支

[结论及消融](reports/FINAL_VALIDATION_REPORT.md) · [12 月逐场审计](reports/DECEMBER_AUDIT.md) · [对照](reports/MODEL_COMPARISON.md) · [已冻结未结算](reports/FORWARD.md) · [版本记录](reports/CHANGELOG.md)

在分支根目录运行。环境为 Linux x86_64、Python 3.12.14、Node 24.22.3、curl。不要开 Python -O，归档校验依赖断言。开发用单线程固定浮点顺序。下列离线检查无需下载比赛原文。环境装好后，前两条 Python 模块命令可重建联赛基准、L、独立实力概率并对两组逐场重计分。

~~~sh
python -m venv .cache/venv
. .cache/venv/bin/activate
python -m pip install -r requirements-r6324.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
sha256sum -c reports/SHA256SUMS
python -m models.rebuild
python -m models.readback
python -m pytest tests -q
python -m models.archive
~~~

## 从源站重跑

原始第三方网页、价格和明细留在本地缓存，不上传。下载器以 SHA256 检查原快照，源文件更新或网页轮换时会拒绝宣称同一批次。完整重训需当时合法留存的相同字节。请在独立工作副本运行，避免覆盖实验输出。重跑会生成本地中间 pickle，仅加载本机本次生成的数据。训练和回测脚本不重写前向批次。

~~~sh
set -e
for stage in fetch archive data jc dec13 features research test_run full_market analysis supplement controls publish_tables
do
  python -m models.$stage
done
python -m models.rebuild --export
python -m models.readback
~~~

如有原粘贴文件，可用 python -m models.verify_paste 文件路径 比较 20 场两张总表及概率。训练实际使用的参数表在 experiments/weights.json，树在 experiments/trees，输入顺序为三项市场对数概率、大球概率、weights.features 顺序的滞后列。数值系数与标准化尺度同存。数据源变更时应另立批次，不能修改既存冻结或用今日价格替代。

## 字段索引

- data/manifests/sources.json 给出 185 个下载文件的 URL、哈希、字节数和抓取时刻。live.json 和 today.json 为周一四页。league 的 key 为赛季、Div、CSV 行号（含首行），jc 的 key 为 fixture ID，可关联 jc_index.csv。原始列及纳入条件见 models/data.py。比赛日按来源，竞彩另记销售日。
- validation/prematch.npz 是留出期去水普通、大小、Power、标准化赛前实力特征和 key，无赛果。outcome.csv.gz 含逐场各轨概率。两份 *_joint.npz 的 base、shadow 矩阵按 25×主球+客球取列。*_matches.csv.gz 按同一 key 保存 FT、实际分类、各玩法候选排名、概率、冲突、单场损失与命中差。s_p 是实得比分的概率；完整表见 NPZ。*_changes.csv.gz 为逐席替换条件，*_cps.csv 为阈值结果。
- w/j 按胜平负 0/1/2，j 用主队进球差加整数盘。g 为 0..6 和 7+，m 为 +4及以上、+3、+2、+1、0、−1、−2、−3、−4及以下。t 为 3×半场方向+全场方向。排名均从 0 编码。legacy 的 published_rule 列优先于纯概率顺序用于复算。*_classes 是分桶评分，三分类 top3 为全集。*_curves 为十等分可靠性点，*_transitions 为半全场 Top2 按真实路径的召回，families.csv 为对称比分家族，stability.csv.gz 含分组统计。大文件需下载后读取。
- 两份 reference 文本为原样候选的紧凑编码。1213 行依次为编号、时间、盘、普通单/双、让球单/双、进球三/双、比分三、半全二、普通和让球各三项百分比。1638 去掉时间，末两列为普通百分比和进球双选覆盖。

## 前向验证

data/frozen_snapshots/20261214.json.gz 为只写一次的 UTC 记录，读取后按模型和 fixture 区分。赛后用独立 CSV 录入已核验赛果，列为 track,fixture,home,away,line,kickoff,home90,away90,home45,away45,source,basis,verified_at。无整数盘留空，basis 必须是 90+stoppage，时间必须含时区，source 用赛果 HTTPS 链接。执行 python -m models.settlement results.csv new-audit.json ，新文件独占创建。程序检查格式、重复、时间和对阵，不能自动证明来源真实性，未结算保留 pending。既有 freeze 命令专用于 12 月 14 日，文件存在时拒绝再次写入。
