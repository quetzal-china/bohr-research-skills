# 好任务

端到端科研数据分析最易出现的四类隐性故障是：把重复测量当独立样本虚增分母、多表连接悄然多对多膨胀、预测建模发生数据泄漏，以及只交付脚本/计划而不实际执行或中断后无法校验续跑。本作品确保从导入、清洗、统计到出图与报告的每个数字都能通过哈希追溯并独立复算。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 可中断恢复分析流」架构：

1. **`SKILL.md`**：定义五步可复跑分析协议（行粒度与只读库识别、清洗去向台账、分析口径与独立交叉复算、统计驱动出图复读、哈希溯源与中断恢复）。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input` 中 CSV/TSV、`.xlsx` 工作表与 SQLite 数据库（提示只读快照），提取 `case.json` 契约键。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；分母/单位、哈希溯源与交叉复核信号以 `warnings` 输出（exit `0`）。
4. **`workflow.py`（保留原有可复跑核心，详见 `METHOD.md`）**：保存原始快照、处理台账、不同分析单位的描述性差值、图与报告，并支持 `--previous` 校验续跑。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_workflow.py` 全部用例，以及新增 `inspect_inputs.py`（表头/SQLite 只读预警）与 `audit_output.py`（契约错误返回 `1`、缺信号预警保持 exit `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
