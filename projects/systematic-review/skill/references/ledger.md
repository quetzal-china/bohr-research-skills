# 可回放筛选账本与工具接口规范

运行环境：Python 3.10+ 纯标准库（无第三方必选依赖）。所有文件使用 UTF-8 编码。

## 1. CLI 命令

### 1.1 书目导入与两层去重（`ingest-dedup`）

支持 `.csv`、`.tsv`、`.json`、`.jsonl`、`.bib`（BibTeX）、`.ris`（RIS）混合批量输入：

```bash
python -B scripts/review.py ingest-dedup pubmed.ris scopus.csv arxiv.bib --out dedup-out
```

输出：
- `dedup-out/dedup_log.json`：含 `summary` 汇总统计、标准化 `records`（保留原 `source_record_id`、`source_file`、`canonical_record_id`、标准化 `identifiers`、`duplicate_of`、`match_basis`、`report_id`、`study_id`、`relation_to_primary`）及 `study_clusters`、`multi_report_study_clusters`。
- `dedup-out/dedup_log.md`：可读的去重统计表与同研究多报告（预印本/期刊、勘误、同临床试验注册号）归并明细表。

两层去重逻辑：
1. **精确重复（`exact_duplicate`）**：相同规范化 DOI（排除勘误或不同 arXiv 版本）、相同 PMID、相同 arXiv 基础号且同版本、或相同规范化题名 + 第一作者姓 + 年份 + 同报告类别且无标识符冲突 → 填入 `duplicate_of`。
2. **同研究关联（不计为精确重复）**：
   - 同 arXiv 基础号不同版本（如 `v1` vs `v3`）→ `alternate_version_same_report`（同 `report_id`、同 `study_id`）。
   - 预印本与期刊/会议正式发表版本 → `same_study_preprint_published_pair`（不同 `report_id`、共享 `study_id`）。
   - 主文与 Erratum/Corrigendum/Correction → `same_study_erratum_or_correction`（不同 `report_id`、共享 `study_id`）。
   - 共享临床试验/方案注册号（`NCT` / `ISRCTN` / `ChiCTR` / `ACTRN` / `EUCTR` / `CRD`）→ `same_study_shared_trial_id:<ID>`（不同 `report_id`、共享 `study_id`）。

### 1.2 账本回放、PRISMA-2020 守恒校验与证据综合

兼容两种等价调用方式：

```bash
python -B scripts/review.py ledger.json --out review-output
python -B scripts/review.py replay ledger.json --out review-output
```

输出：
- `review-output/review.json`：完整校验后的结构化结果，含 `flow`、`prisma_audit`（守恒校验与排除原因分布、双人一致性）、`records`、`reports`、`quality`、`evidence_matrix`、`synthesis_groups`（含可比性门控结论与定量/叙述综合）、`main_result`、`uncertainty`、`change_records`。
- `review-output/review.md`：出版级 Markdown 综述报告（含 PICO 拆解表、结论回链表、检索溯源表、PRISMA-2020 流转表、纳入特征表、RoB 矩阵、可比性门控定量/叙述综合表、冲突与边界审计及变更日志）。

---

## 2. `ledger.json` 字段规范

| 顶层键 | 必需/可选字段与校验规则 |
| --- | --- |
| `case_id`, `status` | 原始案例标识；`status` 取 `completed`、`partial`、`missing_material` 或 `failed`。只要存在任意 `title_pending` 或 `full_pending` 报告，`status` 不得为 `completed`。 |
| `protocol` | 必需：`version`、`question`、`scope`、`stop_rule`、`rules`（每条含 `id`, `stage`=`title\|full`, `decision`=`retain\|include\|exclude\|pending`, `reason`）、`searches`（每条含 `id`, `database`, `date`, `query`, `filters`, `status`）、`quality_dimensions`（非空唯一字符串数组）。可选：`pico`（键值对象，如 `P`/`I`/`C`/`O`/`S`/`T`）。 |
| `records` | 每条必需：`id`、`report_id`、`search_id`、`title`、`version`、`url`。可选：`duplicate_of`（仅可指向同 `report_id` 且同 `version` 的非重复记录）。 |
| `reports` | 每条必需：`id`、`study_id`、`primary_record`、`label`、`title_screen`。`title_screen.decision == "retain"` 时必需 `full_screen`；否则 `full_screen` 必须省略或为 `null`。 |
| `title_screen` / `full_screen` | 必需：`decision`、`rule_id`（必须与 `protocol.rules` 阶段和决定完全一致）、`reason`、`reviewer`、`locator`。`full_screen` 另必需 `access`（`read` \| `partial` \| `unavailable` \| `not_fetched`；非 `read` 时 `decision` 必须为 `pending`）。可选双人筛选：`reviews`（`>=2` 位不重复审查者的 `{reviewer, decision, rule_id, reason}` 数组）；若审查者分歧，必需提供 `adjudicator` 或 `adjudication_note`。 |
| `quality` | 每篇纳入报告必须覆盖 `protocol.quality_dimensions` 全部维度且不重复。每条必需：`report_id`、`dimension`、`judgment`（`met` \| `concern` \| `unclear`）、`record_id`、`location`、`rationale`。 |
| `evidence` | 每条必需：`id`、`report_id`、`record_id`、`origin_study`、`origin_type`（`original` \| `reused`；`reused` 另需 `original_locator`）、`outcome`、`metric`、`design`、`unit`、`conditions`、`location`。按 `kind` 区分：<br>- `numeric`（默认）：必需 `intervention`、`comparator`、`intervention_value`、`comparator_value`；可选定量方差字段 `effect_measure`（`MD` \| `SMD` 等）、`effect_size`、`se`、`variance`、`ci_low`/`ci_high`、或双臂 `intervention_sd`/`intervention_n`/`comparator_sd`/`comparator_n`；可选分层核对字段 `scale`、`subgroup`、`population`、`timepoint`、`poolable`（设 `false` 可强制禁止合并）、`incomparability_reason`。<br>- `effect_size`：直接提供 `effect_size` 及可选方差字段与比较标签。<br>- `narrative`：必需 `observation`。 |
| `summaries` | 每条必需：`id`、`scope`、`finding`、`kind`（`supported` \| `inference` \| `uncertain` \| `conflict`）、`evidence_ids`（非 `uncertain` 不可为空；`conflict` 要求所有引用属于同一 `(outcome, metric, design, unit)` 分组且来自 `>=2` 项独立 `origin_study`）。 |
| `uncertainty` | 必需：`coverage`、`bias`、`gaps`。 |
| `change_records` | 可选数组，记录协议修订或复核纠偏（`version`、`report_id`、`previous`、`current`、`locator`、`reason`）。 |

---

## 3. 自动校验的 PRISMA-2020 守恒等式

`review.py` 在每次回放时自动强制断言：
1. `identified_records - duplicates_removed - alternate_versions_linked == screened_reports`
2. `screened_reports - excluded_title_abstract - pending_title_abstract == sought_for_retrieval`
3. `sought_for_retrieval - not_retrieved - partially_retrieved == assessed_fulltext`
4. `assessed_fulltext - excluded_fulltext - pending_fulltext_after_read == included_reports`
5. `included_studies <= included_reports`
6. `pending`（题录待判 + 全文未取/部分/待判）与 `excluded`、`included_reports` 两两严格互斥。
7. 全文排除原因分项计数之和严格等于 `excluded_fulltext`。

---

## 4. 可比性门控与定量合并规则

每个 `(outcome, metric, design, unit)` 分组中，仅纳入 `origin_type == "original"` 的记录进入定量合并评估（`reused` 转载记录自动排除防重复计数）。满足以下**全部**条件才运行 Fixed-Effect (IV) 与 DerSimonian-Laird Random-Effects 合并效应并输出 $Q, df, p_Q, I^2, \tau^2$：
- 均为数值/效应量证据（非 `narrative`）且未被显式标记 `poolable: false`；
- 至少包含 `k >= 2` 项独立 `origin_study`，且每项研究仅贡献 1 条独立汇总行（同研究多亚组/多网格行不直接当作独立研究合并）；
- `intervention`/`comparator`（及可选的 `scale`、`subgroup`、`population`、`timepoint`、`effect_measure`）完全一致；
- 每项独立研究均有合法正方差（`variance`、`se`、95% CI 或双臂 `sd` + `n >= 2`）。

任一条件不满足时，`aggregation` 设为 `"descriptive_only"`，并在 `incomparability_reasons` 中逐条说明原因。

---

## 5. 最小示意输入（示例，非正式案例结果）

### 示例 A：材料缺失时的最小合法账本

```json
{
  "case_id": "demo-missing-example",
  "status": "missing_material",
  "protocol": {
    "version": "1.0",
    "question": "同数据集上哪些方法的误差更低？",
    "scope": "所给文献附件",
    "stop_rule": "浏览全部给定附件",
    "rules": [],
    "searches": [],
    "quality_dimensions": ["可复核"]
  },
  "records": [],
  "reports": [],
  "quality": [],
  "evidence": [],
  "summaries": [
    {"id": "S1", "scope": "给定材料", "finding": "缺少文献附件，当前无法判定", "kind": "uncertain", "evidence_ids": []}
  ],
  "uncertainty": {"coverage": "原始资料缺失", "bias": "无法评估", "gaps": "需补齐题录与论文全文"}
}
```

### 示例 B：可定量合并的证据行片段（DerSimonian-Laird 示意）

```json
{
  "id": "EV-RCT-1",
  "report_id": "REP-1",
  "record_id": "REC-1",
  "origin_study": "STU-1",
  "origin_type": "original",
  "outcome": "Systolic BP change",
  "metric": "Mean difference",
  "design": "Parallel RCT",
  "unit": "mmHg",
  "conditions": "12-week follow-up, adults",
  "location": "Table 2 / PDF p6",
  "intervention": "Drug A",
  "comparator": "Placebo",
  "intervention_value": -8.4,
  "comparator_value": -2.1,
  "intervention_sd": 6.0,
  "intervention_n": 60,
  "comparator_sd": 6.2,
  "comparator_n": 60,
  "effect_measure": "MD"
}
```
