# Document Structure Edge-Case Playbook

## 1. Multi-Column Reading Order
- Never rely on raw PDF text extraction order for 2-column or 3-column layouts.
- Group text blocks by column bounding box (`x0`, `x1`), reading top-to-bottom within each column, left-to-right across columns.
- Separate full-width spanning elements (title, abstract, spanning tables/figures) from column-bound body prose.

## 2. Split Tables & Footnotes
- Detect tables continuing across page breaks (`Table N (cont.)`, repeated header row, or missing closing rule).
- Merge split segments under one canonical `table_id` while preserving each page/row locator.
- Anchor table footnotes (`a`, `b`, `*`, `†`) directly to the table object rather than trailing body prose.

## 3. Scanned & OCR-Sparse Pages
- Flag pages with low character density or missing text layer as `ocr_needed` / `low_text_coverage`.
- Do not fabricate missing section headers or body text; report exact page indices and fallback status.

## 4. Equation & Caption Anchoring
- Keep display equations linked to their equation number and adjacent definition block ("where $x$ is ...").
- Attach figure/table captions to the nearest matching visual object, preserving exact labels (`Fig. 1a`, `Table S2`).

## 5. Section Hierarchy Integrity
- Preserve numbering (`1`, `1.1`, `1.1.1`) and detect orphan subsections or unnumbered appendices.
- Distinguish running headers/footers and page numbers from structural headings.
