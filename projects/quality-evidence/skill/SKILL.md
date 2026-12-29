---
name: quality-evidence
description: Appraise scientific literature against an explicit target claim across study design, sampling, measurement, statistics, bias risk, and reporting completeness with direct input inspection, RoB/GRADE calibration, verbatim locators, abstention on missing evidence, and contract auditing.
---

# 文献研究质量评价：先问证据能支持哪一句话

适用于对检索所得文献开展研究设计、证据充分性、偏倚风险（RoB-2/ROBINS-I）与报告完整性结构化评价。全部脚本仅依赖 Python 3.10+ 标准库（可选 `pymupdf`/`pdftotext` 探查 PDF 文本层），完全离线运行。

**契约优先原则**：先读 `/input/case.json`、`/input/task.md`、资源清单与实际材料，以题目原始 `output_contract` 与 `case_id` 为唯一交付边界。先将待评估结论写成可核对的句子（对象、比较条件、指标、适用范围）；**绝不用期刊影响因子、引用次数或作者声誉替代逐项判断**。工作放 `/app/work`，尽早在 `/app/output/result.json` 保存含 `case_id`、原契约全部键与 `partial` 状态的检查点，再逐步补齐。

## 1. 一步直查材料可得性、研究类型与 COI 线索（Direct-Input Inspector）
- 先运行一步盘点，区分全文可读 PDF、无文本层扫描件、仅摘要节选、研究类型、资助/COI 与预注册线索及重复 DOI，避免把仅见摘要当成“原文未报告”：
  ```sh
  python /skills/weekly-skill/inspect_evidence_inputs.py --materials /input/materials --out /app/work/inspect.json
  ```
- 按工单记录来源、检索式、日期、过滤与纳排规则；冻结快照仅查获准材料。严格区分报告、独立研究、重复导出与修订版（绝不把同一实验算作多次重复）；先判切题再评质量，禁因结果方向排除反证。

## 2. 按研究类型固定检查点（六维表 + RoB/GRADE 标定）
先锁定关键项与尺度再看结果；题面指定量表时逐条照用，缺省采用六维表（RCT 对齐 RoB-2 五域，观察性对齐 ROBINS-I 七域）：
| 维度 | 核查核心 |
|---|---|
| 设计 | 问题与设计匹配度、对照/分配隐藏/随机序列（RCT）、混杂与时间顺序（观察性） |
| 样本与抽样 | 独立单位、纳排、选择偏倚、样本量依据、失访（>20% 须核敏感性）与相关性 |
| 测量与证据充分性 | 主次指标、单位、盲法与验证工具，原始分母/数据划分或参考标准是否对上结论 |
| 统计 | 估计目标、效应量与 95% CI、混杂调整、多重比较校正、缺失值处理与稳健性 |
| 偏倚风险与 COI | 具体偏倚环节、受影响方向、反证/缓解措施及资助与利益冲突（COI）披露 |
| 报告完整性 | 主文、图表、补充、预注册终点与版本是否一致，复现缺什么、哪些因材料限制不可见 |

**按类型特化**：算法基准查训练/验证/测试分离、数据泄漏、调参预算、随机种子与峰值 vs 均值口径；实验/重复测量查独立生物/技术重复与校准；综述查纳排与同研究重计；理论/定性查假设、论证链与反例；**不适用项标 `na` 并写理由，绝不判缺陷**。

## 3. 最短证据链、四级判定、致命缺陷封顶与不确定度校准
- 每条判断具名：文献与版本、维度、检查点、逐字短句/表格行列、精确位置（物理页/章节/表格行列脚注）、判断、理由、偏倚方向与需补材料。引用数字前回看表头、单位、正负号、分母与组别。
- **区分五类不可见**：全文不可得、OCR 含混、仅见摘要/节选、完整检索后未报告、作者明示未执行。仅摘要材料不可因未见方法细节判硬缺陷；缺证据须标 `unknown` 并记录查过范围，**缺项本身不证明方法有错**。
- **分级标尺与关键项门控**：`supported`（有定位支持）、`possible`（有具体风险机制未证实）、`observed`（原文/复算明确限制目标推断，写清受限句，不扩为不端指控）、`unknown`（缺证据弃权）、`na`（不适用）。**致命缺陷天花板**：无对照组、数据泄漏或事后切换主终点等关键项 `observed` 严格封顶降级（禁评 `high`/`supported`）；关键项 `unknown` 须暂缓；禁以次要项通过掩盖关键缺口。GRADE 证据等级按五大降级项（偏倚/不一致/间接/不精确/发表偏倚）与三大升级条件（大效应/剂量反应/保守混杂）校准，并给 `narrow`/`moderate`/`wide` 不确定度带宽（仅摘要或 `>=2` 项关键 `unknown` 必标 `wide`）。单评明示单评，绝不伪造双人一致。

## 4. 一步契约自检与交付
交付前运行确定性输出审计，校验契约、严格 JSON、零占位符并输出未定位判断/致命缺陷降级软告警；若退出码为 1，按 `fix_items` 一轮定点修复：
```sh
python /skills/weekly-skill/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input/materials
```
最终报告先答**哪些结论可用、哪些须降级、什么证据会改变判断**，再交逐项评价表与候选清单。详见 [references/RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md)、[references/EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md) 与 [METHOD.md](METHOD.md)。可选脚本：批量引文定位与复评分歧 `review.py`；结构化 `studies` 列表校准 `python /skills/weekly-skill/scripts/calibrate_quality.py --input /app/work/studies.json`。
