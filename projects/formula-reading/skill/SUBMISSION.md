# 好任务

阅读论文公式时，最常见的四类失真是：线性化文本丢失分式层级/上下标/负号、把常见教材定义套到论文同名符号上、忽略量纲与定义域前提（除零、对数自变量非正）、以及在原快照根本没有公式表示或可复算数据时强行反推公式或用 `0` 填补未知。本作品让 Agent 既能基于出版商 MathML 保留精确结构并做 SI 量纲与代入复算，也能在缺公式分支诚实停在 `partial`/`insufficient_evidence`。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具 + MathML 复算审计引擎」架构，零强制中间 schema：

1. **`SKILL.md`**：明确契约优先流程、双分支处置规则（有 MathML XML 时关联 `publisher-source.xml` 与 `source-formulas.xml` 去重计数；无公式分支禁反推、禁填零）、保真符号表规范、量纲齐次与分步推导假设标注、以及数值代入复算边界。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库、禁 XML ENTITY 展开）：一条命令扫描 `/input`，自动判定 `has_mathml_xml` / `has_latex_equations` / `no_formula_representation_detected` 分支，统计公式 ID、样本符号、复杂排版标签（`mtable`/`piecewise`），并预警双 XML 间的重复公式 ID。
3. **`scripts/audit_output.py`**（直出契约与防编造审计，纯标准库）：直接对 `/input/case.json`、`/app/output/result.json` 与 `/input` 执行严格 JSON（禁 `NaN`/`Infinity`）、`case_id`、`output_contract`、占位符拦截、无公式分支误宣称完全复现拦截、`insufficient_evidence` 却将 `computed_si` 填 `0` 拦截、符号表定位/单位检查与量纲/边界信号检查，失败返回 exit code `1` 及修复列表。
4. **`scripts/formula_audit.py`（保留原有 MathML 复算引擎，详见 `references/AUDIT.md`）**：保留完整 MathML 树、公式 XPath 与源 ID，执行 SI 七维量纲核验、前缀换算、运算符优先级与零除拦截，安全阻断 DTD 实体。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、公式核验清单、边界决策表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零第三方依赖。不适用：对缺失公式或无原始数据的案例虚构推导与复现数值。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖 MathML 树与公式 ID 保真、SI 量纲 `[0,1,-1,0,0,0,0]` 复算（`0.15 m/s`）、单位/数量级不符拦截、缺失绑定与来源定位拦截、零除与无公式分支、复杂 `mtable` 诚实降级、DTD 实体安全阻断，以及新增 `inspect_inputs.py`（双 XML 重复公式 ID 探测与无公式分支预警）与 `audit_output.py`（无公式误报完全复现、`insufficient_evidence` 填零、错配 `case_id` 均准确返回 exit code `1`）。
- **诚实边界**：公开示例使用构造 XML 与流率样例，不含平台隐藏案例或白板成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。

- **Round-4 对抗性加固验证（`tests/test_r4_hardening.py`）**：`verify_formula.py` 新增正负号翻转 / 因子 2 / 因子 `2π` 陷阱自动归因、无量纲数组校验（`nondim_groups`）、跨方程符号重定义冲突检出及微分方程边值/初值条件（BC/IC）缺失预警，`references/RUBRIC_AND_CHECKLIST.md` 补充边缘案例核对表。
