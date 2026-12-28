---
name: document-structure
description: Parse scientific PDFs into page- and block-anchored structured output — multi-column reading order, full front/back-matter hierarchy, captions, complex/multi-page tables, formula symbols, and honest scanned/garbled-font flags.
---

# Document Structure: True Reading Order, Page-Anchored Blocks

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` keys/types/enums, and requested scope — `output_contract` **always overrides** any helper schema.
2. Inspect raw PDFs directly (zero schema setup — surfaces two-column pages, repeating headers/footers, captions, continued tables, equation numbers, front/back-matter pages, low-text pages, and `\ufffd`/`(cid:XX)`/PUA garbled glyphs):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize structured blocks, tables, sections, equations, captions, and unreadable-span flags into `/app/output/`.

## 1. Layout, Reading-Order & Completeness Decision Tree
- **Full document hierarchy**: extract verbatim **title**, **authors & affiliations**, **abstract**, **numbered section tree** (`1`, `1.1`, `Methods`, `Appendix`), **figure/table captions**, **footnotes**, **equation blocks**, and **references** — each anchored with `page` + `bbox`/block ID.
- **Suppress running chrome first**: detect repeating headers, footers, page numbers, and DOIs across pages and tag them `header`/`footer` — never merge running chrome into body prose.
- **Multi-column reading order**: separate **full-width spanning bands** (`width > 0.62 * page_width`: title, abstract, wide tables/figures) from **columnar body bands**. Read top-to-bottom within column 1 before column 2 — never interleave left/right lines horizontally.
- **Cross-column & cross-page continuation**: stitch paragraphs split across column or page boundaries with safe de-hyphenation while preserving per-segment `page` and `bbox` anchors.
- **Complex & cross-page tables**:
  - Preserve multi-row headers, merged cells (`rowspan`/`colspan`), row labels, header units, missing tokens (`—`/`NA`), and table footnotes.
  - Link continued tables across pages explicitly (`continued_from` / `continued_to` page & table ID). Flag raster/image-only tables as `image_table_unparsed` or inspect visually rather than inventing cells.
- **Formulas & special symbols**:
  - Preserve equation labels `(1)`, sub/superscripts, Greek letters, ligatures, and true minus signs (`\u2212`).
  - Whenever extracted math looks flattened (`x2` vs `x^2`) or garbled, inspect rendered page/region PNGs (`fitz` `get_pixmap`) to verify verbatim symbols.
- **Scanned / encrypted / garbled PDFs**: if text layer is empty, sparse, or corrupted (`\ufffd`, `(cid:XX)`, Private-Use-Area glyphs), report `scanned_no_text_layer` / `encrypted` / `garbled_encoding` with exact affected pages & bboxes (use visual inspection/OCR if available; never fabricate missing characters).

## 2. Optional Helper & Warn-First Audit
- **Optional helper** (use ONLY when it fits the task; never required): `python /skills/weekly-skill/layout.py --help` ([METHOD.md](METHOD.md)).
- Before finishing, run the **warn-first** auditor:
  `python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
- Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders).
- Page-count, section-order, empty-table, caption, equation-number, running-chrome leakage, front/back-matter, and unflagged garbled-encoding checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
