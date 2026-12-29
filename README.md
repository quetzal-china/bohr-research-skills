<p align="center">
  <img src="assets/hero-banner.svg" alt="Bohr Research Skills — 44 Reproducible Scientific Workflow Skills &amp; Deterministic Plotting Suites" width="100%">
</p>

<p align="center">
  <a href="#complete-44-project-catalog"><img src="https://img.shields.io/badge/Projects-44%20Skill%20Suites-2B5E4E?style=flat-square&labelColor=141413" alt="44 Projects"></a>
  <a href="#complete-44-project-catalog"><img src="https://img.shields.io/badge/Scientific%20Tracks-10%20Domains-55524C?style=flat-square&labelColor=141413" alt="10 Scientific Tracks"></a>
  <a href="#quickstart--verification"><img src="https://img.shields.io/badge/Python-3.10%2B%20Stdlib--First-55524C?style=flat-square&labelColor=141413" alt="Python 3.10+ Stdlib-First"></a>
  <a href="#flagship-highlights"><img src="https://img.shields.io/badge/Flagship%20Tests-274%20Passed%20Offline-2B5E4E?style=flat-square&labelColor=141413" alt="274 Flagship Tests Passed"></a>
  <a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/Audit%20Policy-Warn--First%20%26%20Pack--Checked-9B6A26?style=flat-square&labelColor=141413" alt="Warn-First Policy"></a>
  <a href="https://quetzal-china.github.io/bohr-research-skills/"><img src="https://img.shields.io/badge/Workbench-19%20Offline%20Explorers-C85D3E?style=flat-square&labelColor=141413" alt="Live Workbench"></a>
</p>

<p align="center">
  <strong>44 self-contained, offline-replayable scientific workflow skills &amp; publication-grade deterministic plotting suites.</strong><br>
  Every claim traces back to raw rows, versioned citations, or exact coordinates — never silent guesswork.
</p>

<p align="center">
  <a href="#overview--design-philosophy">Design</a> ·
  <a href="#start-from-a-question--real-outputs">Real Outputs</a> ·
  <a href="#flagship-highlights">Flagship Suites</a> ·
  <a href="#complete-44-project-catalog">44-Project Catalog</a> ·
  <a href="#quickstart--verification">Quickstart</a> ·
  <a href="#scope--limitations">Limitations</a>
</p>

```bash
# Run a zero-dependency offline audit directly from the repository root
python -B projects/research-inquiry/examples/demo.py
```

---

## Overview & Design Philosophy

**Bohr Research Skills** (`quetzal-china/bohr-research-skills`) curates **44 independent scientific engineering projects** spanning literature auditing, systematic evidence synthesis, statistical & manuscript verification, and journal-compliant figure generation (`Nature` / `Cell Press` / `TIFF` / `PDF` / `EPS` preflight).

Each project lives in `projects/<slug>/` with its own installable `skill/` bundle, reproducible offline examples (including **19 single-file offline HTML explorers**), deterministic calculators, automated `pytest` suites, and a `tools/pack_check.py` hygiene gate.

### Why Audited Skills Instead of Unconstrained Prompts?

| Scientific Failure Trap | Naive LLM Behavior | Audited Bohr Skill (Verified in Repo) |
|---|---|---|
| **Same Mean, Changed Denominator** (`manuscript-evidence`) | Sees `42.1 ppb` unchanged between v1 and v2 and leaves the text untouched. | Detects `changed_scope_keys` (`4673/111` vs `4887/116` days) and flags every bound paragraph in [review.html](projects/manuscript-evidence/examples/review.html). |
| **Title / Author & MathML Discrepancies** (`search-coverage`) | Silently drops or auto-merges conflicted DOIs, inflating recall numbers. | Isolates `2` PLOS author/title disputes and `11` PRL Vol. 124 Issue 10 MathML title conflicts into `pending_references` for human adjudication. |
| **Cherry-Picked Evidence & Over-Generalization** (`research-inquiry`) | Generalizes SH0ES vs Planck (`4.89σ`) to all local measurements without checking counterexamples. | Replays all `64` source-retention subsets and `5 × 4` family-ablation cells, exposing exactly when the TRGB counterexample (`1.35σ`) breaks generalization. |
| **Silent Artwork & Preflight Rejection** (`s01-xrd-repair` / `s06-journal-export`) | Corrupts `PDF#71-2194` into subscripts or exports low-DPI / transparent PDFs that fail journal checks. | 118-element lexical parser protects card IDs (`issues.json == []` when clean); independent file preflight catches Type 3 fonts, alpha, and `< 0.5 pt` strokes. |

### Four-Stage Reproducible Architecture

<p align="center">
  <img src="assets/architecture.svg" alt="Four-Stage Reproducible Skill Architecture: Contract-First SKILL.md -> Zero-Friction Direct Inspector -> Optional Deterministic Calculators -> Lesson #13 Warn-First Auditor" width="100%">
</p>

```mermaid
flowchart LR
    A["1. Contract-First<br/>skill/SKILL.md"] --> B["2. Direct Inspector<br/>examples/demo.py &amp; *.html"]
    B --> C["3. Deterministic Calculators<br/>skill/*.py &amp; scripts/"]
    C --> D["4. Warn-First Auditor<br/>audit JSON + pack_check.py"]
    D -. "Disputes / Gaps -> Human Review" .-> A
```

---

## Start from a Question & Real Outputs

- **改变分母，结论会反过来吗？** [论文篇数与占比](projects/trend-audit/README.md)比较会议扩容和缩写的影响；[配方与龄期](projects/analysis-pipeline/README.md)比较按行计算和按共同配方计算的强度差。
- **相同的数字，能作同一种解释吗？** [跨版本问答](projects/library-answers/README.md)把准确率绑定到出处；[来源表到幻灯片](projects/paper-slides/README.md)保留行列位置；[从测量到断言](projects/nanopub-ledger/README.md)用量纲区分相同数值；[双版本口径审阅](projects/manuscript-evidence/examples/review.html)揭示同为 `42.1 ppb` 时分母从 111 天变为 116 天。
- **应该先读哪几篇？** [筛选队列](projects/screening-priorities/README.md)按阅读预算回放。若来源发生变化，可以[检查新增文献](projects/literature-watch/README.md)，再[查看哪些结论受影响](projects/research-inquiry/README.md)。
- **线上与离线工作台：** [打开科研工作台](https://quetzal-china.github.io/bohr-research-skills/) 或 [系统综述证据浏览器](https://quetzal-china.github.io/bohr-research-skills/projects/systematic-review/examples/flow.html)（所有 HTML 交互浏览器均在浏览器本地运行，支持单文件离线打开）。
- **直接查看真实产物：**
  - [三源检索到系统综述](examples/literature-screening/)：把 4 条跨库题录归并为 2 份待审报告，来源逐条可查。
  - [离线证据浏览器](projects/data-cleaning/examples/evidence.html)：区分零值与低于检出限，逐行回看原始读数与换算因子。
  - [四页演示稿预览](projects/slide-adapter/assets/preview.png) 与 [双渲染器验收记录](projects/slide-adapter/DEMO_VALIDATION.md)：PowerPoint 与 LibreOffice 同算例实测对比。
  - [NIST Longley 复现实验](projects/method-reproduction/README.md)：代码跑通且 $R^2$ 一致时，逐项核对 7 个认证回归系数与容差。
  - [材料研究的近邻比较报告](projects/research-novelty/examples/materials-assessment.md)：列出直接先例、部分重合项与未取得全文的证据缺口。

---

## Flagship Highlights

All test counts below were locally executed and verified offline (`PYTHONDONTWRITEBYTECODE=1 python -B -m pytest -p no:cacheprovider -q` + `python -B tools/pack_check.py`).

| Flagship Project | Track | Verified Offline Tests | 1-Line Replay / CLI Entrypoint |
|---|---|---:|---|
| [**research-inquiry**](projects/research-inquiry/README.md) | Systematic Synthesis | `28 passed` | `python projects/research-inquiry/examples/demo.py` |
| [**search-coverage**](projects/search-coverage/README.md) | Literature Search | `34 passed` | `python projects/search-coverage/examples/demo.py` |
| [**manuscript-evidence**](projects/manuscript-evidence/README.md) | Scientific Writing | `24 passed` | `python projects/manuscript-evidence/examples/demo.py --out output/papers` |
| [**s01-xrd-repair**](projects/s01-xrd-repair/README.md) | Deterministic Plotting | `50 passed` (+1 opt.) | `python -X utf8 projects/s01-xrd-repair/skill/fix_figure.py <pack_dir> <out_dir>` |
| [**s02-battery-cycles**](projects/s02-battery-cycles/README.md) | Deterministic Plotting | `6 passed` (+1 opt.) | `python -X utf8 projects/s02-battery-cycles/skill/plot_cycles.py <data.csv> <req.json> <out_dir>` |
| [**s03-fluorescence-panels**](projects/s03-fluorescence-panels/README.md) | Deterministic Plotting | `7 passed` (+1 opt.) | `python -X utf8 projects/s03-fluorescence-panels/skill/make_figure.py <in_dir> <out_dir>` |
| [**s04-bio-errorbars**](projects/s04-bio-errorbars/README.md) | Deterministic Plotting | `13 passed` | `python -X utf8 projects/s04-bio-errorbars/skill/make_plot.py <raw.csv> <design.json> <out_dir>` |
| [**s06-journal-export**](projects/s06-journal-export/README.md) | Deterministic Plotting | `22 passed` | `python -X utf8 projects/s06-journal-export/skill/export_artwork.py <spec.json> <plot.py> <out_dir>` |
| [**argument-review**](projects/argument-review/README.md) | Peer Review | `21 passed` | `python -B projects/argument-review/examples/demo.py` |
| [**methods-review**](projects/methods-review/README.md) | Peer Review | `19 passed` | `python -B projects/methods-review/examples/demo.py --out demo-output` |
| [**feasibility-check**](projects/feasibility-check/README.md) | Experimental Design | `23 passed` | `python projects/feasibility-check/examples/demo.py` |
| [**quality-evidence**](projects/quality-evidence/README.md) | Peer Review | `27 passed` | `python projects/quality-evidence/examples/demo.py` |

> **Flagship Subtotal:** **274 offline unit/integration tests passed** across these 12 featured suites (plus 3 optional external example-pack tests on `s01`–`s03`), with **12/12 `pack_check.py` passing**.

---

## Complete 44-Project Catalog

<!-- projects -->

### Track 1 · Publication-Grade Deterministic Plotting & Preflight (5)

| 项目及使用说明 | 可复核的产物 | 规范与测试 |
|---|---|---|
| [XRD 双分图自检与无损修复](projects/s01-xrd-repair/README.md) | 对照 `data.json` 原位修复峰位、118 元素化学式下标、颜色一致性、刻度与碰撞，重导出 600 DPI PNG 与零误报 `issues.json`。 | `50 passed` · `pack_check` |
| [电池充放电与循环性能自动出图](projects/s02-battery-cycles/README.md) | 解析新威/蓝电/Arbin/BioLogic 异构 CSV，剔除静置段并拼接 CC+CV，输出 Nature 栏宽可编辑 SVG（带 `gid`）与 300 DPI PNG。 | `6 passed` · `pack_check` |
| [荧光显微多面板组图与精确比例尺](projects/s03-fluorescence-panels/README.md) | 解析 16 位 OME-TIFF 或 TIFF+JSON，统一跨样品线性 LUT、色盲安全 Merge 与独立矢量比例尺，输出 SVG/PDF/PNG 与 `figure_info.json`。 | `7 passed` · `pack_check` |
| [生物学样本量与误差线规范出图](projects/s04-bio-errorbars/README.md) | 先按生物学个体聚合技术重复，严格区分线性/对数尺度与 SD/SEM/95% CI，输出可几何逆推的 SVG、600 DPI PNG 与英文图注。 | `13 passed` · `pack_check` |
| [期刊合规投稿图导出与技术预检](projects/s06-journal-export/README.md) | 不改作图脚本直出合规 TIFF/PDF/EPS（栏宽、嵌入/转曲、白底去透明、最小线宽、有效 DPI），并读取导出文件生成实测 `preflight.json`。 | `22 passed` · `pack_check` |

### Track 2 · Literature Search, Coverage & Screening (5)

| 项目及使用说明 | 可复核的产物 | 官方赛题 |
|---|---|---|
| [多库联合文献检索](projects/federated-search/README.md) | 跨库收集小页元数据，再离线回放并追溯合并及未读取的结果。 | [题面](https://play.bohrium.com/challenge/challenge-5c918ff0) |
| [检索覆盖与遗漏分析](projects/search-coverage/README.md) | 用独立参考集对照两轮补检，单列已返回但身份有争议的文献。 | [题面](https://play.bohrium.com/challenge/challenge-0467f5db) |
| [文献筛选与排序](projects/screening-priorities/README.md) · [离线页](projects/screening-priorities/examples/budget.html) | 按会议年调整阅读预算，回查 479 条记录的候选顺序和漏项。 | [题面](https://play.bohrium.com/challenge/challenge-2dd1f64c) |
| [增量文献追踪](projects/literature-watch/README.md) | 复盘 11 条版本记录和五个采样点，分开旧文重新索引与真正的新发现。 | [题面](https://play.bohrium.com/challenge/challenge-1e85736f) |
| [专利与技术文献检索](projects/patent-trail/README.md) | 在同一类文具上分开申请、授权、更正作用范围和待确认事项。 | [题面](https://play.bohrium.com/challenge/challenge-ad3e9357) |

### Track 3 · Systematic Synthesis, Research Inquiry & Frontier Trends (4)

| 项目及使用说明 | 可复核的产物 | 官方赛题 |
|---|---|---|
| [系统性文献综述](projects/systematic-review/README.md) · [离线页](projects/systematic-review/examples/flow.html) | 区分文献记录、报告与研究，复核筛选计数、纳排理由和证据表。 | [题面](https://play.bohrium.com/challenge/challenge-51977f9b) |
| [深度研究](projects/research-inquiry/README.md) | 撤去来源后重算证据支持，区分少了支持、少了反例和上游失效。 | [题面](https://play.bohrium.com/challenge/agent-f8fb8bda) |
| [科研选题与创新性核查](projects/research-novelty/README.md) | 将备选课题与近邻工作比较，区分已覆盖问题和仍需验证的假设。 | [题面](https://play.bohrium.com/challenge/challenge-041f89c5) |
| [前沿趋势分析](projects/trend-audit/README.md) · [离线页](projects/trend-audit/examples/explore.html) | 在 4,551 条 ACL 出版记录上切换术语口径，解释数量与占比为何相反。 | [题面](https://play.bohrium.com/challenge/challenge-073af7d3) |

### Track 4 · Peer Review, Quality & Argument Verification (5)

| 项目及使用说明 | 可复核的产物 | 官方赛题 |
|---|---|---|
| [论文论证审查](projects/argument-review/README.md) | 对照两个公开版本的摘要，逐处检验引文归属。 | [题面](https://play.bohrium.com/challenge/challenge-16d4414d) |
| [引文与事实核验](projects/citation-audit/README.md) | 把稿件原句与来源摘录定位到可重查的文本位置，标出部分支持和待补证项。 | [题面](https://play.bohrium.com/challenge/challenge-cbe96f01) |
| [研究设计与统计审查](projects/methods-review/README.md) | 按实验单位复核重复测量与配对证据。 | [题面](https://play.bohrium.com/challenge/challenge-9e7302fd) |
| [研究质量评估](projects/quality-evidence/README.md) · [离线页](projects/quality-evidence/examples/recheck.html) | 查清峰值和多次平均值分别回答什么问题，检查方法和训练预算的证据。 | [题面](https://play.bohrium.com/challenge/challenge-bace1c46) |
| [批注与版本核对](projects/reading-annotations/README.md) | 回查同一论文的首页摘要和第八页，区分换版和同版内部数值冲突。 | [题面](https://play.bohrium.com/challenge/challenge-c050aaed) |

### Track 5 · Document Parsing, Formula Reading & Translation (4)

| 项目及使用说明 | 可复核的产物 | 官方赛题 |
|---|---|---|
| [科研文档解析](projects/document-structure/README.md) · [离线页](projects/document-structure/examples/order.html) | 比较不同解析路径的分栏阅读顺序，检查图中文字对排序的影响。 | [题面](https://play.bohrium.com/challenge/product-arena-08-3027d350) |
| [科研图表解析](projects/figure-evidence/README.md) · [离线页](projects/figure-evidence/examples/explore.html) | 从 NOAA 图像恢复两组观测，对照原表定位缺口和精度限制。 | [题面](https://play.bohrium.com/challenge/challenge-f35e4ca5) |
| [论文公式核读](projects/formula-reading/README.md) | 从 MathML 保留公式结构，对有来源的代入值检查量纲和定义域。 | [题面](https://play.bohrium.com/challenge/challenge-7c37626c) |
| [科研文献翻译](projects/translation-proof/README.md) · [离线页](projects/translation-proof/examples/proof.html) | 复核上下标、否定范围、术语和版本，浏览改动与合法异译。 | [题面](https://play.bohrium.com/challenge/product-arena-01-5a9928c1) |

### Track 6 · Knowledge Extraction, Normalization & Claim Graphs (4)

| 项目及使用说明 | 可复核的产物 | 官方赛题 |
|---|---|---|
| [多文档比较与整合](projects/paper-matrix/README.md) · [离线页](projects/paper-matrix/examples/inspect.html) | 从五篇论文逐格回看指标、单位和实验条件，隔离表文矛盾。 | [题面](https://play.bohrium.com/challenge/challenge-95061011) |
| [文献数据标准化](projects/literature-normalize/README.md) · [离线页](projects/literature-normalize/examples/inspect.html) | 同一个天文事件的相同中心值未必来自同一次分析，逐项比较不对称误差。 | [题面](https://play.bohrium.com/challenge/challenge-f4bca185) |
| [纳米出版](projects/nanopub-ledger/README.md) · [离线页](projects/nanopub-ledger/examples/inspect.html) | 把带物理量、来源和方法的单条测量导出为四个 RDF 命名图。 | [题面](https://play.bohrium.com/challenge/product-arena-09-0e8befd4) |
| [文献知识图谱](projects/claim-graph/README.md) · [离线页](projects/claim-graph/examples/inspect.html) | 追踪关系的样本范围，分开直接使用、明确排除和转述。 | [题面](https://play.bohrium.com/challenge/product-arena-10-760d1a0b) |

### Track 7 · Data Cleaning, Statistical Analysis & Reproducibility (6)

| 项目及使用说明 | 可复核的产物 | 官方赛题 |
|---|---|---|
| [科研数据清洗](projects/data-cleaning/README.md) · [离线页](projects/data-cleaning/examples/evidence.html) | 按字段字典换算单位，区分零值与检出限；用行级台账对账。 | [题面](https://play.bohrium.com/challenge/challenge-a0e888fa) |
| [可追溯科研图表](projects/evidence-plots/README.md) | 把图中的样本数、汇总量与不确定性连回原始数据。 | [题面](https://play.bohrium.com/challenge/challenge-9562cc8d) |
| [多步骤数据分析](projects/analysis-pipeline/README.md) · [离线页](projects/analysis-pipeline/examples/explore.html) | 对照按行和按共同配方的混凝土强度差，从原表追至图表和分析报告。 | [题面](https://play.bohrium.com/challenge/agent-6aefb2fd) |
| [统计分析与解释](projects/statistical-analysis/README.md) · [离线页](projects/statistical-analysis/examples/intervals.html) | 对照逐项与同时区间，检查事后选取显著结果的风险。 | [题面](https://play.bohrium.com/challenge/challenge-c0e1e220) |
| [论文方法复现与核验](projects/method-reproduction/README.md) · [离线页](projects/method-reproduction/examples/compare.html) | 将实际计算结果与有来源的参考量和容差逐项核对。 | [题面](https://play.bohrium.com/challenge/challenge-da62e8d4) |
| [实验异常与重复测量](projects/experiment-anomaly/README.md) | 用 NIST 载荷传感器数据辨别最大读数与最大重复测量差异。 | [题面](https://play.bohrium.com/challenge/challenge-8354c69a) |

### Track 8 · Experimental Design, Parameter Optimization & Feasibility (3)

| 项目及使用说明 | 可复核的产物 | 官方赛题 |
|---|---|---|
| [实验方案设计](projects/design-trial/README.md) · [离线页](projects/design-trial/examples/grids.html) | 在固定求值预算内分配验证网格，展示会同时骗过多个网格的反例。 | [题面](https://play.bohrium.com/challenge/challenge-cf1995b5) |
| [实验参数的约束与敏感性](projects/parameter-advisor/README.md) | 在有来源的有限参数范围中核对预算、误差和候选方案。 | [题面](https://play.bohrium.com/challenge/challenge-ec02b694) |
| [方案可行性评估](projects/feasibility-check/README.md) | 将预算、预约及资源冲突映射到可复算排期，区分无解与搜索未完成。 | [题面](https://play.bohrium.com/challenge/challenge-2e2c5820) |

### Track 9 · Scientific Writing, LaTeX & Academic Presentations (5)

| 项目及使用说明 | 可复核的产物 | 官方赛题 |
|---|---|---|
| [学术论文写作](projects/manuscript-evidence/README.md) · [离线页](projects/manuscript-evidence/examples/review.html) | 同一张数据表更换纳入条件，检查均值不变时正文分母是否及时更新。 | [题面](https://play.bohrium.com/challenge/challenge-308a6fdc) |
| [LaTeX 写作与编译](projects/latex-build/README.md) | 编译并检查交叉引用、公式与可阅读的 PDF。 | [题面](https://play.bohrium.com/challenge/product-arena-07-865de7e4) |
| [论文转学术演示稿](projects/paper-slides/README.md) · [离线页](projects/paper-slides/examples/inspect.html) | 同一张论文表中两处数值相同，按行、列和指标绑定到幻灯片。 | [题面](https://play.bohrium.com/challenge/ppt-c7b80f0d) |
| [学术演示稿编辑](projects/deck-revisions/README.md) · [离线页](projects/deck-revisions/examples/inspect.html) | 按播放顺序定位目标，分别检查正文、讲稿与未授权更改的页面。 | [题面](https://play.bohrium.com/challenge/ppt-6ad93034) |
| [学术演示文稿模板适配](projects/slide-adapter/README.md) | 迁移可编辑的演示内容，检查目标母版、版式和导出预览。 | [题面](https://play.bohrium.com/challenge/ppt-710fbc72) |

### Track 10 · Research Library Management, Recovery & QA (3)

| 项目及使用说明 | 可复核的产物 | 官方赛题 |
|---|---|---|
| [文献与资料分类](projects/library-classifier/README.md) | 按来源信息整理文件，通过哈希核实复用和恢复。 | [题面](https://play.bohrium.com/challenge/challenge-666fefb0) |
| [资料库归档与恢复](projects/library-recovery/README.md) | 从副本恢复原路径，核对别名和哈希，保留用户后续编辑。 | [题面](https://play.bohrium.com/challenge/challenge-2bfd9194) |
| [科研知识库问答](projects/library-answers/README.md) | 同一准确率在两个版次中对应不同增益，按页、版次和授权核对。 | [题面](https://play.bohrium.com/challenge/challenge-80dd5ddc) |

---

## Quickstart & Verification

### 60-Second Offline Replay (Stdlib-First Research Workflows)

```bash
git clone https://github.com/quetzal-china/bohr-research-skills.git
cd bohr-research-skills

# Example: replay Hubble-tension ablation & run its 28 offline tests
cd projects/research-inquiry
python examples/demo.py
PYTHONDONTWRITEBYTECODE=1 python -B -m pytest -p no:cacheprovider -v
python -B tools/pack_check.py
```

### Deterministic Plotting Suites (`s01`–`s06`)

Plotting suites run offline with standard scientific Python packages (`matplotlib`, `numpy`, `scipy`, `pandas`, `Pillow`, `PyMuPDF`, `pypdf` — see each project's `README.md` for exact dependencies):

```bash
cd projects/s01-xrd-repair
PYTHONDONTWRITEBYTECODE=1 python -X utf8 -B -m pytest -p no:cacheprovider -v tests/test_s01.py
python -X utf8 -B tools/pack_check.py
```

---

## Repository Layout

```text
bohr-research-skills/
├── assets/                     # Vector banner & architecture SVG diagrams
│   ├── hero-banner.svg
│   └── architecture.svg
├── examples/                   # Cross-project end-to-end showcase bundles
│   └── literature-screening/
├── projects/                   # 44 self-contained scientific skill projects
│   ├── research-inquiry/       #   ├── README.md        (usage, boundaries & verification)
│   ├── search-coverage/        #   ├── skill/           (installable Skill bundle: SKILL.md, scripts)
│   ├── manuscript-evidence/    #   ├── examples/        (offline snapshots, demos & HTML viewers)
│   ├── s01-xrd-repair/         #   ├── tests/           (deterministic offline pytest suites)
│   ├── ... (44 total)          #   └── tools/pack_check.py (bundle hygiene & security gate)
├── CONTRIBUTING.md             # Engineering, warn-first & pack_check standards
├── index.html                  # GitHub Pages interactive research workbench
└── README.md                   # Repository overview & 44-project catalog
```

---

## Scope & Limitations

- **Flagship Test Scope**: The **274 offline tests** cited in the overview aggregate the 12 featured flagship projects listed above (plus 3 optional external-pack tests on `s01`–`s03`); each of the 44 projects ships its own independent `tests/` and `tools/pack_check.py`.
- **Plotting Runtime Dependencies**: Core text/literature/audit workflows run on Python 3.10+ standard library only, whereas the 5 deterministic plotting suites (`s01`–`s06`) require standard scientific Python packages (`matplotlib`, `numpy`, `scipy`, `pandas`, `Pillow`, `PyMuPDF`, `pypdf`) as noted in each project's `README.md`.
- **Deterministic Gates vs. Scientific Judgment**: Automated scripts and warn-first auditors verify provenance, denominators, units, inequalities, and packaging contracts; substantive domain interpretation and disputed-source adjudication still require human expert review.

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for our contract-first skill rules, Lesson #13 warn-first auditing guidelines, cache-free `pytest` execution, and `tools/pack_check.py` packaging checks.
