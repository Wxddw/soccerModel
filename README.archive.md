# 足球量化模型研究归档（2026-12-11）

Production M79.3.6 保持冻结。本分支仅备份研究代码、数据和已知参数，不是正式生产模型发布。

- `archive/` 两份 R6.3.21 原始 ZIP，完整保留 20261210_FREEZE.json、输入、结算、历史回放及 SHA256SUMS。原始 ZIP 字节已校验 Git blob SHA。
- `research/` 原包较小文件逐个提取并校验，便于阅读；原始大体积冻结矩阵完整保存在 ZIP 内。运行前解压完整包。
- `config/model_registry_20261211.json` 已知规则及研究提案；非训练权重。
- 文件库原始冻结时间为 2026-12-10 14:12:36+08:00，与聊天 20:51 版不同，不混计。
- 仍缺完整 Production 源码、训练参数、R6.3.19 原始 ZIP 的授权字节读取，以及部分历史记录。本次未重新训练或认证命中率。

原包运行方式：解压 research ZIP 后执行 `node model.cjs 20261210_INPUT.json new_today.json`；`node replay.cjs 20261201_ARCHIVE.json 20261201_LABELS.json new_audit.json`。审计包使用 `replay.py`，按实际解压路径提供原冻结、输入、结算文件。新结果不得覆盖冻结。

FR 一级防御，正式精选0。所有新规则仅 Shadow，先独立样本验证。公开仓库不提交凭证或与足球无关的私人资料。
