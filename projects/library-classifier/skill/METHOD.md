# 方法规范、字段映射、示例与恢复指南

## 1. 运行依赖与边界

- **运行环境**：Python 3.11+，仅依赖标准库，完全离线运行，无外部网络请求。
- **可选增强**：若环境安装了 `pymupdf` (`fitz`) 或 Poppler `pdftotext`，可自动提取 PDF 前 3 页文本与文本层探查；两者均未安装时退回纯标准库 PDF `/Info` 字典与 `/Encrypt` 探测，并记录 `pdf_text_probe_unavailable`。
- **已知边界**：不自动破解加密 PDF、不自动执行 OCR、不读取操作系统私有 ACL、不修改或覆盖只读源目录、不跟随符号链接/重解析点。

## 2. `metadata.json` 字段规范

`metadata.json` 为 UTF-8 JSON 对象，以输入目录内的相对 POSIX 路径为键。**每个正式采用的字段必须在 `evidence` 中提供非空来源定位**，否则会被拒绝并记入 `uncertainty`（`missing_evidence:<field>`）。

| 字段 | 类型 | 说明与规范化规则 |
|---|---|---|
| `title` | string | 文献或资料标题 |
| `authors` | string[] | 完整作者列表（自动去重保序） |
| `first_author` | string | 第一作者姓氏（或中文全名），用于命名模板 |
| `year` | int/string | 4 位年份（`1000–2999`） |
| `venue` | string | 期刊、会议或发布机构 |
| `doi` | string | 自动去除 `https://doi.org/` / `DOI:` 前缀并转小写 |
| `arxiv` | string | 自动提取规范 ID（含可选 `vN` 版本后缀），版本聚簇按基号比对 |
| `kind` | string | 受支持枚举：`paper`、`preprint`、`conference`、`thesis`、`supplement`、`revision`、`slides`、`notes`、`dataset`、`data`、`code`、`metadata`、`report`、`scan`、`other`；无证据时归入 `unclassified` |
| `version` | string | 版本标识，如 `v1`、`v2`、`accepted`、`revised`、`camera-ready`、`published` |
| `project` | string | 所属项目或主题目录名；未指定时归入 `unassigned` |
| `tags` | string[] | 研究对象/方法/主题标签；`extract-meta` 自动做大小写与同义词归一（如 `LLMs`/`Large Language Models` → `llm`）并限制单篇上限，避免标签爆炸 |
| `relation_to` | string | 关联文件的输入相对路径，写入 `documented_relation` |
| `preferred` | bool | 仅在原文或工作单明确且在版本簇内唯一指定时设为 `true` |
| `evidence` | object | 必填，字段名 → 精确来源定位（如 `paper.pdf#page-1`、`refs.bib#bib:key`、`catalog.csv#row-4`、`docx#p-2`、`task.md#rule-1`） |

### 命名模板与降级规则

- 默认模板：`{first_author} - {year} - {title} - {version}{ext}`（自动跳过缺失段；标题缺失时退回原始文件名 `stem`）。
- 字符清洗：NFC 规范化、替换非法路径字符、过滤 Windows 保留设备名、截断超长段（目录段 ≤ 35 字符，文件名主体 ≤ 85 字符）。
- 冲突消解：同一目标目录下若发生同名不同内容冲突，记录 `destination_name_collision`，并按源路径 SHA-256 前缀追加 `--<10..64位十六进制>`，保证确定性且绝不覆盖。

## 3. 多格式自动抽取与异常代码

`extract-meta` 支持直接读取并交叉关联以下格式：

| 格式 | 抽取来源 | 典型定位格式 |
|---|---|---|
| PDF (`.pdf`) | `pymupdf` / `pdftotext` 前 3 页（遇 References/参考文献截断防引文污染）+ `/Info` 字典 | `dir/doc.pdf#page-1`, `dir/doc.pdf#pdf-info` |
| BibTeX (`.bib`) | 标准库条目解析，作为随包书目库按 DOI/arXiv/路径/标题交叉关联 | `refs.bib#bib:vaswani2017` |
| RIS (`.ris`) | 标准库 `TY/TI/AU/PY/JO/DO/KW/UR` 解析 | `export.ris#ris:record-1` |
| CSL-JSON / 清单 JSON (`.json`) | 顶层数组或 `items`/`records`/`entries`/`documents` | `export.json#/0` |
| CSV / TSV (`.csv`, `.tsv`) | 自动匹配中英文表头（标题/作者/年份/期刊/DOI/arXiv/类型/项目/标签/路径） | `catalog.csv#row-2` |
| Word / PPT (`.docx`, `.pptx`) | 标准库 `zipfile` + XML 解析 `docProps/core.xml` 与正文段落/前 3 页幻灯片 | `report.docx#core.xml`, `report.docx#p-3`, `deck.pptx#slide-1` |
| HTML (`.html`, `.htm`) | `<meta name="citation_*">`、`<title>` 与正文前部 | `page.html#meta:citation_doi` |
| Markdown / TXT / TeX (`.md`, `.txt`, `.tex`) | 显式键值头、`# H1` 标题、DOI/arXiv、关键词与版本标记 | `notes.md#line-4` |

### 自动探测的异常代码（`anomalies`）

| 异常代码 | 含义与默认处置 |
|---|---|
| `corrupted_file` | PDF 签名损坏/解析失败、Office ZIP 结构缺失、JSON 语法损坏或含二进制空字节；保留原文件并标注异常 |
| `encrypted_pdf` | PDF 含 `/Encrypt` 或受密码保护无法读取文本层；不破解，仅接受外部可核实书目 |
| `scanned_no_text_layer` | 有效非加密 PDF 但采样页无文本层；默认归类 `scan` 并标注异常 |
| `mojibake_encoding` | 文本非 UTF-8（如 GBK/GB18030）或含 `\ufffd` / 典型乱码特征；回退解码抽取并原样保留源字节 |
| `empty_file` | 0 字节文件；保留记录并标明空文件 |
| `permission_denied` | 读取目录或文件触发权限拒绝；记录错误，整体状态置 `partial` |

## 4. 最小调用示例（Example Only，非正式测试案例）

以下为公开书目构造的自包含最小示意，演示完整工作流接口与输出形态：

### 示意输入目录 `sample_input/`

```text
sample_input/
├── inbox/preprint_v1.txt      # 含 Title / Authors / arXiv:1706.03762v1 / Keywords
├── inbox/dup_copy.txt         # 与 preprint_v1.txt 字节完全一致
├── published/neurips2017.txt  # 同题 NeurIPS 2017 正式版（不同字节）
├── refs.bib                   # 伴随 BibTeX 书目
└── broken.pdf                 # 非法 PDF 签名测试文件
```

### 示意命令

```sh
python scripts/organize.py extract-meta --source sample_input --output work/metadata.json
python scripts/organize.py plan --source sample_input --metadata work/metadata.json --output work/plan --hierarchy project,kind,year
python scripts/organize.py apply --source sample_input --metadata work/metadata.json --output work/organized --hierarchy project,kind,year
python scripts/organize.py search --index work/organized/library-index.json --duplicate-group exact --format json
python scripts/organize.py rollback --output work/organized
```

### 示意 `metadata.json` 片段（Example Only）

```json
{
  "inbox/preprint_v1.txt": {
    "title": "Attention Is All You Need",
    "authors": ["Ashish Vaswani", "Noam Shazeer"],
    "first_author": "Vaswani",
    "year": 2017,
    "kind": "preprint",
    "arxiv": "1706.03762v1",
    "version": "v1",
    "project": "transformers",
    "tags": ["attention", "transformer"],
    "evidence": {
      "title": "inbox/preprint_v1.txt#line-1",
      "authors": "inbox/preprint_v1.txt#line-2",
      "first_author": "inbox/preprint_v1.txt#line-2",
      "year": "refs.bib#bib:vaswani2017; matched via arxiv:1706.03762v1",
      "kind": "inbox/preprint_v1.txt#line-3",
      "arxiv": "inbox/preprint_v1.txt#line-3",
      "version": "inbox/preprint_v1.txt#line-3",
      "project": "演示工作单#项目",
      "tags": "inbox/preprint_v1.txt#line-4"
    }
  }
}
```

### 示意输出产物（Example Only）

```text
work/organized/
├── library/transformers/preprint/2017/Vaswani - 2017 - Attention Is All You Need - v1.txt
├── library/transformers/conference/2017/Vaswani - 2017 - Attention Is All You Need - published.txt
├── duplicates/<sha256前16位>/Vaswani - 2017 - Attention Is All You Need - v1.txt
├── library-index.json         # 全量结构化台账（含字段来源、哈希、权限位、版本关系、异常与缺失字段）
├── library-index.csv          # 可直接筛选的表格索引（防表格公式注入）
├── before-after-report.md     # 人类可读的前后对照报告（目录树、精确/近重复簇、异常表、回滚说明）
└── operations.jsonl           # 逐条实体操作审计日志
```

## 5. 幂等性、检索与可核验恢复

- **幂等性**：使用同一源目录、元数据与层级重复运行 `apply`，首次复制为 `copied`，二次运行经 SHA-256 核对后返回 `already_present`，目录树完全一致，绝不重复产生副本或覆盖异字节文件。
- **即时检索**：`search` 支持按 `--query`、`--tag`、`--kind`、`--year`、`--author`、`--doi`、`--arxiv`、`--project`、`--version`、`--duplicate-group`（`exact`/`near`/哈希前缀/标识）、`--anomaly`（`any` 或具体异常码）、`--status`、`--missing` 组合筛选，直接返回精确路径与 `evidence` 来源定位。
- **安全回滚**：`rollback --output <OUT>` 读取 `operations.jsonl`，仅删除有创建记录且当前 SHA-256 仍与记录一致的管理副本；若副本已被外部修改则保留并记为 `preserved_changed`，全部恢复动作写入 `recovery.json` 并追加日志。进程意外中断时，可按 `library-index.json` 与 `operations.jsonl` 核对后安全重跑补齐。
