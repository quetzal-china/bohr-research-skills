# 好任务

论文方法复现中最容易混淆的四件事是：把仓库默认值当论文声明超参、未锁定随机种子/硬件与依赖版本导致结果飘移、拿不同切分/口径的指标强行对比或漏检效应方向反转（正负号翻转），以及在缺失原始数据/GPU/依赖时仍将状态误标为 `verified`。本作品聚焦参数/代码/指标核对与差异归因，确保每项比对有环境与硬件快照、同输入实跑记录、事前容差、符号方向核查与诚实阻塞边界。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 定量审计）+ 指标容差比对器」架构：

1. **`SKILL.md`**：定义契约优先流程、实际运行环境与硬件快照、参数三源分类（`paper_explicit`/`code_default`/`agent_assumed`）、同输入公平重放、事前容差比对、差异归因分级及合成试验边界说明。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input` 代码/数据/配置，自动采集 Python/平台与 `numpy`/`scipy`/`pandas`/`sklearn` 版本、文件 SHA-256、随机种子，并静态预警**未设种子的随机调用**、**硬编码绝对路径**与 **GPU/CUDA 硬件依赖线索**。
3. **`scripts/audit_output.py`**（warn-first 直出契约与定量偏差审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**；自动重算 `abs_error`/`rel_error` 与容差判定、校验偏差归因，并以 `warnings`（exit `0`）检出**效应方向正负号翻转**（`direction_of_effect_flipped`）、**存在数据/GPU/依赖阻塞却误标 `verified` 的状态冲突**（`status_blocked_conflict`）及缺失硬件/环境/参数溯源信号。
4. **`scripts/compare_metrics.py`（保留原有容差核验核心，详见 `references/COMPARISON.md`）**：对同口径候选指标执行严格容差判断与差异输出。
5. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与偏差/符号翻转/阻塞状态判定表。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖。不适用：把缺失原始数据或未运行的候选代码宣称为已复现。

# 好效果

- **本地单元测试与对抗故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_comparison.py`、R3 偏差算术/容差/归因校验，以及 R4 对抗用例（正负号翻转 `direction_of_effect_flipped`、缺数据却标 `verified` 的 `status_blocked_conflict`、未设种子随机脚本、硬编码路径与 CUDA 硬件提示均精准告警且保持 warn-first exit `0`）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
