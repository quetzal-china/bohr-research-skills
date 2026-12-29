# 好任务

多篇文献横向对齐最常见的四类失真是：把会议版/期刊版/更正版当成独立研究重复计数、同名指标但定义/分母/条件不同却强行放进同一列排序或求平均、将未报告项悄悄填 `0` 或用折算值覆盖原始值、以及单元格缺少可回查的 `source_document_id`/`paragraph_id` 与短引。本作品先过可比性门控并四分冲突归因再下综合结论，确保每一格可逐字核回原文。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（严格 warn-first 审计）+ 可选跨研究对比/定量核验器」架构：

1. **`SKILL.md`**：定义契约优先流程、同研究版本去重、`论文 × 实验臂` 统一字典、原始值与公式化换算并存、逐格原文定位、任务/指标/单位/条件可比性门控、四类冲突归因（实验条件错配 / 指标单位定义错配 / 版本勘误替代 / 真正未决矛盾）及可比子集计数综合护栏。
2. **`scripts/inspect_inputs.py`**（直读输入体检，标准库优先、可选 PyMuPDF）：一条命令扫描 `/input`（含文本、JSON 与 PDF），汇总 `source_document_id`、DOI 集合、量纲单位、表格题注、段落编号样本，并预警跨文件共享 DOI 与勘误/预印本线索。
3. **`scripts/audit_output.py`**（warn-first 直出契约与结构审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；逐行来源锚点缺失、可疑裸零（`value=0` 缺单位/状态）、可比性门控与缺报/冲突信号均以 `warnings` 输出（exit `0`）。
4. **`scripts/compare_studies.py` & `matrix.py`（严格可选辅助，详见 `METHOD.md`）**：按需自动区分条件/单位/划分错配与真正矛盾，并校核已摘录定量单元格的口径与单位差异。
5. **`references/RUBRIC_AND_CHECKLIST.md` & `references/EDGE_CASE_PLAYBOOK.md`**：沉淀评分映射、核查表与边界处置规则。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：跨不可比任务/量纲计算总体均值或统一排名。

# 好效果

- **本地单元测试与对抗验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖 `test_matrix.py`、`compare_studies.py`、`inspect_inputs.py`（共享 DOI、单位、表格题注与勘误线索探测）及 `audit_output.py`（契约错误返回 exit `1`；行级缺锚点、可疑裸零与缺信号预警均保持 exit `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
