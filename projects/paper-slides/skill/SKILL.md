---
name: paper-slides
description: Turn a research paper into a timed, editable academic presentation in the supplied PowerPoint template, with one claim per slide, verified figure/table provenance, complementary speaker notes, and real render checks.
---

# Paper Slides: Restructure the Story, Keep Every Source

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract`, target audience, talk duration/seconds budget, slide limit, template path, and artifact paths — `output_contract` **always overrides** helper schemas.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early; write the real editable `.pptx`, rendered PDF/PNG preview(s), and page-level evidence map to `/app/output/`.

## 1. Narrative Restructuring (NOT Paragraph Dumping)
- **One claim per slide**: convert continuous prose into a scannable storyline (`Question -> Approach -> Core Evidence -> Controls/Ablations -> Limitations & Takeaway`). Allocate time explicitly so slide seconds sum to the talk budget.
- **No copy-paste walls**: rewrite paragraphs into concise headline + 3–5 structured phrases (assertion-evidence style where possible).
- **Separate main vs backup**: put dense secondary tables or deep derivations in appendix/backup slides only if allowed by slide count.

## 2. Strict Paper-to-Slide Evidence Binding
- Bind every slide claim, number, figure, and table to exact paper locators (figure/table number, section/page, verbatim quote or source cell).
- **No cross-row / cross-version / cross-unit mixing**: never subtract or compare values from different paper versions, metrics, scopes, or units.
- Distinguish **paper's own results** vs **cited prior work** vs **schematic illustration**. Never present schematic diagrams as experimental data or invent missing plots.
- **Speaker notes complement — never duplicate — slide text**: include pacing cues, transitions, exact caveats/conditions, source locators, and likely Q&A answers.

## 3. Template Fit & Render Verification Loop
- Inherit the supplied `.pptx` template's masters, layouts, named/indexed placeholders, fonts, and palette. Keep aspect ratios locked on inserted figures/charts.
- Render `.pptx` -> PDF (`soffice --headless --convert-to pdf`) -> PNG (`pdftoppm -png -r 150`) when available. Inspect every slide for overflow, clipping, font fallback, blank slides, chart/label readability, and repeated-number consistency (`render.py` checks visible counts!).
- If the renderer fails or is missing, keep the valid editable `.pptx`, record honest `partial` status, and document the rendering gap — never fabricate previews.

## 4. Audit & 1-Turn Self-Repair
Optional fact-bound story compiler: `python /skills/weekly-skill/story.py facts.json outline.json /app/work/plan.json` (see [METHOD.md](METHOD.md)).
Before finishing, run:
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --pptx /app/output/<deck.pptx> [--pdf /app/output/<preview.pdf>] [--budget-seconds <N>] [--materials /input]`
On exit code `1`, fix contract drift, placeholders, time-budget mismatch, or invalid PDF previews; review `warnings` for missing paper Figure/Table coverage, ungrounded slide numbers, EMU text-box overflow, excessive bullets/speaking pace, or duplicated speaker notes. See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
