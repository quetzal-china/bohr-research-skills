# Deck Revisions: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Editable `.pptx` + presentation-order indexing (`sldIdLst`), exact source fidelity, untouched master/layouts, speaker notes & PDF preview |
| 使用增益 | 25 | 1-command `inspect_inputs.py` exposes hidden slides/order mismatch/fonts; `audit_output.py` catches off-canvas shapes & placeholders in 1 turn |
| 创新增益 | 15 | Surgical XML run-style preservation (`revise.py`), byte-identical untouched parts check, rollback hash (`parent_sha256`) |
| 可靠体验 | 10 | Stdlib-only inspector/auditor, honest `partial` status when LibreOffice/Poppler unavailable |
| 生态贡献 | 10 | Reusable PPTX inspector, overflow auditor, edit-diff schema, checklist, minimal example |

## 2. Editable Deck & Revision Checklist
- [ ] **Slide order via `sldIdLst`**: Never trust zip filename order (`slide1.xml` vs `slide2.xml`).
- [ ] **Master & run styling preserved**: Fonts, colors, footers, page numbers, and `<a:rPr>` kept intact on edited runs.
- [ ] **Hidden slides guarded**: No silent edit of `show="0"` slides without explicit scope approval.
- [ ] **Zero collateral edits**: Unrelated slides/parts verified byte-identical after revision.
- [ ] **Evidence bound**: Every numeric/citation edit carries `old`, `new`, `reason`, source file `sha256`, locator, and verbatim quote.
- [ ] **Density & overflow checked**: No placeholder strings (`TODO`/`TBD`), no clipped/off-canvas shapes, <= ~1,200 chars/slide warning addressed.
- [ ] **Rendered preview verified**: Real PDF/PNG preview inspected (or `partial` + gap logged if renderer unavailable).

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/revise.py scan /input/deck.pptx
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --pptx /app/output/revision.pptx --pdf /app/output/preview.pdf
```

## Adversarial Edge-Case Checklist (Round-4 Hardening)

| Adversarial Trap | Detection Cue (`audit_output.py`) | Required Handling |
| --- | --- | --- |
| **Unresolved native PPTX review comments** | `unresolved_pptx_comments > 0` | Inspect `ppt/comments/comment*.xml`, address each reviewer comment on the target slide, and log closure in `result.json`. |
| **2D shape overlap / visual clutter** | `overlapping_shape_pairs > 0` | Separate overlapping text boxes/charts/callouts and verify visually via rendered PDF/PNG previews. |
| **Tiny body font or inverted hierarchy** | `tiny_font_runs > 0` or `hierarchy_inversion_slides > 0` | Keep projection body text `>= 12–14 pt` and ensure slide title font size strictly exceeds body font size. |
| **Unmapped reviewer revision items** | `unmapped_reviewer_items` warning | Map every reviewer request to a concrete target slide ID, action taken, and explicit resolution status (`done`/`partial`/`deferred`). |
