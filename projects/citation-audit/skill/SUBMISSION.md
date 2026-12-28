# 好任务

学术引用与事实核查最容易漏判的四类错误是：把复合论断整句判"支持"而漏掉局部夸张、忽略来源版本与访问权限差异（把仅见摘要或不可读当成反证）、混淆来源可靠性与语义支持度、以及只给笼统评价而不给出可落地的窄化改写与严重度分级。本作品交付逐条拆解、带原文锚点与可执行修改建议的核查报告。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 精确文本锚点核验器」架构：

1. **`SKILL.md`**：定义契约优先流程、访问级别盘点、复合论断拆分、四类判定口径（`direct_support`/`partial_support`/`no_support`/`unresolved`）、严重度分级与作者回复对应规则。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input`，汇总 PDF 数量、DOI 集合、方括号引用计数与 `case.json` 契约键。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；未在文本材料中逐字出现的 DOI、判定/严重度/摘录信号以 `warnings` 输出（exit `0`）。
4. **`scripts/resolve_anchors.py`（保留原有锚点解析核心，详见 `anchor-verification.md`）**：对核查清单与对照样本执行精确原文跨度定位。
5. **`scripts/check_citations.py`**（正文↔参考文献双向闭合与四维保真扫描器，纯标准库）：展开数字方括号区间 `[1-3]` 并抽取作者-年份引用，自动检出孤立正文引文、未引用参考文献条目与重复 DOI，并对照原始来源执行作者姓氏/出版年份/DOI/强因果夸大表达四维核查。
6. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：把不可读来源武断判定为语义否定或凭空编造原文摘录。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_anchors.py`、B5 契约测试，以及 Round-3 `test_r3_citations.py`（正文↔参考文献双向闭合、重复 DOI、作者/年份/DOI 四维失配与强因果夸大提示）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
