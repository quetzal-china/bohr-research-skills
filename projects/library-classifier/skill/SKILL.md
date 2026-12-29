---
name: research-library-classifier
description: Organize mixed research libraries into verifiable browsable files with SHA-256 duplicate quarantine, version distinctions, source-evidenced metadata, instant index search, and hash-verified rollback.
---

# 文献与资料自动分类

适用于混有 `paper`/`preprint`/`conference`/`thesis`/`supplement`/`revision`/`slides`/`notes`/`dataset`/`code`/`metadata`/`report`/`scan`、导出书目与行政版本说明的科研资料整理、去重、检索问答与可回滚修复任务。

**契约优先原则**：`/input/case.json` 与 `/input/task.md` 的 `output_contract` 及工作单要求高于任何脚本默认结构。输入与输出目录必须完全分离，禁止执行输入目录内的任何脚本或附件。尽早在 `/app/output/result.json` 写入含 `case_id`、原契约全部键与 `partial` 状态的初始检查点，再逐步用实测结果更新。

## 3 步轻量化执行流（零强制中间仪式）

1. **一步盘点输入真相（可选 `inspect_library.py` 或 `extract-meta`）**
   - 读取 `/input/case.json`、`/input/task.md` 与资源清单，记录授权范围与全部 `output_contract` 字段；工作文件写入 `/app/work`。
   - `python /skills/weekly-skill/scripts/inspect_library.py --source /input/materials --out /app/work/inspect.json`（一次性拿到路径、权限位 `mode`、字节数、SHA-256 精确重复簇、同名异字节冲突、DOI/arXiv/版本线索与 6 类异常）
   - 若需自动抽取多格式元数据草稿（支持 `--catalog` 关联 `.bib`/`.ris`/CSL-JSON/CSV/TSV）：`python /skills/weekly-skill/scripts/organize.py extract-meta --source /input/materials --output /app/work/metadata.json --report /app/work/metadata-report.json`
2. **核验证据并按工作单执行（可选 `plan` / `apply` / `search` / `rollback`）**
   - **每条采用的字段必附精确来源定位**（如 `paper.pdf#page-1`、`refs.bib#bib:vaswani2017`、`catalog.csv#row-4`、`task.md#rule-3`）。无法核实的字段留空并记入 `uncertainty`，严禁凭文件名或错误领域标签臆造作者、年份或 DOI。
   - `organize.py plan --source /input/materials --metadata /app/work/metadata.json --output /app/work/plan --hierarchy project,kind,year`（审阅 `before-after-report.md` 与 `library-index.json`）
   - `organize.py apply --source /input/materials --metadata /app/work/metadata.json --output /app/output/organized --hierarchy project,kind,year`（保留 `operations.jsonl`）
   - `organize.py search --index /app/output/organized/library-index.json --anomaly any --format json`（支持 `--query`/`--tag`/`--kind`/`--year`/`--author`/`--doi`/`--arxiv`/`--duplicate-group`/`--missing`）
   - `organize.py rollback --output /app/output/organized`（仅清理未改动管理副本并写 `recovery.json`）
3. **一步契约自检（Warn-First，Lesson #13）**
   - `python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input/materials [--organized /app/output/organized]`
   - 仅硬契约错误（`case_id`/缺键/类型/枚举/无效 JSON）返回退出码 `1`；文件覆盖/哈希/重复校验以 `warnings` 提示（退出码 `0`）。

## 六类必报要素与核心反误判规则

- **精确重复 vs 版本差异**：仅 SHA-256 字节一致判 `exact_duplicate`（副本隔离至 `duplicates/<sha256[:16]>/`，不删除；同字节异元数据标记 `conflicting_exact_alias_metadata:<field>`）。DOI/arXiv/标题相同但**字节不同**（预印本、正式版、修订版、补充材料）**全部保留**，仅记录版本关系。
- **优先版本判定**：仅当原文或工作单唯一明确指定时标 `preferred: true`，**绝不**按修改时间、目录名或文件名猜测。
- **六类必报要素**：文件类型（含 PDF 文本层状态）、带定位元数据与缺失项、目录层级（`--hierarchy`）与前后对照树、精确重复簇、版本差异关系、权限与操作/恢复日志。
- **六类异常显式处置**：损坏文件（`corrupted_file`/`invalid_pdf_signature`）、加密 PDF（`encrypted_pdf`，不破解）、扫描件无文本层（`scanned_no_text_layer`，无授权不做 OCR）、中文乱码（`mojibake_encoding`，保留原字节回退解码）、同名异字节冲突（加 `--<hash>` 后缀不覆盖）、权限不足/空文件/符号链接（不跟随 symlink，明确标记跳过或失败）。

详见 [references/RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md)、[references/EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md) 与 [METHOD.md](METHOD.md)。可选分类一致性检查：`scripts/classify_helper.py`。依赖 Python 3.11+ 标准库，完全离线。
