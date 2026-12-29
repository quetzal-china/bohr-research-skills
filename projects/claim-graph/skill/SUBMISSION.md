# 好任务

多篇文献联合构建知识图谱时，最致命的错误是跨篇串线：把汇总索引根层的 DOI/作者套给第二篇论文、仅凭 `paragraph_id` 合并两篇同名段落、把同篇 JSON/Markdown 误计为双源复现、把同名术语强行桥接并传播样本数据，或输出无证据孤立边与空心查询。真正可用的科研知识图谱必须每条节点/边都绑回 `(source_id, paragraph_id, 原文短引)`，保留极性/条件/冲突标记，并实际跑通 >=3 条可复核查询。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 可选严格图引擎」架构，绝不强加私有 schema：

1. **`SKILL.md`**：强调以 `/input/case.json` 的 `output_contract` 字段名为最高优先级；规范双篇独立来源分桶、实体规范化与显式对齐/禁合并表（`bridge` vs `do_not_merge`）、极性/不确定性/限定条件/冲突共存边、以及 >=3 条实跑查询。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input`，列出每个 `source_id`/DOI/许可/段落数，自动预警**跨篇重复 `paragraph_id`**、**汇总文件根元数据归属风险**及 **XML 中的公式与上下标**。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库，v3 修复误伤）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；悬挂端点、归一化短引差异、未标 `conflict`、查询数 `<3` 及 `PDF page` 误标均改为 `warnings`（exit `0`），彻底避免因异构合法图谱字段触发误拦。
4. **`graph.py`（保留原有图校验与查询核心，详见 `METHOD.md`）**：执行跨文档拼接拦截、非传递对齐隔离、方向校验与限定语绑定。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、10 项图完整性检查表、边界决策表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零第三方依赖（安全拒绝 XML `ENTITY` 展开）。

# 好效果

- **公开示例重放**（`examples/excerpts.json`）：构建 22 节点 / 19 主张 / 3 对齐记录并完成 5 类查询，`integrity == "checked"`、`review == []`。
- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过（覆盖既有 `test_graph.py` 全部用例与 v3 warn-first 回归测试：异构端点/引文差异保持 exit `0` 并输出精准 `warnings`，而 `case_id` 错误/缺键/`NaN`/占位符精准返回 exit `1`）。
- **诚实边界**：v3 针对此前启发式硬拦截可能引发多余修复轮次的问题做了针对性修正；以上为本地确定性测试验证，真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
