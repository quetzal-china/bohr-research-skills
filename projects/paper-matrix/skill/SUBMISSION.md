# 好任务

多篇文献横向对齐最常见的四类失真是：把会议版/期刊版/更正版当成独立研究重复计数、同名指标但定义/分母/条件不同却强行放进同一列排序或求平均、将未报告项悄悄填 `0` 或按摘要覆盖正文表格、以及单元格缺少可回查的 `source_document_id`/`paragraph_id` 与短引。本作品先过可比性门控再下结论，确保每一格可逐字核回原文。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 定量矩阵核验器」架构：

1. **`SKILL.md`**：定义契约优先流程、版本去重、`论文 × 实验臂` 统一字典、逐格原文定位、任务/指标/单位/条件可比性门控及冲突/缺报分类规范。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input`，汇总 `source_document_id`、DOI 集合并预警跨文件共享 DOI（疑似重复或版本关联）。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；来源锚点、可比性门控与缺报/冲突信号以 `warnings` 输出（exit `0`）。
4. **`matrix.py`（保留原有定量格核验核心，详见 `METHOD.md`）**：校核已摘录定量单元格的口径对齐、单位差异与冲突保留。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：跨不可比任务/量纲计算总体均值或统一排名。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_matrix.py` 全部用例，以及新增 `inspect_inputs.py`（共享 DOI 与 `source_document_id` 探测）与 `audit_output.py`（契约错误返回 `1`、缺信号预警保持 exit `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
