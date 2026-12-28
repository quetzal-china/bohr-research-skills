---
name: paper-slides
description: Turn a research paper into a timed, editable academic presentation in the supplied PowerPoint template, with assertion-evidence slides, verified figure/table provenance, complementary speaker notes, and real render checks.
---

# Paper Slides: Restructure the Story, Keep Every Source

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract`, target audience, talk duration/seconds budget, slide limit, template path, and artifact paths — `output_contract` **always overrides** helper schemas.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early; write the real editable `.pptx`, rendered PDF/PNG preview(s), and page-level evidence map to `/app/output/`.

## 1. Visual Storytelling & Assertion-Evidence Design (NOT Paragraph Dumping)
- **One claim per slide**: every content slide uses a **1-line declarative takeaway title** (never generic "Results" or "Method"), paired with a visual/table/structured callout + at most **3–5 concise bullets** (<=12–15 words each, body font >=14–16pt, generous whitespace, zero paragraph walls).
- **Clear narrative rhythm**: `Title -> Motivation & Gap -> Approach / Pipeline -> Core Quantitative Evidence -> Controls & Ablations -> Limitations & Takeaway` (+ optional backup slides if slide limit permits). Allocate explicit seconds per main slide (~45–90s/slide) summing to the talk budget.

## 2. Strict Paper-to-Slide Evidence Binding
- Bind every slide claim, number, figure, and table to exact paper locators (figure/table number, section/page, verbatim quote or source cell).
- **No cross-row / cross-version / cross-unit mixing**: never subtract or compare values from different paper versions, metrics, scopes, or units.
- Distinguish **paper's own results** vs **cited prior work** vs **schematic illustration**. Never present schematic diagrams as experimental data or invent missing plots.
- **Speaker notes complement — never duplicate — slide text**: include transitions, oral framing, pacing cues, exact caveats/conditions, source locators, and likely Q&A answers.

## 3. Template Fit & Render Verification Loop
- Open and inherit the supplied `.pptx` template's masters, layouts, named/indexed placeholders, theme fonts, and palette. Keep aspect ratios locked on inserted figures/charts.
- Render `.pptx` -> PDF (`soffice --headless --convert-to pdf`) -> PNG (`pdftoppm -png -r 150`) when available. Inspect every slide for overflow, clipping, overlapping shapes, font fallback, blank slides, chart/label readability, and repeated-number consistency.
- If the renderer fails or is missing, keep the valid editable `.pptx`, record honest `partial` status, and document the rendering gap — never fabricate previews.

## 4. Optional Helpers & Warn-First Audit
- **Optional helpers** (use ONLY if helpful; never required): `story.py` / `bind.py` / `render.py` ([METHOD.md](METHOD.md)).
- Before finishing, run the **warn-first** auditor:
  `python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --pptx /app/output/<deck.pptx> [--pdf /app/output/<preview.pdf>] [--budget-seconds <N>] [--materials /input]`
- Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, missing/corrupt PPTX/PDF, literal unresolved placeholders). Budget sum, overflow, overlap, notes, pacing, and figure/number coverage checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
