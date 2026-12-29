# 好任务

看似合理的实验方案常在开机前因隐性硬约束卡死：缺报价被默当零元、互斥设备双占或总时长下界虽够却排不进预约窗口、重复测量被冒充独立样本、耗材净损耗/质控漏计、以及未获审批的安全/伦理项被写成"已满足"。本作品将多个候选版本逐项映射到七类可复核判据，严格区分硬阻塞与可缓解风险，给出最小反例、算术裕量与全量复审后的修订放行条件。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（严格 warn-first 审计）+ 可选瓶颈与离散排程复算器」架构：

1. **`SKILL.md`**：定义七类审查规范（假设变量、对照、设备材料含净损耗公式、时间成本含区间装箱与缺报价禁零、参数域、风险异常与回退、伦理安全审批）、四层证据区分、硬阻塞 vs 可缓解风险分离，以及最小修订后全七类复审红线。
2. **`scripts/inspect_inputs.py`**（直读输入体检，标准库优先、可选 PyMuPDF）：一条命令扫描 `/input`，汇总版本标识、带量纲约束行，并自动预警**缺报价线索**、**待审批线索**及**互斥设备/预约窗口线索**。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；全七类审查覆盖、缺报价按零假设风险与可执行裁定信号均以 `warnings` 输出（exit `0`）。
4. **`scripts/bottleneck_analyzer.py` / `audit.py` / `schedule.py`（严格可选辅助，详见 `METHOD.md`）**：按需对多步依赖与资源争用执行 Kahn 关键路径、环路/区间碰撞、耗材短缺、预算超支与缺报价复算。
5. **`references/RUBRIC_AND_CHECKLIST.md` & `references/EDGE_CASE_PLAYBOOK.md`**：沉淀评分映射、七类核查表与边界处置规则。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖；仅限非生物、低风险测量或计算方案评审。

# 好效果

- **本地单元测试与对抗验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖 `test_schedule.py`、`bottleneck_analyzer.py`（含环路、区间碰撞、耗材净损耗与缺回退预警）、`inspect_inputs.py`（缺报价/待审批/互斥资源线索探测）与 `audit_output.py`（契约错误精准返回 exit `1`，全七类覆盖预警保持 exit `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
