# 方法、接口与核查说明

本目录脚本 `layout.py` 用于对授权科研 PDF 进行保真抽取、双栏阅读顺序复排、结构化索引与完整性自检。全部核心逻辑仅依赖 Python 3.10+ 标准库；解析 PDF 时调用已安装的 Poppler（`pdfinfo` + `pdftotext`，实测 25.03.0）或 PyMuPDF（实测 2.2 / 2.3，`python -m pip install pymupdf`）。工具不联网下载依赖、不上传文件。

## 1. 命令行接口与最小示例

以下示例以手头授权样件 `paper.pdf` 为例，**仅作接口示意，不代表正式评测案例结果**：

```sh
# 1) 默认引擎（自动优先 Poppler，缺失时回退 PyMuPDF），输出原始块 JSON、阅读顺序文本与轻量结构 JSON
python layout.py paper.pdf /app/work/blocks.json \
  --text /app/work/reading.txt \
  --structured /app/work/structure.json

# 2) 指定 PyMuPDF 引擎：额外启用 find_tables() 表格抽取、数学字体/基线 span 信息、图像框及待核页 PNG 渲染
python layout.py --engine pymupdf paper.pdf /app/work/blocks_mupdf.json \
  --text /app/work/reading_mupdf.txt \
  --structured /app/work/structure_mupdf.json \
  --render-flagged /app/work/renders --dpi 150 --max-renders 12
```

示意终端输出：

```text
partial 6
```

示意 `structure.json` 摘要结构（示例数据，非正式案例）：

```json
{
  "document_meta": {"filename": "paper.pdf", "reader": "2.3", "status": "partial", "page_count": 6},
  "outline": [
    {"id": "s1", "kind": "title", "level": 0, "title": "Example Paper", "page": 1, "block_id": "p1.b0", "bbox": [72, 68, 520, 96], "parent_id": null, "block_ids": []},
    {"id": "s2", "kind": "heading", "number": "1", "level": 1, "title": "1 Introduction", "page": 1, "block_id": "p1.b3", "bbox": [72, 220, 200, 236], "parent_id": null, "block_ids": ["p1.b4"]}
  ],
  "captions": [
    {"id": "c1", "kind": "table", "label": "Table 1", "number": "1", "continued": false, "page": 3, "block_id": "p3.b1", "bbox": [72, 95, 520, 112]}
  ],
  "tables": [
    {"id": "p3.t1", "page": 3, "row_count": 4, "col_count": 3, "header_rows": 2, "merged_cells_count": 1, "caption_label": "Table 1", "continuation_of": null, "repeated_header": false}
  ],
  "continued_table_groups": [],
  "equations": [
    {"id": "eq1", "kind": "display_equation", "equation_number": "(1)", "page": 2, "block_id": "p2.b5", "math_fonts": ["CMMI10"], "cues": ["equation_number", "math_font"], "needs_visual_check": true, "visual_check_reasons": ["math_font_verify"]}
  ],
  "self_check": {
    "access_status": "partial",
    "page_count": 6,
    "extracted_page_count": 6,
    "missing_pages": [],
    "scanned_pages": [],
    "zero_text_pages": [],
    "uncertain_order_pages": [],
    "reading_order_blocks_preserved": true,
    "flagged_pages": [2]
  }
}
```

### 权限、覆盖保护与退出码

- **权限前置检查**：Poppler 模式先调用 `pdfinfo` 检查 `Encrypted` 与 `copy: yes`；PyMuPDF 模式检查 `doc.needs_pass` 与 `PDF_PERM_COPY`。加密且未授权复制或权限无法证实时，直接返回 `status=restricted` 或 `unverified_permissions`，不执行抽取、不绕过限制。
- **防覆盖保护**：`out`、`--text`、`--structured` 必须指向互不相同且尚不存在的新文件路径，防止覆盖基线或旧记录。
- **超时与退出码**：Poppler 等待上限 180 秒。退出码 `2` 表示未读到任何页面（如受限、文件损坏、引擎不可用）或参数/路径冲突。`status=partial` 表示已抽取部分或全部页面，但存在 `review` 提示、`reader_warnings`、`replaced_control_bytes` 或单页 `extract_errors`。

## 2. 输出数据模型说明

### A. 原始版面报告（`blocks.json`）

- 顶层含 `filename`、`sha256`、`reader`、`status`、`page_count`、`pages`、`structure`（与 `--structured` 内容同构），以及可选 `bookmarks`、`replaced_control_bytes`、`extract_errors`、`reader_warnings`。
- 每页含 `page`（1-based 物理页码）、`width`、`height`、`blocks`（原生块顺序）、`reading_order`（复排块 ID 列表）、`margins`（页眉/页码候选块 ID）、`method`（`two_columns` / `two_columns_native` / `native` / `native_uncertain`）、`moved`、`review`。PyMuPDF 后端额外提供 `rotation`、`images`、`tables`、`scanned_candidate`。
- **ID 与坐标约定**：块 ID 形如 `p3.b4`（物理页从 1 计、源块从 0 计），行 ID 形如 `p3.b4.l1`（行从 1 计），表 ID 形如 `p3.t1`。坐标 `[x0, y0, x1, y1]` 以页面左上角为原点（PDF 点）。旋转或裁切页需先检查 `rotation` 与坐标系。
- **引擎差异**：Poppler 按 XHTML 保留每个 `word` 及其 `bbox`，行文本以单空格拼词，非法 XML 控制字节替换为 `U+FFFD` 并记录原始字节偏移与值；PyMuPDF 保留 `span` 的 `font`、`size`、`flags`、`origin`、嵌入图框与 `find_tables()` 表格结构。

### B. 轻量结构索引（`structure.json`）

| 字段 | 内容与用途 |
|-|-|
| `outline` | 按 `reading_order` 组织的文档大纲：`title`、`byline`、`abstract`、阿拉伯/罗马/中文编号标题、致谢、参考文献、附录，含 `level`、`parent_id`、`page`、`block_id`、`bbox` 及归属 `block_ids`。 |
| `captions` | 图/表/算法/续表题注索引，记录 `kind`、`label`、`number`、`continued`、`page`、`block_id`、`bbox` 及邻近位图框 `linked_image_boxes`。 |
| `tables` & `continued_table_groups` | PyMuPDF 抽取的表格（含 `rows`、`cells` 的 `rowspan`/`colspan`、`header_rows`、`markdown`、关联题注），并基于续表题注、重复表头与跨页列几何自动建立 `continuation_of` 与续表分组（Poppler 下保留 `caption_only` 续表索引）。 |
| `equations` | 独立公式号配对、行尾公式号与数学线索行（`CMMI`/`CMSY`/`CambriaMath`/`STIX`/`Symbol` 字体、希腊字母、负号/不等号、上下标基线偏移），标注 `needs_visual_check` 及原因。 |
| `footnotes` & `references` | 页底脚注候选（含编号/符号标记）及参考文献区起止位置与条目预览。 |
| `dehyphenation_suggestions` | 非破坏性行尾连字符合并建议（区分 `high` 与 `review_compound`），原始 `blocks` 文本保持 100% 逐字不变。 |
| `cross_references` & `self_check` | 正文图表引用与题注覆盖比对（`referenced_but_missing_captions`）、扫描页/零文本页/旋转页/乱码及 PUA 字符清单、未抽取表格题注清单、待视觉复核页列表 `flagged_pages` 及块守恒校验 `reading_order_blocks_preserved`。 |

## 3. 方法原理与适用边界

- **双栏复排**：仅以宽度 ≥ 20% 页宽、字母数 ≥ 44 的左右正文块确定中缝与竖向重叠；先隔离页边候选与首页标题/作者，再按通栏块划分横带，仅在发现右栏先于左栏的逆序时按列重排横带，保留栏内原生次序。遇到弱分栏证据、重叠跨栏块、跨栏密集表行或超 2500 块稠密页时，安全退回 `native_uncertain` 并提示人工复核。例如两栏四块原序 `L1 R1 L2 R2` 重排为 `L1 L2 R1 R2`，而跨栏宽表保持原行序不被拆成两半。
- **复杂表格与续表**：依赖 PyMuPDF `find_tables()` 及几何单元格框计算 `rowspan`/`colspan`；无边框或纯位图表格可能漏检，自动归入 `self_check.unextracted_tables` 提醒通过渲染图复核。
- **公式与扫描页**：脚本负责定位、保留原始字形/字体线索并标记高风险项（`Symbol` 字体映射、PUA、`U+FFFD`、上下标偏移、无文字层大图扫描页），**不充当 LaTeX 符号识别器或 OCR 引擎**；被标记页面须结合 `--render-flagged` 渲染图或合规 OCR 工具复核后再定稿。
- **局限**：双栏规则面向直立、从左到右、近等宽双栏论文；三栏、竖排、严重倾斜扫描件或复杂杂志混排应以渲染图为主并如实说明复核范围。
