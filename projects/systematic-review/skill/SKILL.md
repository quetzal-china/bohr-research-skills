---
name: systematic-review-ledger
description: Execute a reproducible PRISMA-2020 systematic literature review with PICO/PECO protocol freezing, deterministic deduplication, dual-stage screening audit, RoB appraisal with verbatim locators, and comparability-gated meta-analysis or narrative synthesis.
---

# 系统性文献综述工作台 (PRISMA-2020)

适用于围绕明确科研问题与可核查证据集开展的系统性综述、筛选复核、趋势分析或选题评估。所有数字、引文、筛选判定与结论均以实际输入文件与原文为唯一事实源，严禁依据领域标签补造数据或隐性放宽纳排口径。

## 执行流程（严格按序推进）

### 1. 读取事实源与冻结协议 (PICO / PECO)
- 先完整读取 `/input/case.json`、`/input/task.md` 以及工作目录中实际提供的原文、PDF 或题录导出文件（不凭文件名/标签猜内容）。记录 `case_id`、`output_contract` 必需字段、允许数据源与输入边界。
- 按 PICO/PECO（Population/Problem、Intervention/Exposure、Comparator、Outcome、Study design、Time/Language/Scope）拆解研究问题，并在 `protocol` 中冻结：
  1. **条款化纳排规则**（`T1..Tn` 题录阶段、`F1..Fn` 全文阶段）及冲突裁决优先级（见 [templates.md](references/templates.md)）。
  2. **质量评价量表**（如 RoB 2 / ROBINS-I / 基准实验严谨性维度）及各维度判定口径。
  3. **可比性分组键与停止条件**（明确仅观察给定快照还是执行受控检索，禁止事后放宽）。
- 登记 `protocol.version`。若中途确需修订条款，严禁覆盖旧版：保留版本号、生效时点、受影响待复筛记录与理由并写入 `change_records`。

### 2. 检索式构造与检索溯源
- 区分**已实际执行的检索/给定语料**（`status: "observed"`）与**未来拟运行检索方案**（`status: "prospective"`），绝不混写。
- 每条检索式须记录：数据库/平台、检索日期、字段标签、布尔逻辑（受控词/MeSH + 同义自由词分段及各段意图）、时间与语言过滤、实际命中数及失败/超时状态。

### 3. 题录导入、精确去重与「记录 / 报告 / 研究」分离
- 收到 CSV/TSV/JSON/JSONL/BibTeX/RIS 原始题录导出时，先在 `/app/work` 运行确定性去重工具：
  ```bash
  python -B scripts/review.py ingest-dedup /input/export1.csv /input/export2.bib --out /app/work/dedup
  ```
- 脚本自动标准化 DOI、PMID、arXiv ID（区分基础号与 `v1/v3` 版本）、标准化题名+第一作者+年份与临床试验注册号（NCT/ISRCTN 等），并严格分离三类关系：
  - **精确重复题录**（`duplicate_of`）：同一报告同一版本被多次命中，计入去重。
  - **同报告不同版本**（`alternate_version_records`）：如 `arXiv v1` 与 `v3`，归入同一报告但注明具体读核版本。
  - **同研究多份报告**（共享 `study_id`、不同 `report_id`）：如预印本+期刊论文、主文+勘误、同注册号不同随访期，不重复计作独立研究。

### 4. 两阶段筛选与显式待判保留
- **阶段一（Title/Abstract）**：逐报告登记 `decision`（`retain` / `exclude` / `pending`）、命中 `rule_id`、依据 `reason`、审查者 `reviewer` 与 `locator`。仅 `retain` 进入全文检索。
- **阶段二（Full-Text）**：先登记全文获取状态 `access`（`read` / `partial` / `unavailable` / `not_fetched`），仅 `access == "read"` 可作出 `include` 或 `exclude`；凡未获全文或仅获部分文本，**必须**标记 `decision: "pending"`，绝不静默归入排除或纳入，且存在 `pending` 时整体 `status` 必须如实标为 `partial`。
- 支持双人独立筛选：在 `title_screen` / `full_screen` 中填写 `reviews[]`，脚本自动标记分歧报告并计算一致率与 Cohen's κ，分歧项须填写 `adjudicator` 或 `adjudication_note`。

### 5. 质量评价 (RoB) 与原文锚定
- 对每篇纳入报告按协议全部 `quality_dimensions` 逐项判定 `met` / `concern` / `unclear`，每条必须附精确原文位置（如 `§4.1 Table 1 / PDF p12`）与理由，并说明质量等级如何影响结论稳健性。
- 严格区分**未报告信息**（`unclear`）与**存在方法缺陷**（`concern`），禁止把未报告臆断为低质量。

### 6. 证据提取、可比性门控与定量/叙述综合
- 逐结局提取比较指标、设计、单位、实验条件（划分/时间点/亚组/网格等）及精确图表页码定位；标明 `origin_study` 与 `origin_type`（`original` 或 `reused`；转载旧表须填 `original_locator`，绝不计为新独立研究）。
- 按 [ledger.md](references/ledger.md) 写出 `/app/work/ledger.json` 并运行回放与校验：
  ```bash
  python -B scripts/review.py /app/work/ledger.json --out /app/work/review
  ```
- 脚本强制校验 **PRISMA-2020 全链路守恒等式**（`identified - duplicates - alt_versions == screened`、`screened - excl_tiab - pend_tiab == sought`、`sought - not_retrieved - partial == assessed`、`assessed - excl_full - pend_read == included_reports`、`included_studies <= included_reports` 及 `pending` 与 `excluded` 严格互斥），并对每个证据组执行**可比性门控**：
  - 仅当 `k >= 2` 项**独立原始研究**在结局、指标、设计、单位、干预/对照、亚组/量表完全一致且均具备有效方差/SE/CI/SD+N 时，才运行 Fixed-Effect 与 DerSimonian-Laird Random-Effects 合并效应并报告 $Q, df, p_Q, I^2, \tau^2$（若 $I^2 \ge 75\%$ 额外发出高异质性警示）。
  - 任一门控不满足时，输出结构化叙述综合并逐条列出不可合并的精确原因。

### 7. 冲突审计、边界声明与契约交付
- `summaries` 严格区分四类论断：`supported`（有原文锚点直接支撑）、`inference`（限定范围内的合理推断）、`conflict`（须来自相同可比分组且 `>= 2` 项独立原始研究；若条件不同则解释为异质性而非伪冲突）、`uncertain`（证据不足或待核查）。在 `uncertainty` 中分别写明 `coverage`、`bias`、`gaps`。
- 最终输出到 `/app/output/`：
  1. `/app/output/result.json`：原样保留 `case_id`，严格对齐题目原始 `output_contract` 的全部字段（`review.json` 是经校验的结构化底稿，用于填充契约而非替代契约）。
  2. `/app/output/review.md` 与 `/app/output/review.json`（及 `/app/output/dedup_log.md` 若执行去重）：包含 PRISMA 流转表、纳入特征表、RoB 矩阵、证据综合表与变更记录。
- 预算紧张或输入残缺时尽早保存诚实的部分结果（`partial` / `missing_material`），再按优先级核查关键全文与表格。

## 异常与边界处置规则

| 异常场景 | 强制处置方式 |
| --- | --- |
| 检索结果为空 | 如实记录 `status: "empty"`、检索式原文与日期，不伪造命中，提出受控扩检建议 |
| 数据库/接口超时或权限不足 | 记录 `status: "failed"` 或 `"timeout"` 及失败环节，标明覆盖缺口与恢复入口 |
| 全文不可得/仅摘要 | `access` 记 `unavailable` / `not_fetched` / `partial`，`decision` 记 `pending`，整体状态非 `completed` |
| 术语歧义（同概念多表述） | 在协议同义词表显式映射并保留原论文表头/术语原文，不静默改写口径 |
| 纳排条款冲突 | 按协议预设优先级裁决，将边界案例写入 `change_records` 或分歧仲裁备注 |
| 证据矛盾 | 先核查指标/单位/条件是否同组；同组独立研究记 `conflict`，不同条件归为异质性 |
| 输入材料缺失 | `status: "missing_material"`，零计数回放并写明缺失材料与无法判定原因 |

## 最小调用示例（仅作接口示意，非正式案例结果）

```bash
# 1. 原始书目去重与同研究多报告归并（示例）
python -B scripts/review.py ingest-dedup /app/work/sample.csv /app/work/sample.bib --out /app/work/dedup
# 2. 回放筛选账本、校验 PRISMA-2020 守恒并生成可比性门控综合报告（示例）
python -B scripts/review.py /app/work/ledger.json --out /app/work/review
```

字段规范与最小 JSON 示例见 [references/ledger.md](references/ledger.md)；PICO/检索式/纳排条款/RoB 量表复用模板见 [references/templates.md](references/templates.md)。
