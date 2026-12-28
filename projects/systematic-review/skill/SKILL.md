---
name: systematic-review-ledger
description: Execute a reproducible PRISMA-2020 systematic review with direct corpus inspection, PICO/PECO protocol freezing, record/report/study separation, verbatim-anchored RoB appraisal, comparability-gated synthesis, and direct output contract auditing.
---

# 系统性文献综述与证据综合 (PRISMA-2020)

适用于围绕明确科研问题与可核查语料开展的系统性文献综述、双阶段筛选、偏倚评价、证据综合与研究空白评估。全部脚本仅依赖 Python 3.10+ 标准库（可选 `pymupdf`/`pdftotext` 探查 PDF 文本层），完全离线运行。

**契约优先原则**：先读 `/input/case.json` 与 `/input/task.md`，以题目原始 `output_contract` 与 `case_id` 为唯一交付结构；**严禁强行手写冗长私有 `ledger.json` 再二次搬运**。尽早在 `/app/output/result.json` 写入含 `case_id`、原契约全部键与 `partial` 状态的初始检查点，再逐步用实测证据更新。

## 3 步轻量化执行流

1. **一步直查语料与全文可得性（Direct-Input Inspector）**
   - 直接扫描输入目录（CSV/TSV/BibTeX/RIS/JSON/JSONL/PDF/MD/TXT），一次拿到记录数、精确 DOI 重复簇、arXiv 版本演进（`v1`/`v3`）、同研究多报告线索（预印本+期刊、勘误、同临床注册号）及 PDF 全文可读性（防无文本层扫描件或加密 PDF 误判）：
     ```sh
     python /skills/weekly-skill/scripts/inspect_corpus.py --materials /input/materials --out /app/work/inspect.json
     ```
2. **协议冻结、两阶段筛选、RoB 评价与可比性门控综合**
   - **冻结 PICO/PECO 协议**：条款化写明题录与全文纳排规则（`T1..Tn` / `F1..Fn`）、优先级与质量评价维度；任何中途修订必须保留旧版本与 `change_records`，禁止隐性放宽口径。严格区分**已观测检索/语料 (`observed`)**与**拟执行检索方案 (`prospective`)**。
   - **分离「记录 / 报告 / 研究」**：精确重复题录去重；同报告不同版本（`v1`/`v3`）归入同一报告注明读核版；同研究多报告（预印本+期刊、主文+勘误、同注册号随访）共享 `study_id`，绝不重复计作独立研究。
   - **两阶段筛选与 `pending != excluded`**：仅 `access == "read"` 的全文可作 `include` 或 `exclude`；凡全文不可得、未取或仅获部分文本，**必须标 `pending`**（绝不静默归入排除），且存在 `pending` 时整体 `status` 必须为 `partial`。
   - **原文锚定 RoB 与可比性门控**：每条质量判定（`met`/`concern`/`unclear`，不把未报告臆断为缺陷）与证据数值必须附精确原文定位（如 `§4.1 Table 1 / PDF p12`）；转载旧表标 `reused` 与 `original_locator`，不计作新独立研究。仅当 `k >= 2` 项独立原始研究在结局/指标/设计/单位/干预对照/亚组一致且具方差数据时才做定量合并，否则输出叙述综合并逐条写明不可合并原因。
   - *可选增强工具*：仅当需对大批量多格式书目自动去重或计算 DerSimonian-Laird 随机效应合并时，按需调用 `scripts/review.py ingest-dedup` 或 `scripts/review.py replay`（规范见 [references/ledger.md](references/ledger.md)）。
3. **一步契约与 PRISMA 守恒自检（Direct-Output Auditor）**
   - 直接对 `/app/output/result.json` 运行确定性审计，校验契约、PRISMA-2020 守恒等式、`included_studies <= included_reports`、`pending` 与 `excluded` 互斥、未读全文禁止终判及 DOI 真实性；若退出码为 1，按 `fix_items` 一轮定点修复：
     ```sh
     python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input/materials
     ```

## 论断分级与反误判红线

- **四类论断严格分离**：`supported`（有原文锚点直接支撑）、`inference`（有界合理推断）、`conflict`（须同可比分组且 `>= 2` 项独立原始研究；条件不同归为异质性而非伪冲突）、`uncertain`（证据不足或待复核）。在 `uncertainty` 分列 `coverage`、`bias`、`gaps`。
- **绝对红线**：不以领域标签补造数据；不把拟定检索方案 (`prospective`) 写成已完成检索 (`observed`)；不宣称本地快照代表全球文献完备性；不把转载旧表或同研究多报告重复计为独立研究；检索为空或材料缺失时如实标 `empty` / `missing_material`。

完整失败模式核对表、PRISMA 守恒方程、可比性门控决策表与合成示例见 [references/RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) 与 [references/templates.md](references/templates.md)。可选 PRISMA 流程守恒与 RoB/GRADE 一致性检查：`python /skills/weekly-skill/scripts/verify_prisma.py /app/work/prisma.json --out /app/work/prisma_check.json`。
