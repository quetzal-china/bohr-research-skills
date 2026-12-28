# 好任务

论文方法复现中最容易混淆的四件事是：把仓库默认值当论文声明超参、未锁定随机种子与依赖版本导致结果飘移、拿不同切分/口径的指标强行对比或事后放宽容差，以及把合成验算误写成"完整复现原作者实验"。本作品聚焦参数/代码/指标核对与差异归因，确保每项比对有环境快照、同输入实跑记录、事前容差与诚实边界。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 指标容差比对器」架构：

1. **`SKILL.md`**：定义契约优先流程、实际运行环境快照、参数三源分类（`paper_explicit`/`code_default`/`agent_assumed`）、同输入公平重放、事前容差比对、差异归因分级及合成试验边界说明。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input` 代码/数据/配置，自动采集 Python 版本、平台信息、`numpy`/`scipy`/`pandas`/`sklearn` 可用版本、文件 SHA-256 及代码中出现的随机种子。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；环境快照、参数来源、容差/偏差与局限说明检查均以 `warnings` 输出（exit `0`）。
4. **`scripts/compare_metrics.py`（保留原有容差核验核心，详见 `references/COMPARISON.md`）**：对同口径候选指标执行严格容差判断与差异输出。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：把缺失原始数据或未运行的候选代码宣称为已复现。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_comparison.py` 全部用例，以及新增 `inspect_inputs.py`（环境快照与随机种子探测）与 `audit_output.py`（契约错误返回 `1`、域内缺失信号保持 warn-only exit `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
