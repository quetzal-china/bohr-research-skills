---
name: known-set-coverage
description: Audit literature search coverage and omissions against a frozen independent known set with direct input inspection, M+U+K=N conservation, mechanism-level miss attribution, budgeted follow-up gain, and deterministic contract auditing.
---

# 检索覆盖率与遗漏分析

适用于已知参考集构建与冻结、初始检索覆盖率测量、逐条漏检归因、预算内定向补检及增量快照覆盖复核。全部脚本仅依赖 Python 3.10+ 标准库，完全离线运行。

**契约优先原则**：先读 `/input/case.json` 与 `/input/task.md`，以题目原始 `output_contract` 与 `case_id` 为唯一交付结构；`audit.py` 输出仅作为工作账本用于映射填充契约。尽早在 `/app/output/result.json` 写入含 `case_id`、原契约全部键与 `partial` 状态的检查点，再逐步更新。

## 3 步轻量化执行流

1. **一步直查参考集与快照（Direct-Input Inspector）**
   - 直接扫描输入目录，盘点参考集与各来源快照，自动标出参考集内重复/冲突 DOI、题名碰撞、缺强标识条目、撤稿标记、失败/截断来源及参考集与来源的 DOI 交集/缺口：
     ```sh
     python /skills/weekly-skill/scripts/inspect_coverage_inputs.py --materials /input/materials --out /app/work/inspect.json
     ```
2. **冻结分母、执行覆盖回放与定向补检（可选 `audit.py`）**
   - **独立冻结分母**：明确研究问题、计数单位（report / work / study）与参考集版本。若无独立外部参考集，禁止“以检索结果定义分母”，只能报告候选与 `unknown coverage`。参考集内同 DOI 冲突或跨 DOI 共享强标识保留为待核槽位 `U`（`pending`），绝不按输入顺序猜定身份；保留撤稿与不可获取全文条目。
   - **复现初查并逐条归因漏检**：保留原查询字面式、字段、时间窗、分页与原始行定位（`locator`）。对可复放的本地过滤或保留结果，可按 [METHOD.md](METHOD.md) 组织 manifest 运行：
     ```sh
     python /skills/weekly-skill/scripts/audit.py /app/work/input.json --out /app/work/coverage.json
     ```
   - **预算内定向补检**：按共同漏检机制分组设计新查询或补充授权来源；每步记录真实新增行、冗余命中、首次新找回 ID（必须不在初查命中内）与残余漏检。达到预算、零可操作路径或遗漏清零即停止。
3. **一步契约与守恒自检（Direct-Output Auditor）**
   - 写入最终 `/app/output/result.json` 后运行确定性审计，核验契约、`M + U + K = N` 守恒、`coverage = M/N`、`omission = (N-M)/N`、新增找回与初查互斥及 DOI 真实性；若返回退出码 1，按 `fix_items` 一轮定点修复：
     ```sh
     python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input/materials
     ```

## 覆盖守恒与反误判决策树

- **三项守恒与主口径**：报告已确认命中 `M`、待核参考槽位 `U`、其余未确认槽位 `K`，严格满足 **`M + U + K = N`**。主覆盖率始终为 **`M / N`**、主遗漏率为 **`(N - M) / N`**；条件口径 `M / (N - U)` 只能与 `N`、`U/N` 及敏感区间 `[M/N, (M+U)/N]` 并列呈现，绝不可取代 `M/N`。
- **五类可操作漏检归因（须附字段实值 vs 谓词证据）**：
  1. `term_absent_in_fields`（查询词缺同义/变体表达，如 `tide` 漏 `tidal`、`co-authorship`）；
  2. `field_restriction`（仅当**单因素放宽字段**验证后才可断言字段效应，不可臆猜）；
  3. `year_window`（出版年落在时间窗外或缺失年份 `missing_year`）；
  4. `incomplete_source` / `not_linked_in_snapshot`（来源超时/失败/分页截断；快照未出现**不能证明**线上数据库未收录）；
  5. `identity_review` / `pending_reference`（标识缺失、公式题名差异或同 DOI 冲突，与“未检出”严格区分）。
- **反误判红线**：
  - 绝不把未命中的参考集文献删出分母或写成“不相关”；
  - 初始检索全部失败时，`observed_gain` 与 `recovered` 必须为 `null`（不可把补检命中伪算成相对初查的增益）；
  - 仅提出补检建议而未实际执行查询时，严禁推断遗漏下降；已知 DOI 定点查询只验证身份/可用性，不等同主题发现；
  - 仅凭本地快照元数据，禁止外推全库真实召回率、全文可得性或撤稿清白状态。

详细失效模式核对表、五类漏检归因矩阵与合成示例见 [references/RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) 与 [METHOD.md](METHOD.md)。可选 Boolean/同义词/截断词/数据库盲区与敏感区间检查：`python /skills/weekly-skill/scripts/check_coverage.py /app/work/cov_spec.json --out /app/work/cov_check.json`。
