# 好任务

文献抽取表清洗与标准化常见五类静默失真：大小写敏感单位（如 `mM` 与 `MM`、`mW` 与 `MW`）误归一化、仿射换算（如 `°C -> K`）错误地给误差棒也加偏移、把检出限 `<x` 或 `ND` 强行变成数字或零、按对象与中心值粗暴去重而错并不同版次或上下偏差不同的估计、以及直接拼接多格式导出导致同一事件重复计数。研究者需要从每个清洗后的数值都能回查原始行号、换算公式、不确定度与去重成员谱系。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具 + 可选确定性清洗对账引擎」架构，零强制中间 schema，兼容任意 `output_contract`：

1. **`SKILL.md`**：定义契约优先流程、先定身份再换算原则、大小写单位与仿射误差换算规则、检出限/区间保留红线、重复抽取与独立重复实验分层去重及全量行守恒对账。
2. **`scripts/inspect_inputs.py`**（直读抽取表与清洗风险体检，纯标准库）：一条命令扫描 `/input` 中 CSV/TSV/JSON/JSONL 抽取表，自动暴露大小写冲突单位（如 `mM`/`MM`）、检出限/删失不等号（`<`/`ND`/`BDL`）、非对称误差/区间（`±`/`+a/-b`/`[a,b]`）、欧洲逗号小数与千分位格式、缺失码与合法零分布。
3. **`scripts/audit_output.py`**（直出契约与清洗溯源审计，纯标准库）：直接核验 `/input/case.json` 与 `/app/output/result.json` 的严格 JSON（禁 `NaN`/`Infinity`）、`case_id`、`output_contract` 字段/类型/枚举与占位符（仅对可证契约错误返回 exit code `1`）；对缺少原始行溯源、缺少单位键、行守恒偏差（`raw != accepted + duplicates + review`）及缺少清洗审计信号给出非阻塞预警（`warnings`），支持 1 轮自修复。
4. **`reconcile.py`（保留原有确定性清洗对账核心，详见 `METHOD.md`）**：按显式列名、单位、别名、仿射换算与精度规则输出清洗长表、逐行公式轨迹与冲突待核组。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀单位/仿射/删失/去重决策表、10 项清洗完整性检查表与最小命令清单。

适用条件：纯 UTF-8 文本 Skill，零二进制依赖，适用于跨文献抽取表标准化、单位换算与多导出对账。不适用：缺少外参或非线性换算时静默估算，或在冲突未决时强行合并入池统计。

# 好效果

- **公开示例重放**（六篇引力波发现论文摘要 + GWTC-1 同目录 CSV/JSON 双导出，`examples/`）：28 行中 11 对重复导出由目录事件与版本标识核实；仅按事件与中心值去重会误连 2 对，本工具保留全部 17 个独立估计、找回全部 11 对重复、误连 0 对，并可逐条回查单位、公式与出处。
- **本地单元测试与故障注入验证**：通过 `pytest -v -p no:cacheprovider tests` 验证原有 `reconcile.py` 全部用例，并新增 `inspect_inputs.py`（大小写单位碰撞、检出限不等号、非对称不确定度、逗号小数、缺失与合法零分离）与 `audit_output.py`（合法输出 exit 0、篡改 `case_id`/缺必填键/非法 `NaN`/残留 `TODO` 均准确 exit 1、行守恒偏差与缺溯源键准确 warn 不阻塞 exit 0）。
- **诚实边界**：以上为本地确定性测试与公开样本重放结果，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 平台评测结果为准。

- **Round-4 对抗性加固验证（`tests/test_r4_5_adversarial.py`）**：`scripts/normalize_units.py` 新增大小写敏感功率单位（`mW`/`MW`）与 `MM` 疑似误写人工复核拦截、`temperature_mode="delta"` 温差 vs 绝对温度偏移区分、以及 `median [IQR a–b]` 区间解析换算，并新增 `references/EDGE_CASE_PLAYBOOK.md`。
