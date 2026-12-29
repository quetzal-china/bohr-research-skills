---
name: research-trend-audit
description: Analyze research frontiers, longitudinal topic shifts, representative works, and falsifiable research gaps with direct corpus inspection, denominator/terminology sensitivity checks, and deterministic contract auditing.
---

# 研究前沿与趋势分析：哪些变化经得起换口径？

适用于跨年份主题兴衰、术语演化追踪、分阶段代表作选取与带反例检验的研究空白分析。全部脚本仅依赖 Python 3.10+ 标准库，完全离线运行。

**契约优先原则**：先读 `/input/case.json`、`/input/task.md` 与资源清单，明确可检验的研究问题、对象、纳排边界、年份口径与比较指标；以题目原始 `output_contract` 与 `case_id` 为唯一交付结构（脚本统计表仅作佐证）。尽早在 `/app/output/result.json` 保存含 `case_id`、原契约全部键与 `partial` 状态的检查点，再逐步补齐。

## 3 步轻量化执行流

1. **一步直查语料年份分布与口径陷阱（Direct-Input Inspector）**
   - 直接扫描输入目录（CSV/TSV/JSON/JSONL/BibTeX/MD/TXT），一次性盘点记录总数、跨年分布、缺年份条目、中间空缺年份、线上/见刊/预印本多年份口径冲突及重复 DOI：
     ```sh
     python /skills/weekly-skill/inspect_trend_inputs.py --materials /input/materials --out /app/work/inspect.json
     ```
2. **固定分母与主日期、跑口径敏感性、选代表作并反证空白（可选 `timeline.py`）**
   - **冻结分母与主口径**：逐条记录纳排理由（入口总数须对账到排除、未决、重复与保留）；分离出版记录、修订版、报告与独立研究（同 DOI 异版分列，冲突身份不按题名自动合并）。固定单一主日期（如首次在线年）与计数单位，并说明改用见刊年时受影响的条目。**仅确认覆盖的空窗才可填 0；未知年份绝不填 0；单时点或极小样本须明示无法下趋势结论。**
   - **从分布、滞后截断与换口径检验趋势**：按时间片给出总分母、主题计数、占比、较上期百分点差（`pp_delta`）及来源 ID。**基期为 0 时严禁报增长率（`growth_rate: null`）；基期为 1–2（极小基数）须报原始计数与百分点差，禁报虚高百分比暴涨**。若末年总篇数较前两年均值骤降 `>35%`，须标为**索引滞后截断年**（剔除或归一化后再判衰退）。区分“仅背景提及”与“实际研究对象”，追踪术语新旧更替、缩写/全称分裂（同批文献对照严格词、文内展开别名与宽松别名，优先揭示会**翻转趋势方向**的口径变化），并核查**期刊/会议范围偏移（`>=25pp`）**与**单团队集中度（HHI / Top-1 占比）**，排除非全领域虚假爆发。较大 CSV 表可选用 `timeline.py`（见 [METHOD.md](METHOD.md)）：
     ```sh
     python /skills/weekly-skill/timeline.py /app/work/corpus.csv /app/work/terms.json --out /app/work/timeline.json
     ```
   - **分阶段代表作与反例检验空白**：按阶段选取代表不同机制或方法的首创/转折文献并给章节/页/表定位（绝不单按总被引排序）。对每个疑似研究空白，给最低可推翻证据、最近反例与检索日志，明确区分未获全文、未检出、方法有局限与结论冲突，**严禁将“没检索到”直接等同“全领域空白”**。
3. **一步契约与算术自检（Direct-Output Auditor）**
   - 写入最终 `/app/output/result.json` 后运行确定性审计，硬校验契约、严格 JSON 与零占位符，并对 `topic_count <= total_count`、占比/百分比范围、零基期增长率、口径敏感性、末年索引滞后截断及单团队/期刊集中度给软告警；若退出码为 1，按 `fix_items` 一轮修复：
     ```sh
     python /skills/weekly-skill/audit_output.py --case /input/case.json --output /app/output/result.json
     ```

详细失效模式核对表、四口径反转检验矩阵与最小合成示例见 [references/RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md)、[references/EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md) 与 [METHOD.md](METHOD.md)。可选批量趋势指标体检（仅当存在结构化 CSV/TSV/JSON 语料文件时按需使用）：`python /skills/weekly-skill/scripts/trend_metrics.py --input <corpus.csv> --out /app/work/trends.json`。
