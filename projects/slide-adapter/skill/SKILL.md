---
name: academic-slide-template-adapter
description: Migrate an academic talk to an actual PowerPoint template with editable slide content, inherited masters/layouts/placeholders, aspect-safe charts, page-level source anchors, speaker notes, and verified native PDF/PNG export.
---

# Academic Slide Template Adapter: Real Inheritance, Verified Fit

## 0. Fast-Path 4-Turn Execution Protocol (Anti-Timeout & Contract-First)
Finish cleanly in **4–6 turns** and write a schema-valid `/app/output/result.json` + editable `.pptx` early so slow gateways or renderers never cause a 900s zero-score timeout.
1. **Turn 1 — Contract + One-Shot Template & Source Digest (single batched shell call)**:
   - Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve exact `case_id`, `output_contract`, target template path, talk timing, slide count, and required artifact paths — `output_contract` **always overrides** any helper format.
   - Run the one-shot inspector + source digest (extracts `layout_index`, placeholder `idx`/type + safe bounding boxes in inches, theme fonts/colors, embedded workbooks, aspect-ratio shifts, existing source slides/notes, and PDF page previews) AND check available renderers (`slide_adapter.py doctor`):
     `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json --dump-source /app/work/source_digest.md && python /skills/weekly-skill/slide_adapter.py doctor`
2. **Turn 2 — Build Real Editable PPTX + Early Checkpoint**:
   - Read `/app/work/source_digest.md` and write ONE clean script `/app/work/build_deck.py` that opens the **real target template** (`Presentation(template_path)`), clears template sample slides, populates every slide via template `slide_layouts[layout_index]` + `placeholder.idx`, locks image aspect ratios, keeps tables/charts native & editable, attaches aligned speaker notes, and writes `/app/output/<presentation.pptx>`.
   - Immediately save an honest, schema-valid checkpoint to `/app/output/result.json` with `case_id` and every required `output_contract` field.
3. **Turn 3 — Render PDF/PNG Previews & Run Warn-First Audit**:
   - Export `.pptx -> .pdf` via isolated LibreOffice profile (`soffice -env:UserInstallation=file:///app/work/lo-profile --headless --convert-to pdf --outdir /app/output /app/output/<presentation.pptx>`) and render compact PNG previews (`pdftoppm -png -r 120` or `pymupdf` `get_pixmap(dpi=120)`) if available. If renderer is missing/fails, keep the valid editable `.pptx`, mark honest `partial` status, and log the exact exception.
   - Run the warn-first auditor:
     `python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --pptx /app/output/<presentation.pptx> [--pdf /app/output/<presentation.pdf>] [--template /input/<template.pptx>] [--materials /input]`
4. **Turn 4 — 1-Turn Surgical Repair & Finalize**:
   - Fix every contract `error` (exit `1`) and high-impact `warning` (template lineage drift, off-theme fonts, crushed `<10pt` text, off-canvas/overflow shapes, stretched images, missing speaker notes, missing source figure IDs/numbers, blank PDF pages). Re-export PDF/PNG only if `.pptx` changed, finalize `/app/output/result.json` with full `content_map`/provenance/change records, and confirm `audit_output.py` returns `status == "pass"`.

## 1. Template Inheritance, Layout Geometry & Typography Preservation
- **Open the real template directly** (`Presentation(template_path)`): inherit `slideMasters`, `slideLayouts`, theme major/minor/EA fonts, and theme color roles — never paste text onto blank default slides pretending to use the template.
- **Fit inside placeholder safe zones**: map each source slide to its matching template layout (`Title`, `Section Header`, `Title + Content`, `Two Content`, `Comparison`) using exact `layout_index`, `placeholder.idx`, and `bbox_in` from `inventory.json`.
- **Protect typography hierarchy & readability**: keep titles `>=22–28pt`, body `>=14–16pt`, footnotes `>=11–12pt`, clear contrast, and consistent CJK + Latin font pairing. Never crush font size below `10pt` to cram text — tighten phrasing or split across two slides instead.
- **Aspect-ratio & whole-deck consistency**: lock aspect ratio on every image/chart during 4:3 <-> 16:9 reflow (never stretch axes/legends); keep native tables and embedded chart workbooks editable; enforce consistent margins, headers, footers, and slide numbers from slide 1 to the final slide.
- **Fallbacks**: log any missing layout, placeholder, or font substitution risk (e.g., LibreOffice fallback affecting line wrap).

## 2. Content, Evidence & Notes Preservation
- Preserve verbatim numbers, units, error-bar labels, citations, and figure/table IDs from the source deck/paper. Do NOT invent missing charts or results.
- Align speaker notes to every adapted slide (purpose, transitions, timing, Q&A source anchors) without duplicating slide text verbatim. Record source-to-target slide mapping (kept, merged, split, deferred).

## 3. Warn-First Audit & Optional Helper Reference
- **Optional helper**: `python /skills/weekly-skill/slide_adapter.py --help` (`doctor`, `inspect`, `build` with OpenXML lineage + PDF visible-text verification).
- **Warn-first auditor**: `audit_output.py` exits `1` **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, missing/corrupt PPTX/PDF, literal unresolved placeholders). Semantic template theme/layout drift, off-theme fonts, crushed `<10pt` text, blank slides, incomplete speaker notes, overflow, stretched aspect ratios, missing source anchors (including PDF/PPTX materials), and PDF page/blank checks emit non-blocking `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
