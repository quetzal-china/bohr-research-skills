---
name: academic-slide-template-adapter
description: Migrate an academic talk to an actual PowerPoint template with editable slide content, inherited masters/layouts/placeholders, aspect-safe charts, page-level source anchors, speaker notes, and verified native PDF/PNG export.
---

# Academic Slide Template Adapter: Real Inheritance, Verified Fit

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract`, target template path, talk timing, slide count, and required artifact paths — `output_contract` **always overrides** any helper format.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early; write the real editable `.pptx`, rendered PDF/PNG preview(s), and change/provenance log to `/app/output/`.

## 1. Template Inheritance & Layout Adaptation Rules
- **Inherit the real master/layout/placeholders**: inspect `slideMasters`, `slideLayouts`, theme fonts/colors, and placeholder `idx`/type first. Never paste walls of text onto blank default slides pretending to use the template.
- **No unreadable shrinking or distortion**:
  - Maintain a clear typography hierarchy (title > subtitle > body > footnote). Never crush body text below legible size to cram a paragraph — split or tighten phrasing instead.
  - Scale charts/images **proportionally** (lock aspect ratio; never stretch axes or legends). Keep vector charts/embedded workbooks editable where present.
- **Whole-deck batch consistency**: apply consistent margins, headers, footers, page numbers, font pairing (CJK + Latin), color contrast, and figure numbering across **every** slide from cover to conclusions — not just slides 1–3.
- **Missing layout/placeholder/font**: record the exact fallback used and any substitution risk (e.g., LibreOffice font fallback causing line-wrap drift).

## 2. Content & Evidence Preservation
- Preserve verbatim numbers, units, error-bar labels, citations, and figure/table IDs from the source deck/paper. Do NOT invent missing charts or results.
- Keep speaker notes aligned with each adapted slide (purpose, emphasis, timing, Q&A source anchors) without dumping slide text verbatim.
- Record every source-to-target slide mapping and preservation rule (what stayed, what merged, what split, what was deferred).

## 3. Mandatory Render & Geometry Check
1. Check environment: `python /skills/weekly-skill/slide_adapter.py doctor` (optional; reports `python-pptx`/`pymupdf` availability).
2. Render `.pptx` -> PDF (`soffice --headless --convert-to pdf`) -> PNG (`pdftoppm -png -r 150`) when available. Inspect for overflow, clipping, stretched images, dropped fonts, blank slides, and missing visible numbers (`slide_adapter.py` checks visible PDF text!).
3. If renderer fails or is missing, keep the valid editable `.pptx`, mark honest `partial` status, and log the exact rendering exception — never fabricate a PDF/PNG.

## 4. Audit & 1-Turn Self-Repair
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --pptx /app/output/<presentation.pptx> [--pdf /app/output/<presentation.pdf>] [--template /input/<template.pptx>] [--materials /input]`
On exit code `1`, fix contract drift, template master/layout/theme drift, placeholders, or invalid PDF previews; review `warnings` for off-theme font overrides, EMU text-box overflow, stretched image aspect ratios, missing source Figure/Table IDs/numbers, or PDF page-count/blank-page mismatches. See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
