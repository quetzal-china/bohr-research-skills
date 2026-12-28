# 字段规范、脚本接口与恢复说明

本 Skill 仅依赖 Python 3.11+ 标准库（可选 `pymupdf` 或 Poppler `pdftotext` 增强 PDF 首页文本探测），完全离线运行，不修改输入目录。

## 1. 一步输入盘点 (`inspect_library.py`)

```sh
python scripts/inspect_library.py --source /input/materials --out /app/work/inspect.json
```

输出包含 `summary`、`exact_duplicate_clusters`（SHA-256 一致）、`same_name_different_bytes`（同名异字节防覆盖预警）、`potential_version_clusters`（DOI/arXiv 基号聚类）、`anomalies_by_type`（6 类异常）、`catalogs`（`.bib`/`.ris`/`.csv`/`.tsv`/`.json`/`.jsonl` 摘要）及逐文件 `files[]`。亦可通过 `python scripts/organize.py inspect --source ...` 调用。

## 2. 可选实体整理与回滚 (`organize.py`)

当任务要求落地规范目录、CSV/JSON 索引或可回滚复制时使用；`metadata.json` 为可选 UTF-8 JSON（以输入相对 POSIX 路径为键，每项字段需配 `evidence` 定位，未证实字段留空）：

```json
{
  "intake/preprint.txt": {
    "title": "Attention Is All You Need",
    "first_author": "Vaswani",
    "year": 2017,
    "kind": "preprint",
    "arxiv": "1706.03762v1",
    "project": "transformers",
    "tags": ["attention"],
    "evidence": {
      "title": "intake/preprint.txt#line-1",
      "first_author": "intake/preprint.txt#line-2",
      "year": "intake/preprint.txt#line-3",
      "kind": "intake/preprint.txt#line-3",
      "arxiv": "intake/preprint.txt#line-3",
      "project": "workorder.csv#row-1",
      "tags": "intake/preprint.txt#abstract"
    }
  }
}
```

- 支持字段：`title`、`first_author`、`authors`（字符串数组）、`year`、`venue`、`doi`、`arxiv`、`kind`（`paper`/`preprint`/`conference`/`thesis`/`supplement`/`revision`/`data`/`code`/`metadata`/`notes`/`scan`/`other`）、`version`、`project`、`tags`、`relation_to`、`preferred`（布尔）。
- 命令：`plan`（仅预览不落盘）、`apply`（幂等复制并写入 `library-index.json`/`library-index.csv`/`operations.jsonl`，异字节目标绝不覆盖）、`rollback`（仅清理日志证明由工具创建且 SHA-256 未改动的受控副本，写入 `recovery.json`）。
- `--hierarchy` 默认 `project,kind,year`，可按题面改为任意非空子集（如 `kind,year`）。输入输出目录必须互不相交。

## 3. 一步输出契约审计 (`audit_output.py`)

```sh
python scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input/materials
```

校验严格 JSON（`allow_nan=False`）、`case_id`、全部 `output_contract` 键/类型/枚举、输入文件零静默遗漏、声称的 SHA-256 与实际字节一致性、以及精确重复声明是否与字节哈希相符。发现硬错误时返回退出码 1 与可执行 `fix_items`。亦可通过 `python scripts/organize.py audit-output ...` 调用。
