---
name: research-trend-audit
description: Analyze research frontiers, longitudinal topic shifts, representative works, and falsifiable research gaps with direct corpus inspection, denominator/terminology sensitivity checks, and deterministic contract auditing.
---

# 研究前沿与趋势分析：哪些变化经得起换口径？

适用于跨年份主题兴衰、术语演化追踪、分阶段代表作选取与带反例检验的研究空白分析。全部脚本仅依赖 Python 3.10+ 标准库（可选 `pymupdf`/`pdftotext` 探测 PDF 文本层），完全离线运行。

**契约优先与防超时早落盘**：先读 `/input/case.json`、`/input/task.md` 与资源清单，明确可检验的研究问题、对象、纳排边界、年份口径与比较指标；以题目原始 `output_contract` 与 `case_id` 为唯一交付结构（脚本统计表仅作佐证）。**轮次与落盘预算（目标 8–10 轮）**：第 1 轮一步批量预读；第 2 轮前后（约 120s 内）先写临时文件校验后原子替换 `/app/output/result.json` 的有效检查点（契约允许时标 `partial`，否则在允许字段内说明未决范围）；600s 前完成完整版，750s 后停止扩展仅做收口。

## 3 步轻量化执行流

1. **一步直查语料年份分布、契约与口径陷阱（Direct-Input Inspector）**
   - 单命令同时读取同级 `case.json`/`task.md` 契约摘要，盘点全部文件（CSV/TSV/JSON/JSONL/BibTeX/PDF/MD/TXT）记录总数、跨年分母、缺年份条目、中间空缺年份、>35% 末年滞后截断警报、多年份口径冲突、重复 DOI、主要期刊/团队分布并缓存 PDF 文本至 `/app/work/extracted/`：
     ```sh
     python /skills/weekly-skill/inspect_trend_inputs.py --materials /input/materials --out /app/work/inspect.json --brief
     ```
2. **固定分母与主日期、跑四口径敏感性、选分阶段代表作并反证空白（可选 `timeline.py`）**
   - **冻结分母与主口径**：逐条记录纳排理由（入口总数须对账到排除、未决、重复与保留）；分离出版记录、修订版、报告与独立研究（同 DOI 异版分列，冲突身份不按题名自动合并）。固定单一主日期（如首次在线年）与计数单位，并列出改用见刊年时受影响的记录 ID。**仅确认覆盖的空窗才可填 0；未知年份绝不填 0；单时点或极小样本须明示无法下趋势结论。**
   - **四口径敏感性与虚假爆发防线**：按时间片同时给出总分母、主题计数、占比（`share`/`share_pct`）、较上期百分点差（`pp_delta`）及来源 ID。**基期为 0 时严禁报增长率（`growth_rate: null`）；基期为 1–2（极小基数）须报原始计数与 `pp_delta`，禁报虚高 `%` 暴涨**。若末年总篇数较前两年均值骤降 `>35%`，标为**索引滞后截断年**（剔除或归一化后再判衰退）。区分“仅背景提及”与“实际研究对象”，并在同批文献上核查四项敏感性：①**分母口径**（绝对篇数 vs 占比）、②**术语口径**（严格全称 vs 文内展开别名 vs 宽松缩写）、③**日期口径**（在线年 vs 见刊年）、④**集中度与期刊范围**（单团队 HHI/Top-1 占比、期刊/会议构成偏移 `>=25pp`），优先揭示会**翻转趋势方向**的口径。较大 CSV 语料可选用 `timeline.py`（见 [METHOD.md](METHOD.md)）：
     ```sh
     python /skills/weekly-skill/timeline.py /app/work/corpus.csv /app/work/terms.json --out /app/work/timeline.json
     ```
   - **分阶段代表作与反例检验空白**：按时间阶段（早期首创 → 方法转折 → 近期基准/综合）覆盖不同机制与流派，每篇给章节/页/表定位与入选理由（**绝不单按总被引排序**）。每条疑似研究空白必须附**已检索边界、最近反例、四类原因区分（未获全文 / 未检出 / 方法局限 / 结论冲突）及最低可推翻证据**，**严禁将“没检索到”直接等同“全领域空白”**。
3. **一步契约与算术自检（Direct-Output Auditor）**
   - 原子写入完整 `/app/output/result.json` 后运行确定性审计，硬校验契约、严格 JSON 与零占位符，并对 `topic_count <= total_count`、占比/百分比越界、零基期/极小基数增长率、空敏感性/滞后截断/集中度信号给软告警；集中一轮修复即可交付：
     ```sh
     python /skills/weekly-skill/audit_output.py --case /input/case.json --output /app/output/result.json
     ```

详细失效模式核对表、四口径反转检验矩阵与最小合成示例见 [references/RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md)、[references/EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md) 与 [METHOD.md](METHOD.md)。可选批量趋势指标体检（仅当存在结构化 CSV/TSV/JSON 语料文件时按需使用）：`python /skills/weekly-skill/scripts/trend_metrics.py --input <corpus.csv> --out /app/work/trends.json`。
