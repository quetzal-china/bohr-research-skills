# 好任务

研究方法与统计审查最容易误判的四件事是：把技术重复或同批次读数当成独立样本（忽略分析单位）、未经核查模型协方差结构就草率指责伪重复、用符号检验 `p` 替代配对均值 `t` 检验（或把独立组强行配对）、以及把"论文未报告"写成"作者未做"。本作品建立从估计对象到分析行的可复核映射，并区分确证错误、证据缺口与改进建议。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 配对/独立组精确复算器」架构：

1. **`SKILL.md`**：保留并凝练原有核心评审流程（估计对象映射、模型核对、多维评审面 `checked`/`pending`/`unexamined` 标注、证据分级与可执行修改建议）。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input` 中 CSV/TSV 表头行数、文本/JSON 中的统计线索（`n=`、`df=`、`p`、`95% CI`、配对/聚类/混合效应关键词）及 PDF 提示。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；估计对象/严重度/定位信号检查以 `warnings` 输出（exit `0`）。
4. **`scripts/audit_paired_units.py` & `scripts/audit_independent_groups.py`（保留原有复算核心，详见 `paired-audit.md` / `independent-audit.md`）**：严格区分符号检验、配对均值 `t` 检验与 Welch 独立组均值差检验。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：凭猜测构造缺失配对或 `p` 值。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_independent_audit.py`、`test_paired_audit.py`、`test_paired_mean.py` 全部用例，以及新增 `inspect_inputs.py`（统计线索探测）与 `audit_output.py`（契约错误返回 `1`、缺信号预警保持 exit `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
