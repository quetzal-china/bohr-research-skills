---
name: academic-slide-template-adapter
description: Migrate an academic talk to an actual PowerPoint template with editable slide content, inherited masters/layouts/placeholders, aspect-safe charts, page-level source anchors, speaker notes, and verified native PDF/PNG export.
---

# Academic Slide Template Adapter: Real Inheritance, Verified Fit

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract`, target template path, talk timing, slide count, and required artifact paths — `output_contract` **always overrides** any helper format.
2. Inspect raw inputs directly (zero schema setup — extracts slide masters, layout names, placeholder `idx`/type + safe bounding boxes, theme fonts/colors, embedded workbooks, and aspect-ratio shifts):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early; write the real editable `.pptx`, rendered PDF/PNG preview(s), and change/provenance log to `/app/output/`.

## 1. Template Inheritance, Layout Geometry & Typography Preservation
- **Open the real template directly** (`Presentation(template_path)`): inherit `slideMasters`, `slideLayouts`, theme major/minor fonts, and theme color roles — never paste walls of text onto blank default slides pretending to use the template.
- **Fit inside placeholder safe zones**: map each source slide to its matching template layout (`Title`, `Section Header`, `Title + Content`, `Two Content`, `Comparison`) using exact `placeholder.idx` and safe bounding boxes from `inspect_inputs.py`.
- **Protect typography hierarchy & readability**: keep titles `>=22–28pt`, body `>=14–16pt`, footnotes `>=11–12pt`, clear contrast, and consistent CJK + Latin font pairing. Never crush font size below legibility to cram text — tighten phrasing or split across two slides instead.
- **Aspect-ratio & whole-deck consistency**: lock aspect ratio on every image/chart during 4:3 <-> 16:9 reflow (never stretch axes/legends); keep native tables and embedded chart workbooks editable; enforce consistent margins, headers, footers, and slide numbers from slide 1 to the final slide.
- **Fallbacks**: log any missing layout, placeholder, or font substitution risk (e.g., LibreOffice fallback affecting line wrap).

## 2. Content & Evidence Preservation
- Preserve verbatim numbers, units, error-bar labels, citations, and figure/table IDs from the source deck/paper. Do NOT invent missing charts or results.
- Align speaker notes to each adapted slide (purpose, transitions, timing, Q&A source anchors) without duplicating slide text verbatim. Record source-to-target slide mapping (kept, merged, split, deferred).

## 3. Render Verification & Optional Helpers
- **Optional helper**: `python /skills/weekly-skill/slide_adapter.py doctor` (reports `python-pptx`/`pymupdf` availability; see `slide_adapter.py` for optional build/PDF text check).
- Render `.pptx` -> PDF (`soffice --headless --convert-to pdf`) -> PNG (`pdftoppm -png -r 150`) when available. Inspect for overflow, clipping, stretched images, dropped fonts, blank slides, and missing visible numbers. If renderer is missing/fails, keep the valid editable `.pptx`, mark honest `partial` status, and log the exact exception.

## 4. Warn-First Audit & 1-Turn Self-Repair
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --pptx /app/output/<presentation.pptx> [--pdf /app/output/<presentation.pdf>] [--template /input/<template.pptx>] [--materials /input]`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, missing/corrupt PPTX/PDF, literal unresolved placeholders). Semantic template theme/layout drift, off-theme fonts, overflow, stretched aspect ratios, missing source anchors, and PDF page/blank checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
