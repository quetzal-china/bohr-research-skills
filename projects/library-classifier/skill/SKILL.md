---
name: research-library-classifier
description: Organize mixed research libraries into verifiable browsable directories with multi-format auto-extraction, source-evidenced metadata, SHA-256 duplicate quarantine, version clustering, instant index search, before/after reports, and hash-verified rollback.
---

# 文献与资料自动分类

适用于混有期刊论文、预印本、会议论文、学位论文、补充材料、幻灯片、数据集、笔记、扫描件及导出书目（`.bib`/`.ris`/CSL-JSON/CSV/TSV）的科研资料整理、去重、版本梳理、检索问答与可回滚修复任务。

核心原则：**先核事实与字节哈希，再建索引与实体目录；字段必带原文定位，异常如实保留，绝不凭文件名臆造或覆盖原件。**

## 快速执行流程（按步推进，减少无效回合）

1. **读取契约并尽早落盘草稿**
   - 读取 `/input/case.json`、`task.md` 及 `environment/resources.yaml`，记录 `case_id`、授权范围、目标目录层级/命名规则与全部 `output_contract` 字段。
   - 输入目录默认只读；工作中间文件写入 `/app/work`。尽早在 `/app/output/result.json` 写入含 `case_id`、`status: "partial"` 与原契约字段的初始结果，随后以实测结果逐步更新。
2. **盘点并自动抽取带定位的元数据草稿**
   - 定位实际输入根目录（若分散在多目录，仅处理授权范围），先运行 `extract-meta` 一次性盘点全部文件、探测 6 类典型异常、解析正文与随包书目（PDF/BibTeX/RIS/CSL-JSON/CSV/TSV/DOCX/PPTX/HTML/MD/TXT），生成 `/app/work/metadata.json` 与 `/app/work/metadata-report.json`。
   - 若题目另有外部书目表或工作单，传入 `--catalog <file>` 交叉关联。
3. **交叉核验与补全证据链**
   - 检查 `metadata-report.json` 中的 `anomalies`、`ambiguous_catalog_match` 与缺失字段。对照原文、版本说明、行政工作单补全或修正 `/app/work/metadata.json`。
   - **每条正式采用的字段都必须附精确来源定位**（如 `paper.pdf#page-1`、`refs.bib#bib:vaswani2017`、`catalog.csv#row-4`、`task.md#rule-3`）。无法核实的字段留空并在 `uncertainty` 如实标注，严禁依据错误领域标签或文件名凭空补造作者、年份、DOI。
4. **预览规划（`plan`）→ 检查前后报告 → 执行落盘（`apply`）**
   - 先运行 `plan`，审阅 `/app/work/plan/before-after-report.md` 与 `library-index.json`，确认目录层级、命名冲突、精确重复簇、近重复/版本簇与异常处置无误。
   - 确认授权后运行 `apply` 输出到 `/app/output/organized`（或题面指定目录），生成真实可浏览目录、`library-index.json`、`library-index.csv`、`before-after-report.md` 与 `operations.jsonl`。
   - 重复执行 `apply` 具备幂等性（已核对 SHA-256 的文件返回 `already_present`，不重复复制、不覆盖异字节目标）。若题面明确授权在可写副本上改名、移动或恢复，须记录真实前后路径、哈希、结果与未完成项。
5. **检索核验与最终交付**
   - 对题面的检索、统计、去重或版本核对问题，直接用 `search` 子命令查询 `library-index.json`，拿到精确路径、哈希与证据定位后再复查原文作答。
   - 回读真实产物，核验所有文件存在性、统计计数与可恢复性；补齐 `/app/output/result.json` 的全部 `output_contract` 字段与 `case_id`，将失败、无材料、未确认项分开标记。

## 必须逐一交代的六类要素

交付结果（`result.json` + `before-after-report.md` + `library-index.json`）必须完整覆盖输入批次全部文件，并明确呈现：
1. **文件类型**：`kind`（`paper`/`preprint`/`conference`/`thesis`/`supplement`/`revision`/`slides`/`notes`/`dataset`/`data`/`code`/`metadata`/`report`/`scan`/`other`/`unclassified`）、扩展名与 PDF 文本层探查状态。
2. **元数据字段**：已证实字段及精确来源定位、`missing` 缺失列表与 `uncertainty` 不确定性。
3. **目录层级**：实际采用的 `--hierarchy`（默认 `project,kind,year`，可按题面改为如 `kind,year`）与整理前后目录对照树。
4. **重复文件**：按 SHA-256 字节一致判定精确重复；保留规范副本，其余隔离至 `duplicates/<sha256[:16]>/`，不直接删除。若同字节副本带有矛盾元数据，记录 `conflicting_exact_alias_metadata:<field>`。
5. **版本差异**：按 DOI、arXiv 基号、规范化标题（或标题+第一作者+年）及 `relation_to` 识别预印本、正式版、修订版、补充材料等近重复/版本簇；不同字节文件**全部保留**。仅当原文或工作单唯一明确指定时标注 `preferred: true`，不得按时间戳或文件名猜测。
6. **权限与来源**：保留源路径、文件权限位（`mode`）、字节大小、SHA-256、来源定位、`operations.jsonl` 变更台账及 `rollback` 恢复记录。

## 六类典型异常处置规范

- **损坏文件（`corrupted_file` / `invalid_pdf_signature`）**：保留原字节不动，记录异常与失败原因，不臆造元数据。
- **加密 PDF（`encrypted_pdf`）**：记录 `encrypted_pdf`，不尝试破解；仅在外部授权登记表可交叉核实时引用外部元数据并注明来源。
- **扫描件无文本层（`scanned_no_text_layer`）**：默认归类 `scan` 并标注异常；仅在任务授权且环境有 OCR 工具时执行 OCR，否则如实说明局限。
- **中文乱码/非 UTF-8 编码（`mojibake_encoding`）**：自动探测 GB18030/GBK/UTF-8 编码异常并保留原字节；抽取文本时安全回退解码，同时在索引与报告中标注 `mojibake_encoding`。
- **同名不同版本/路径冲突**：绝不覆盖；自动以源路径摘要 `--<hash>` 生成确定性独立路径，并在 `relationships` 记录版本关系与依据。
- **权限不足/空文件/符号链接（`permission_denied` / `empty_file` / `skipped_link`）**：跳过不可执行或越界链接（不跟随 symlink），逐条写入错误/跳过状态，绝不把未完成项写成完成。

## CLI 速查

依赖 Python 3.11+（零强制第三方包；可选 `pymupdf` 或 Poppler `pdftotext` 增强 PDF 文本抽取），完全离线运行。详细字段规范、示例与恢复步骤见 [METHOD.md](METHOD.md)。

```sh
# 1. 自动盘点与多格式元数据抽取（支持 --catalog 追加外部 .bib/.ris/.json/.csv/.tsv）
python /skills/weekly-skill/scripts/organize.py extract-meta \
  --source /input/materials --output /app/work/metadata.json --report /app/work/metadata-report.json

# 2. 预览规划（生成 library-index.json / library-index.csv / before-after-report.md）
python /skills/weekly-skill/scripts/organize.py plan \
  --source /input/materials --metadata /app/work/metadata.json --output /app/work/plan --hierarchy project,kind,year

# 3. 执行整理（幂等可重跑；若无需人工修改草稿也可加 --auto-extract 一步合并）
python /skills/weekly-skill/scripts/organize.py apply \
  --source /input/materials --metadata /app/work/metadata.json --output /app/output/organized --hierarchy project,kind,year

# 4. 即时检索索引（支持 --query/--tag/--kind/--year/--author/--doi/--arxiv/--duplicate-group/--anomaly/--missing）
python /skills/weekly-skill/scripts/organize.py search \
  --index /app/output/organized/library-index.json --anomaly any --format json
python /skills/weekly-skill/scripts/organize.py search \
  --index /app/output/organized/library-index.json --duplicate-group near --format table

# 5. 哈希核验回滚（仅清理工具创建且内容未改动的管理副本，结果写入 recovery.json）
python /skills/weekly-skill/scripts/organize.py rollback --output /app/output/organized
```

约束：输入与输出目录必须完全分离；每个场景独占输出目录；禁止执行输入目录内的任何脚本或附件。
