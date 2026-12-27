# 好任务

多篇文献联合构建知识图谱时，最致命的错误不是漏抽一个名词，而是跨篇串线：把汇总索引根层的 DOI/作者套给第二篇论文、仅凭 `paragraph_id` 合并两篇同名段落、把同篇 JSON/Markdown 误计为双源复现、把同名术语强行桥接并传播样本数据，或输出悬挂边与无法回查原文的空心查询。真正可用的科研知识图谱必须每条节点/边都绑回 `(source_id, paragraph_id, 原文短引)`，保留极性/条件/冲突标记，并实际跑通 >=3 条可复核查询。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具 + 可选严格图引擎」架构，零强制中间 schema：

1. **`SKILL.md`**：定义双篇独立来源分桶规则（根元数据归属、JATS 段落 ID 非 PDF 页码、XML 公式核对）、实体/关系/极性/限定条件建模、非传递对齐边界、冲突共存标记及 >=3 条实跑查询规范。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input`，列出每个 `source_id`/DOI/许可/段落数，自动预警**跨篇重复 `paragraph_id`**、**汇总文件根元数据归属风险**及 **XML 中的行内/行间公式与上下标**（提示与线性化文本对照）。
3. **`scripts/audit_output.py`**（直出契约与图完整性审计，纯标准库）：直接对 `/input/case.json`、`/app/output/result.json` 与 `/input` 原文 JSON 执行严格 JSON（禁 `NaN`/`Infinity`）、`case_id`、`output_contract`、**悬挂边/链接端点检查**、**无证据孤立边预警**、**逐 `(source_id, paragraph_id)` 原文短引逐字校验**、正负极性未标 `conflict` 预警、查询数 `<3` 预警及误标 `PDF page` 提示，失败返回 exit code `1` 及修复列表。
4. **`graph.py`（保留原有图校验与查询核心，详见 `METHOD.md`）**：执行跨文档拼接拦截、非传递对齐隔离、方向校验、限定语绑定及增量构建可重复性检查。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、10 项图完整性检查表、边界决策表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零第三方依赖（安全拒绝 XML `ENTITY` 展开）。不适用：缺乏原文段落且要求臆造跨篇因果关系的场景。

# 好效果

- **公开示例重放**（`examples/excerpts.json`）：构建 22 节点 / 19 主张 / 3 对齐记录并完成 5 类查询，`integrity == "checked"`、`review == []`；严格区分两篇来源各自 5 位作者与 `access` 限定的 `wos-rate`。
- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 覆盖跨文档拼接拦截、错误桥接拒收、同 DOI 非独立判定、非传递性、否定词删除、错置限定语、同 `paragraph_id` 隔离、反向查询无结果，以及新增 `inspect_inputs.py`（双源重复段落 ID + 根元数据 + XML 公式预警）和 `audit_output.py`（悬挂边、伪造短引、错配 `case_id` 均精准返回 exit code `1`，正负极性缺 conflict 准确发出预警）。
- **诚实边界**：以上为本地确定性测试与公开示例重放，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
