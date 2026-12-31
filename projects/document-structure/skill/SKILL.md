---
name: document-structure
description: Parse scientific PDFs into page- and block-anchored structured output — multi-column reading order, full front/back-matter hierarchy, captions, complex/multi-page tables, formula symbols, and honest scanned/garbled-font flags.
---

# Document Structure: True Reading Order, Page-Anchored Blocks

## 0. Fast-Path 4-Turn Execution Protocol (Anti-Timeout & Contract-First)
Strict budget awareness: finish cleanly in **4–6 turns** and write a schema-valid `/app/output/result.json` early so slow gateways can never produce a zero-score timeout.
1. **Turn 1 — Contract + One-Shot Extraction (single batched shell call)**:
   - Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve exact `case_id`, `output_contract` keys/types/enums, and requested scope — `output_contract` **always overrides** any helper schema.
   - Run the one-shot inspector + deterministic layout engine (PyMuPDF-first with 45s table budget & Poppler fallback; separates repeating headers/footers across pages, restores two-column reading order, extracts merged/continued tables, outline, captions, equations, footnotes, references, and flags scanned/garbled pages):
     `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json --extract-dir /app/work/parsed`
2. **Turn 2 — Digest & Early Checkpoint**:
   - Inspect `/app/work/inventory.json` and `/app/work/parsed/*.summary.json` first (never `cat` giant raw JSON dumps into context). Query targeted slices of `/app/work/parsed/*.structure.json` and `*.reading.txt` via short Python one-liners.
   - Immediately write an honest, schema-valid checkpoint to `/app/output/result.json` containing `case_id` and every required `output_contract` field.
3. **Turn 3 — Full Verbatim Fidelity & Targeted Visual Check**:
   - Populate complete verbatim blocks, section hierarchy, captions, merged/continued tables, equations, references, footnotes, and per-item `page` + `bbox`/`block_id` anchors directly from `/app/work/parsed/*.structure.json` and `*.reading.txt`.
   - ONLY if `flagged_pages` contains unreadable/math-symbol/image-table/scanned pages needed for the task, render targeted PNGs (`python /skills/weekly-skill/layout.py --engine pymupdf --overwrite --render-flagged /app/work/renders --max-renders 6 <pdf> /app/work/blocks.json`) and verify verbatim symbols instead of guessing.
4. **Turn 4 — Warn-First Audit & Finalize**:
   - Run `python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`.
   - Fix all `errors` (exit `1`) and resolve real `warnings` (missing captions/equations/front-back matter, running chrome leakage, page-count mismatch, unlinked continued tables, unflagged scanned/garbled spans), then re-run to confirm `status == "pass"`.

## 1. Layout, Reading-Order & Completeness Decision Tree
- **Full document hierarchy**: extract verbatim **title**, **authors & affiliations**, **abstract**, **numbered section tree** (`1`, `1.1`, `Methods`, `Appendix`), **figure/table captions**, **footnotes**, **equation blocks**, and **references** — each anchored with `page` + `bbox`/`block_id`.
- **Suppress running chrome first**: keep repeating headers, footers, page numbers, and DOIs tagged as `header`/`footer`/`running_matter` — never merge running chrome into body prose.
- **Multi-column reading order**: separate **full-width spanning bands** (`width > 0.62 * page_width`: title, abstract, wide tables/figures) from **columnar body bands**. Read top-to-bottom within column 1 before column 2 — never interleave left/right lines horizontally.
- **Cross-column & cross-page continuation**: stitch paragraphs split across column or page boundaries using safe de-hyphenation suggestions (`dehyphenation_suggestions`) while preserving per-segment `page` and `bbox` anchors.
- **Complex & cross-page tables**:
  - Preserve multi-row headers (`header_rows`), merged cells (`rowspan`/`colspan`), row labels, header units, missing tokens (`—`/`NA`), and table footnotes.
  - Link continued tables across pages explicitly (`continued_from` / `continued_to` page & table ID, noting repeated headers). Flag raster/image-only tables (`unextracted_tables`) as `image_table_unparsed` or inspect visually rather than inventing cells.
- **Formulas & special symbols**:
  - Preserve equation labels `(1)`, sub/superscripts, Greek letters, ligatures, and true minus signs (`\u2212`).
  - Whenever `equations_needing_check` flags `symbol_font_encoding`, `sub_superscript_geometry`, `pua_glyph`, or flattened math (`x2` vs `x^2`), inspect rendered page/region PNGs (`pymupdf` `get_pixmap`) to verify verbatim symbols.
- **Scanned / encrypted / garbled PDFs**: if text layer is empty, sparse (`scanned_pages`), encrypted (`restricted`), or corrupted (`\ufffd`, `(cid:XX)`, Private-Use-Area glyphs), report exact status (`scanned_no_text_layer` / `encrypted` / `garbled_encoding`) with affected pages & bboxes (never fabricate missing characters).

## 2. Helper CLI & Warn-First Audit Reference
- **Standalone layout engine** (already invoked by `inspect_inputs.py --extract-dir`, or callable directly with `--overwrite` / `--summary` / `--render-flagged` / `--time-budget`): `python /skills/weekly-skill/layout.py --help` ([METHOD.md](METHOD.md)).
- **Warn-first auditor**: `audit_output.py` exits `1` **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Page-count, section-order, empty-table, caption, equation-number, continued-table, running-chrome leakage, front/back-matter, scanned-page, and garbled-encoding checks emit non-blocking `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
