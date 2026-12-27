---
name: document-structure
description: 将科研 PDF 解析为可逐页回查的结构化文档（双栏阅读顺序、章节层级树、图标题注、复杂与续页表格、公式与特殊符号索引、扫描/乱码自检）。Preserve page, block, and bbox evidence during scientific paper parsing.
---

# 科研 PDF 结构化解析与证据回查

始终以真实输入 PDF 为唯一事实源，不依据标签或猜测补造内容。遵守文件权限：加密或禁止复制的 PDF 只报告权限状态，不尝试绕过。

## 1. 先读工单并初始化输出骨架

1. 读取 `/input/case.json`、`/input/task.md` 及 `/input` 下实际文件清单，确认目标字段、交付格式（JSON/Markdown/HTML）和原文逐字要求。
2. 中间文件放 `/app/work`，最终交付物放 `/app/output`。尽早将真实 `case_id`、`output_contract` 必填字段、初步 `status` 与已知缺口写入 `/app/output/result.json`，后续迭代更新，避免超时丢失结果。

## 2. 运行 `layout.py` 提取版面与结构索引

在 Skill 所在目录执行（将 `<pdf>` 替换为 `/input` 下的实际文件，输出路径必须为新文件）：

```sh
python layout.py <pdf> /app/work/blocks.json --text /app/work/reading.txt --structured /app/work/structure.json
```

- **引擎选择**：默认 `auto` 优先调用 Poppler（`pdfinfo` + `pdftotext -bbox-layout`）；无 Poppler 时自动切换 PyMuPDF。若环境已装 PyMuPDF 且文档含表格、公式、扫描页或图表，建议直接或补充运行 PyMuPDF 并渲染待复核页：
```sh
python layout.py --engine pymupdf <pdf> /app/work/blocks_mupdf.json --text /app/work/reading_mupdf.txt --structured /app/work/structure_mupdf.json --render-flagged /app/work/renders
```
- **容错原则**：若返回 `status=restricted/unreadable`，如实写入运行状态与原因；若 `status=partial`，检查 `extract_errors` 与 `self_check.flagged_pages`，用另一引擎、渲染原图或可用 OCR 补读失败页，不因单页异常丢弃其余页。

## 3. 核查阅读顺序、页边与章节层级

先读 `/app/work/structure.json`（轻量结构索引）与 `/app/work/reading.txt`（按阅读顺序排布的导航文本），需要逐词/span 坐标时回查 `blocks.json`：

- **版面与读序**：核对 `self_check.layout_methods` 与 `uncertain_order_pages`。对双栏文档，重点复核首尾段、通栏标题/图表上下及跨页处的句子接续；遇到 `native_uncertain`（如宽表、重叠跨栏块）必须结合块坐标与渲染图手动确认顺序。
- **页眉页脚与脚注**：检查每页 `margins`（`folio`/`running_matter`），确认未误删正文或作者单位；检查 `footnotes`，按引用符号关联回正文，不得一并当作页脚清除。
- **章节层级树**：以 `outline`（`title`、`byline`、`abstract`、编号标题 `1`/`1.1`/`I.`/`一、`、`acknowledgments`、`references`、`appendix`）及 PDF `bookmarks` 为基础，按 `level` 与 `parent_id` 还原完整层级，并用 `block_ids` 绑定每节正文。
- **逐字保真与断词**：保留原文逐字版本；若任务需可读连贯正文，参考 `dehyphenation_suggestions` 合并行尾连字符（`confidence=review_compound` 的复合词如 `self-`/`cross-` 须人工确认是否保留连字符），并记录改动。
- **可追溯定位**：每项结论、段落、表格、公式均附 `(file, page, block_id, bbox)`；跨栏或跨页元素给起止两处定位。

## 4. 重建复杂表格与图标题注

1. **图标题注**：核对 `captions` 中的 `Figure`/`Table`/`Algorithm`/`图`/`表` 编号、题注全文、页码与 `linked_image_boxes`。矢量图可能无位图框，必要时查看渲染图；图内文字归入图注说明，不混入正文段落。
2. **复杂表格**：基于 PyMuPDF 产出的 `tables`（含 `rows`、`cells` 的 `rowspan`/`colspan`、`header_rows` 与 `markdown` 预览），还原多层表头、合并单元格、行列归属、单位、空白/缺失标记（区分 `""`、`—` 与 `N/A`）。
3. **跨页续表**：检查 `continued_table_groups` 与 `continuation_of`（自动识别 `Table N (continued)`/`续表`、重复表头及页底-页顶同列结构）。合并续表时若 `repeated_header=true` 须去重表头行，并在出处注明跨越的物理页码与 `table_id`。
4. **未抽取表格**：对 `self_check.unextracted_tables`（图片型、无边框或 Poppler 跑出的表），查看对应页渲染图或 `blocks.json` 坐标手工重建，无法确认的单元格如实标注。

## 5. 公式与特殊字符核对

- 遍历 `equations`（自动配对独立公式号 `(1)`/`(15a)`、行尾编号及含 `CMMI`/`CMSY`/`CambriaMath`/`STIX`/`Symbol` 字体、希腊字母、数学运算符与上下标几何线索的行）。
- 对所有 `needs_visual_check=true` 的公式及 `self_check.glyph_warnings`（`\ufffd`、控制字节、PUA 私有区字符、`Symbol` 编码映射），结合 `/app/work/renders/page_NNN.png` 逐个核对公式编号、负号（`−`）、不等号（`≤`/`≥`）、上下标、希腊字母与分式。
- 无需解释公式科学含义；字形确实无法确认时，保留 `(page, block_id, bbox)` 与原抽取串并标明待核，严禁编造。

## 6. 完整性自查与最终交付

在写最终 `/app/output/result.json` 前逐项核对 `self_check` 与 `cross_references`：

1. **页数与扫描页**：确认 `extracted_page_count == page_count`、`missing_pages` 为空；对 `scanned_pages` / `zero_text_pages` / `rotated_pages` 注明已用渲染图/OCR 补核或标明受限原因。
2. **覆盖与交叉引用**：核对 `cross_references.referenced_but_missing_captions`（正文提及但未抽到题注的图表）、章节顺序、首末行、表格总行数与 `references.entry_count_estimate`。
3. **交付封装**：更新 `/app/output/result.json`（含 `case_id`、全部 `output_contract` 字段、诚实的 `status`、带页码/块号的 `sources`、`uncertainty` 及修正记录），并按任务要求将完整 Markdown/JSON 解析结果写入 `/app/output/`。

## 最小调用示例（仅作接口示意，非正式案例结果）

```sh
# 示例输入：sample_paper.pdf（2 页双栏论文，含 1 张表和 1 条编号公式）
python layout.py --engine pymupdf sample_paper.pdf /app/work/blocks.json \
  --text /app/work/reading.txt --structured /app/work/structure.json \
  --render-flagged /app/work/renders
```

示意 `structure.json` 关键片段（示例数据）：

```json
{
  "document_meta": {"filename": "sample_paper.pdf", "page_count": 2, "status": "text_extracted"},
  "outline": [{"id": "s1", "kind": "title", "level": 0, "title": "Sample Study", "page": 1, "block_id": "p1.b0"}],
  "tables": [{"id": "p2.t1", "page": 2, "caption_label": "Table 1", "row_count": 3, "col_count": 3, "continuation_of": null}],
  "equations": [{"id": "eq1", "equation_number": "(1)", "page": 1, "block_id": "p1.b6", "needs_visual_check": false}],
  "self_check": {"scanned_pages": [], "flagged_pages": [], "reading_order_blocks_preserved": true}
}
```
