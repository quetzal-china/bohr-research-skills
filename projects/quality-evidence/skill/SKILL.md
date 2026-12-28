---
name: quality-evidence
description: Appraise scientific literature against an explicit target claim across study design, sampling, measurement, statistics, bias risk, and reporting completeness with direct input inspection, verbatim locators, abstention on missing evidence, and contract auditing.
---

# 文献研究质量评价：先问证据能支持哪一句话

适用于对检索所得文献开展研究设计、证据充分性、偏倚风险与报告完整性结构化评价。全部脚本仅依赖 Python 3.10+ 标准库（可选 `pymupdf`/`pdftotext` 探查 PDF 文本层），完全离线运行。

**契约优先原则**：先读 `/input/case.json`、`/input/task.md`、资源清单与实际材料，以题目原始 `output_contract` 与 `case_id` 为唯一交付边界。先将待评估结论写成可核对的句子（对象、比较条件、指标、适用范围）；**绝不用期刊影响因子、引用次数或作者声誉替代逐项判断**。工作放 `/app/work`，尽早在 `/app/output/result.json` 保存含 `case_id`、原契约全部键与 `partial` 状态的检查点，再逐步补齐。

## 1. 一步直查材料可得性与研究类型（Direct-Input Inspector）

- 先运行一步盘点，区分全文可读 PDF、无文本层扫描件、仅摘要节选、研究类型线索与跨文件重复 DOI，避免把仅见摘要当成“原文未报告”：
  ```sh
  python /skills/weekly-skill/inspect_evidence_inputs.py --materials /input/materials --out /app/work/inspect.json
  ```
- 按工单记录来源、检索式、日期、过滤与纳排规则；冻结快照仅查询获准材料。严格区分报告、独立研究、重复导出与修订版，不把同一实验算作多次独立重复；先判切题再评质量，避免因结果方向排除反证。

## 2. 按研究类型固定检查点（六维表）

在看结果优劣之前先锁定关键项与尺度；题面指定量表时逐条照用，缺省采用六维检查表：

| 维度 | 核查核心 |
|---|---|
| 设计 | 研究问题与设计匹配度、比较对象、分配、时间顺序与控制变量 |
| 样本与抽样 | 独立单位、纳排、选择过程、样本量依据、失访、重复与相关性 |
| 测量与证据充分性 | 主次指标、单位、工具与盲法，原始分母、划分或参考标准是否对上结论 |
| 统计 | 估计目标、效应与不确定性、调整、多重比较、缺失值与稳健性 |
| 偏倚风险 | 具体环节、受影响结果与方向，另查反证及作者实际缓解手段 |
| 报告完整性 | 主文、图表、补充、注册与版本是否一致，复现缺什么，哪些因材料限制不可见 |

**按类型特化**：算法基准查训练/验证/测试分离、泄漏、调参预算、随机种子与峰值 vs 均值口径；重复测量查独立批次与校准；观察性研究查混杂与反向解释；随机试验查随机序列与分配隐藏；综述查纳排、覆盖与同研究重计；理论/定性查假设、论证链与反例，**不适用项标 `na` 并说明理由，绝不判作缺陷**。

## 3. 最短证据链、四级判定与关键项门控

- 每条判断必须具名：文献与版本、维度、检查点、可核实事实、逐字短句/表格行列、精确位置（物理页/印刷页/章节/表格行列脚注/原始字段路径）、判断、理由、风险与需补材料。引用数字前回看表头、单位、正负号、分母与组别。
- **区分五类不可见**：全文不可得、OCR 含混、当前节选未见、完整检索后未报告、作者明示未执行。无证据时记录查过范围，**严禁编造“未报告”引文或按惯例补齐；缺项本身不证明方法有错**。
- **分级标尺**：`supported`（给定范围有定位支持）、`possible`（有具体风险机制但尚未证实）、`observed`（原文或复算明确限制目标推断，写清受限句，不扩为学术不端指控）、`unknown`（事实/定位不足并写明缺什么）、`na`（不适用及理由）。
- **关键项门控**：关键项存在 `observed` 限制时优先降级；关键项存在 `unknown` 时暂缓判断；**严禁以多数次要项通过掩盖关键缺口**。单人审阅明示单评，绝不伪造双人一致性。需批量定位或追踪复评分歧时可选用 `review.py`（见 [METHOD.md](METHOD.md)）。

## 4. 一步契约自检与交付

交付前运行确定性输出审计，校验契约、严格 JSON、零占位符并检查关键项降级门控、仅摘要待核区分与未定位判断警告；若退出码为 1，按 `fix_items` 一轮定点修复：
```sh
python /skills/weekly-skill/scripts/calibrate_quality.py --input /app/output/result.json
python /skills/weekly-skill/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input/materials
```
最终报告先答**哪些结论可用、哪些须降级、什么证据会改变判断**，再交逐项评价表与候选清单。详见 [references/RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md)。
