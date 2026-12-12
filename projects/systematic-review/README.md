# 逐条可复核的系统性文献综述

[直接打开证据浏览器](https://quetzal-china.github.io/bohr-research-skills/projects/systematic-review/examples/flow.html)，从九条题录展开到五项研究，查看 PINO 的原文表号和三组对照。也可在浏览器中核对本机的 `review.json`。

用事前规则和逐条证据检查，回答哪些研究真正符合题目、每个数字来自哪里，以及它们能够支持什么结论。支持公开检索和给定题录材料。题目为玻尔 AI 产品挑战赛 12 月赛「系统性文献综述」。[官方题面](https://play.bohrium.com/challenge/challenge-51977f9b/guide)

## 现场复跑

Python 3.10+，运行使用标准库，测试使用 pytest。

```bash
python -B examples/demo.py
python -B tools/pack_check.py
python -B -m pytest -q -p no:cacheprovider
```

结果写到 demo-output/。review.md 为人读报告，review.json 将每个阶段的数字和组成 ID 一起保留。ledger.json 保留输入事件、候选版本、原始位置、质量判断和证据单元。另有独立 SQLite 查询从原始账本重算 ID 与证据分组，并与 Python 结果比对。

下载并打开 [离线证据浏览页](examples/flow.html)，可点选去重、找全文及纳入阶段查看组成 ID，选择 PINO 查看表 1 原文位置、三对数值、差值与表头局限。也可导入本工具生成的 review.json，文件由浏览器本地读取。维护时先运行 demo，再运行 python -B examples/build_flow.py 复核并刷新内嵌公开快照。

示例的 [范围协议](examples/protocol.md)、[可读报告](examples/darcy-review.md) 与 [原文版本及哈希](examples/sources.tsv) 一起查阅。原文表格已人工核对行列和实验条件。原文未置入代码库，读者可按页码下载原文复查。快照有 9 条实际书目记录，归于 7 份报告，5 份符合纳入条件，1 份题录阶段排除，1 份待取得全文。22 项证据对照分入 10 组；同一研究的多分辨率或多标注量共用研究标识。

此快照里，TU Delft 报告在 400 个标注样本下，加入物理损失的同分布相对 L2 从 0.160 降到 0.088。在系数转移条件下，配对误差从 7.782 到 7.834，同时残差 MSE 从 2782 降到 32。因此，至少在该实验条件下，残差改善与解误差改善可分离。其它研究的相对误差百分数、归一化 RMSE 和训练显存各自保留，不汇总为单一值。公开例的结论边界是所复核的有限证据快照。

## 用自己的资料

入口为 [SKILL.md](skill/SKILL.md)，交付目录是 skill/。提供研究问题、材料和可检索范围，先锁定协议。每次命中单独登记，复查后勾连重复项与报告版本，再逐个做题录及全文判定。需要续做时，从仍待获取或审核的报告 ID 恢复。写入时遵循 [账本接口](skill/references/ledger.md)，执行脚本后复查证据语义，并按实际案例输出契约交付。

记录和效果的来源不同。即使两个报告使用同一论文题名或基准文件，也要检查其是否真的复用了同一实验。若多个记录提供一个实验各自不同的分析结果，可以保留版本或分析差异，但独立效果证据仍按实际实验识别。部分材料无法判断时，保留原因及待检查的条件。
