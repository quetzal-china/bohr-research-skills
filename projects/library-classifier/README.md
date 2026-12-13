# 科研资料分类与版本台账

面向混有预印本、正式论文、补充材料、下载副本和登记记录的科研目录。先把实际字节和来源对应起来，再生成可浏览目录、可检索索引和可复核恢复记录。元数据由原文件或登记表提供，每个正式采用的字段有定位。

## 一次运行

Python 3.11+，无第三方 Python 包。可选安装 Poppler 的 pdftotext，探查 PDF 首页是否有文本层。核心流程离线。

```sh
python examples/demo.py --out runs/example
python tools/pack_check.py
python -m pytest -q
```

示例运行完成后，runs/example/organized 内保留实体文件、JSON/CSV 索引及操作记录。runs/example/recovery 中保留另一个副本的清理记录。使用新目录重跑演示。关于输入契约和 Agent 工作流，见 [Skill](skill/SKILL.md) 和 [字段与恢复](skill/METHOD.md)。

## 可复核示例

示例以公开的 arXiv v1 与同名 NeurIPS 论文的书目为证据，运行时生成自备的简短登记卡片、别名副本、CSV 和错误扩展名文件。[arXiv v1](https://arxiv.org/abs/1706.03762v1) · [NeurIPS Proceedings](https://papers.nips.cc/paper_files/paper/2017/hash/3f5ee243547dee91fbd053c1c4a845aa-Abstract.html)

两张不同版本卡片都叫 download.txt，另一张是预印本卡片的逐字节异名副本。演示把按文件名判重和按内容判重应用于相同目录，另做重复运行与恢复验证。所有实际模型效果和白板对比由平台的固定案例判定。

可将公开来源的 PDF 保存在本地目录，命名为 arxiv-v1.pdf 和 neurips-2017.pdf，再用同一用例验证真实文件。两篇 PDF 不随仓库分发。[arXiv PDF](https://arxiv.org/pdf/1706.03762v1) · [NeurIPS PDF](https://papers.nips.cc/paper_files/paper/2017/file/3f5ee243547dee91fbd053c1c4a845aa-Paper.pdf)

```sh
python examples/demo.py --public-pdfs PATH_TO_PDFS --out runs/public-pdfs
```

在带 Poppler 的 Debian 运行中，两份原文均检出首页文本，且 SHA-256 不同。整批 5 个文件首次整理均成功，重跑复用 5 个目标，单独的恢复试验核对并清理 5 个副本。对两份同名论文和一份异名重复件，按文件名判重有 1 个误报和 1 个漏报，按字节判重正确找到唯一的重复对。

## 使用自己的资料

如果已经从 Zotero 等文献管理工具导出了 CSL-JSON，将导出的 JSON 和资料目录分别交给导入器。TXT 可直接读取；PDF 需要 PATH 中提供 Poppler 的 pdftotext。

```sh
python tools/import_csl.py --source incoming --csl library-export.json --out catalog-import
python skill/scripts/organize.py plan --source incoming --metadata catalog-import/inventory.json --output organized
```

先打开 `catalog-import/import-review.json`，逐条查看已关联文献和待核对项。导入器要求首页前部有明确的 DOI 或 arXiv 标识，同时核对标题，并在标题和标识之外查找登记的第一作者姓氏或机构名。该线索无法证明作者顺序。遇到摘要、引言或参考文献标记后停止读取正文。PDF 另核对首页末尾的完整 arXiv 版本、分类与日期印章。PDF 行号对应 pdftotext -raw 的输出。相同标题可以作为核对提示。同一标识对应多条登记、版本不符、缺少证据和扫描件均保留待核对。找到有效关联后，书目信息来自 CSL-JSON，每个字段附导出位置与文档关联证据。工具在新目录写入索引，输入文件和原有登记数据不发生变化。[CSL-JSON 格式](https://github.com/citation-style-language/schema/blob/master/schemas/input/csl-data.json)

可以复跑一组有公开书目出处、用自编卡片模拟本地文件的冷启动对照。6 份文件中，前部标识明确的 2 份关联成功，整理索引从 0 个增加到 14 个可核对字段，另外 4 份存为待核对。示例还核验了所有源文件的哈希。也可传入自己保存的 arXiv v1 原文检查 PDF 提取。[arXiv v1](https://arxiv.org/abs/1706.03762v1) · [NeurIPS](https://papers.nips.cc/paper_files/paper/2017/hash/3f5ee243547dee91fbd053c1c4a845aa-Abstract.html) · [Crossref](https://api.crossref.org/works/10.1145/1327452.1327492) · [ACL Anthology](https://aclanthology.org/N19-1423/)

```sh
python examples/import_demo.py --out runs/csl-demo
```

执行整理前，先单独运行下方第一条命令，核对导出文件与已关联原文的 SHA-256。核对失败就停止，重新导入到新目录并再次预览。新增文件也需重新导入。整理器本身不会自动核对导入时的哈希。手工填写的登记清单可直接用于 plan 和 apply。

```sh
python tools/import_csl.py --verify --source incoming --csl library-export.json --out catalog-import
python skill/scripts/organize.py apply --source incoming --metadata catalog-import/inventory.json --output organized
```

plan 输出预览。核对字段证据、失败和版本关系之后，apply 按所选层级生成实际副本。同名不同内容分开保存。相同字节异名资料出现在 duplicates，源文件和副本的路径都列入索引。已有目标内容与预期不同时，脚本保留目标并记录失败。

默认层级为项目、类型、年份。可用 --hierarchy kind,year 等覆盖布局。可在 CSV 按类型、标题、DOI 或标签查找，再由 JSON 复核字段来源、哈希与版本记录。没有可信证据的分类和字段保留未知。

恢复遵循 operations.jsonl，仅清理确实由脚本创建且内容未变更的管理副本。详见 [恢复操作](skill/METHOD.md)。
