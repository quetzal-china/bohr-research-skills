---
name: document-structure
description: Parse scientific PDFs into page- and block-anchored structured output — multi-column reading order, section hierarchy, captions, complex/multi-page tables, formula symbols, and honest scanned/garbled-font flags.
---

# Document Structure: True Reading Order, Page-Anchored Blocks

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` keys/types/enums, and requested scope — `output_contract` **always overrides** any helper schema.
2. Inspect raw PDFs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize structured blocks, tables, sections, and unreadable-span flags into `/app/output/`.

## 1. Layout & Reading-Order Decision Tree
- **Multi-column papers**: separate **full-width bands** (title, authors, abstract, spanning tables/figures) from **columnar body bands**. Read top-to-bottom within column 1 before column 2 — never interleave left/right lines horizontally.
- **Suppress running chrome**: detect repeating headers, footers, page numbers, and DOIs across pages and keep them tagged `header`/`footer` rather than merging into prose paragraphs.
- **Section hierarchy**: reconstruct numbered headings (`1`, `1.1`, `Methods`, `References`, `Appendix`) preserving original labels and page/block/bbox anchors.
- **Cross-page & complex tables**: preserve multi-row headers, merged cells (`rowspan`/`colspan`), row labels, units, missing tokens, and footnotes. Link continued tables across pages explicitly (`continued_from` page/table ID).
- **Formulas & special symbols**: preserve equation labels, sub/superscripts, Greek letters, and minus signs (`\u2212`). Check raw PDF font/glyph extraction vs visual page image whenever text looks flattened or garbled.
- **Scanned / encrypted / garbled PDFs**: if text layer is empty, sparse, or corrupted (e.g., mojibake/`\ufffd`), report `scanned_no_text_layer` / `encrypted` / `garbled_encoding` honestly (use visual inspection/OCR if available; never fabricate missing characters).

## 2. Optional Helper & Warn-First Audit
Optional geometry/layout helper (keep optional — use only when it fits the task): `python /skills/weekly-skill/layout.py --help` (see [METHOD.md](METHOD.md)).
Before finishing, run:
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). `inspect_inputs.py` surfaces two-column pages, continued tables, equation numbers, and repeating headers/footers; `audit_output.py` emits page-count, section-order, empty-table, and caption-coverage `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
