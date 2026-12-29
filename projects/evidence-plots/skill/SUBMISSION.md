# 好任务

科研图表制作常见四类隐性误导：把不等间隔时间强行拉成等距、跨缺测点硬连线掩盖空白、混淆 SD/SE/CI 与有效样本量 `n`（甚至给单点画样本 SD），以及缺乏从每个图形标记到原始数据行的可追溯映射。本作品直接从真实数据产出可编辑矢量图与逐标记证据清单，确保图形、图注与原始记录严格一致。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 纯标准库矢量绘图证据引擎」架构：

1. **`SKILL.md`**：定义契约优先流程、时间/相关/组比较/矩阵四类视觉编码规则、缺测断线与样本量/误差条口径、色觉安全与渲染自查清单。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input` 中 CSV/TSV 表头、行数及按列缺失统计，提前预警缺测值与 `case.json` 契约键。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；单位、缺测/样本量、图形产物与来源信号以 `warnings` 输出（exit `0`）。
4. **`plot.py`（保留原有纯标准库绘图核心）**：支持日期/数值时间图（`--max-gap` 断线、`--series` 多系列、可选 `--aggregate mean`）、双变量散点图与分组均值±1 样本 SD 图，同步输出可编辑 `figure.svg` 与逐标记 `evidence.json`。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：未经授权补值或无统计检验支撑时强加显著性星号。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_plot.py` 全部用例（时间断线、均值聚合、缺测叉号、刻度偏移量回算、分组 SD 与 `evidence.json` 映射），以及新增 `inspect_inputs.py`（按列缺测预警）与 `audit_output.py`（契约错误返回 `1`、缺信号预警保持 exit `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
