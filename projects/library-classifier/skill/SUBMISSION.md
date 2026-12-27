# 文献与资料自动分类

## 好任务

科研人员的本地资料目录往往混杂期刊论文 PDF、预印本、会议论文、补充材料、幻灯片、数据集、笔记、扫描件、乱码文本和多次重复下载。传统整理要么只给文字建议不落地目录，要么凭文件名臆造作者/DOI，或者误删不同版本且无法回滚。真实科研资料管理必须做到：**字段可溯源、目录真落地、去重不误删、版本分得清、异常全留痕、操作可回滚。**

## 好作品

`research-library-classifier` 是一个零外部强制依赖（Python 3.11+ 标准库，可选 `pymupdf` / Poppler `pdftotext`）、完全离线运行的科研资料整理 Skill，内置完整闭环工具链 `scripts/organize.py`：

1. **多格式自动盘点与带定位抽取（`extract-meta`）**：自动解析 PDF、BibTeX（`.bib`）、RIS（`.ris`）、CSL-JSON、CSV/TSV、DOCX、PPTX、HTML、Markdown/TXT，提取 DOI、arXiv、年份、作者、标题、文献类型、版本线索与规范化标签，并为每个字段写入精确来源定位（如 `file.pdf#page-1`、`refs.bib#bib:key`、`catalog.csv#row-2`），同时自动探测 6 类典型异常（`corrupted_file`、`encrypted_pdf`、`scanned_no_text_layer`、`mojibake_encoding`、`empty_file`、`permission_denied`）。
2. **规划、幂等落盘与前后对照报告（`plan` / `apply`）**：按可配置层级（默认 `project,kind,year`）生成规范命名与实体目录，按 SHA-256 隔离精确重复件，按 DOI/arXiv/规范化标题/显式关联聚簇近重复与版本差异并全部保留不同字节文件；原子输出 `library-index.json`、`library-index.csv`、`before-after-report.md` 与 `operations.jsonl`。
3. **即时多维检索与哈希核验回滚（`search` / `rollback`）**：支持按标签、类型、年份、作者、DOI、重复簇、异常码及全文检索索引并直接返回路径与证据定位；回滚严格核对操作日志与文件 SHA-256，仅清理未改动的工具创建副本并生成 `recovery.json`。

详细步骤、异常处置、最小调用示例与字段规范见 `SKILL.md` 与 `METHOD.md`。

## 好效果

仓库自带单元测试与本地公开书目演示脚本，可独立复跑核验：
- 公开书目演示（`examples/demo.py`）中，同一目录下 5 份混合文件（同名不同版本预印本与正式版、异名字节重复件、数据表、损坏 PDF）首次 `apply` 生成 5 份规范副本，二次重跑 5 份全部幂等复用，独立回滚试验经 SHA-256 核对后全部清理；相比仅按文件名判重（1 误报 + 1 漏报），字节哈希实现零误报、零漏报且完整保留两个版本。
- 冷启动书目导入对照（`examples/import_demo.py`）与自动化测试套件覆盖多格式自动抽取、随包 `.bib`/`.ris`/CSL-JSON/CSV 交叉关联、6 类异常探测、多维度 `search` 检索、前后对照报告生成、幂等重跑与安全回滚。
- 平台固定案例得分与对照增益以官方评测运行结果为准。
