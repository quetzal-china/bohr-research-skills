# 好任务

科研数据清洗最容易埋下隐性错算的四类问题：把检出限（`<LOD`）或未测强行写成 `0`、对全部列套用同一套缺失标记、悄然覆盖或丢弃冲突主键记录、以及缺乏"输入行数 == 各处置计数之和"的行级对账与单位换算痕迹。本作品保留原值、规则依据、行级处置台账与长表测量状态，使清洗结果可复跑、可回查、不静默失真。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 纯标准库行级清洗引擎」架构：

1. **`SKILL.md`**：定义契约优先流程、主键与粒度识别、按列区分空白/未测/未检出/删失限值/零、精确重复与冲突键分离、同量纲单位换算及多表/SQLite 只读适配规则。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input` 中 CSV/TSV（表头/行数/缺失数/**检出限 `<LOD` 计数**/**精确重复行计数**）、`.xlsx` 工作表清单及 SQLite 只读预警。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；行级台账、缺失/删失及规则质量信号以 `warnings` 输出（exit `0`）。
4. **`clean.py`（保留原有纯标准库清洗引擎）**：同步产出 `clean.csv`、`ledger.jsonl`（带 `line_end` 与源值）、`measurements.csv`（区分 `measured`/`censored`/缺失）与 `quality.json`（含 SHA-256）。
5. **`scripts/diff_clean.py`**（自动化数据体检与前后无损清洗差异核验，纯标准库）：对比清洗前后 CSV/TSV 与 `ledger.jsonl`，自动检出混用日期格式、混用小数/千分位与内嵌单位、主键冲突重复、行数守恒偏差、缺失被误转为零（`true_zero` 增长预警）及数值分布偏移。
6. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：未经字典授权擅自插补、删点或猜测单位/时区。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_clean.py` 全部用例、B5 契约工具测试，以及 Round-3 `test_r3_diff_clean.py`（混用日期/单位/删失探测、主键冲突、台账行数对账与缺失转零预警）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
