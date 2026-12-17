# soccerModel — 足球量化模型研究归档

**[逐场复盘入口](replay/README.md)** · `python replay/history.py` · [R6.3.24 研究说明](README.R6324.md)

2026-12-11 归档分支。M79.3.6 Production 保持冻结。此仓库不是正式上线或已认证的预测系统。

| 内容 | 路径 |
|---|---|
| 归档说明与运行方法 | [README.archive.md](README.archive.md) |
| 当前模型/参数与研究权限 | [model_registry_20261211.json](config/model_registry_20261211.json) |
| 原始 R6.3.21 研究包（含完整冻结矩阵） | [archive/](archive/) |
| 原始包提取代码与数据 | [research/](research/) |
| Production 规则参考 | [docs/production/](docs/production/) |
| 12月11日 15:24 八场参考快照 | [20261211_1524_reference.json](data/chat_archive/20261211_1524_reference.json) |
| 12月10日 20:51 十场参考快照 | [20261210_2051_reference.json](data/chat_archive/20261210_2051_reference.json) |
| 12月5—10日跨版本统计 | [metrics_reference.json](data/chat_archive/20261205_20261210_metrics_reference.json) |
| 历史文件库迁移清单（仅元数据） | [library_inventory.json](archive/library_inventory.json) |

## 归档边界

原始文件库 R6.3.21 14:12 冻结与聊天 20:51 冻结不相同。历史记录和新提案不得作为 Production 权重或独立认证成绩。R6.3.22 仍待实现与验证；FR 一级防御，正式精选为零。原始 ZIP 内保留大体积冻结 JSON。完整历史文件库尚未迁移；inventory 中 `inventory_only_not_migrated` 与 `raw_byte_materialization_denied` 不代表实际文件已上传。
