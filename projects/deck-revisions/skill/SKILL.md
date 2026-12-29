---
name: deck-revisions
description: Create or surgically revise editable PowerPoint (.pptx) academic presentations while preserving slide masters, run styles, speaker notes, exact source provenance, version diffs, and rendered PDF/PNG overflow checks.
---

# Deck Revisions: Surgical Editable Slides With Proof

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` fields/types/enums, target audience, talk duration, slide count, and required artifact paths — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early; write the real editable `.pptx`, rendered PDF/PNG preview(s) (when LibreOffice/Poppler are available), and change log to `/app/output/`.

## 1. Surgical Edit & Master-Preservation Rules
- **Order by presentation order (`sldIdLst`)**, never raw zip filename (`slide1.xml` may NOT be page 1).
- **Preserve template inheritance**: keep master, layouts, theme fonts/colors, footers, page numbers, run styling (`<a:rPr>`), and hidden-slide flags (`show="0"` — never silently edit hidden slides unless explicitly in scope).
- **One claim per slide**: distill prose into scannable phrases; keep speaker notes complementary (transitions, caveats, Q&A backups), never pasted duplicates of slide text.
- **Zero unrequested collateral edits**: touch ONLY declared target slots/slides; verify unchanged XML parts remain byte-identical (hash/diff check).
- **Round-by-round rollback**: record `parent_sha256`, target slot, `old`, `new`, `reason`, and source `sha256`/locator/quote for every edit.

## 2. Scientific Fidelity & Chart/Table Discipline
- Never round, alter, or invent numbers, units, error-bar labels (`SD`/`SE`/`95% CI`/`n`/`p`), or citations.
- Distinguish real embedded charts/data tables from schematic illustrations; never put fake placeholder plots in place of missing figures (flag missing image assets explicitly).
- Cross-check slide text, tables, captions, and speaker notes against original paper/CSV locators.

## 3. Mandatory Render & Layout Verification Loop
1. Render `.pptx` -> PDF (`soffice --headless --convert-to pdf`) -> PNG (`pdftoppm -png -r 150`) when available.
2. **Check visually and programmatically**: text clipping/overflow, font substitution, overlapping boxes, missing/cropped images, chart distortion, blank/broken slides, and notes alignment.
3. If the renderer is missing or fails, **do NOT fabricate a PDF/PNG** — deliver the valid editable `.pptx`, set honest `partial` status, and record the exact rendering gap and manual check needed.

## 4. Direct-Output Audit & 1-Turn Self-Repair
Optional surgical XML editor: `python /skills/weekly-skill/revise.py scan <in.pptx>` / `edit <in.pptx> <plan.json> <out_dir>` (see [METHOD.md](METHOD.md)).
Before finishing, run:
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input --pptx /app/output/<deck.pptx> [--pdf /app/output/<preview.pdf>]`
On exit code `1`, fix contract drift, placeholders, or missing/broken `.pptx`/`.pdf`; also review `warnings` for EMU text-box overflow, chart/table numeric drift vs `--materials`, duplicate slide-copied notes, or missing change-log provenance. See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
