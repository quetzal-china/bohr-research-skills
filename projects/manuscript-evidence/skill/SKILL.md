---
name: manuscript-evidence
description: Draft, revise, and audit source-grounded scientific manuscripts, aligning prose, tables, captions, and citations to exact materials with editable output, edit diffs, and explicit missing/conflict markers.
---

# Manuscript Evidence: Editable Prose, Verified Facts

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Record `case_id`, target audience/sections/language/format/limits, immutable text, and exact `output_contract` — it **always overrides** helper formats.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, write the full editable deliverable (`.md`/`.docx` + diff log as requested) to `/app/output/`, then finalize.
4. Deliver the **actual target manuscript/section**, never just an outline or unrequested expansion.

## 1. Evidence Ledger Before Prose
Read raw files directly — never trust metadata labels alone:
- **DOCX**: inspect body, tables, captions, XML **comments, tracked changes** (`<w:ins>`/`<w:del>`), and locked sections.
- **PDF / CSV / MD**: verify sub/superscripts, minus signs, reading order, encodings, units, missing tokens, footnotes; list unread pages.
- Record each core fact: `ID | Group/Comparison | Version/Time | Value & Unit | Denominator/n | Error Def & Conditions | Source Locator`. Use `bind.py` ([METHOD.md](METHOD.md)) when facts repeat across sentences.
- **Conflicts**: show old draft vs new table side by side; follow explicit revision authority or flag author confirmation. Never silently alter locked text.

## 2. Section-Role & Fidelity Rules
- **Title / Abstract / Conclusions**: write **last**; every number/qualifier must match Results/Tables identically.
- **Introduction**: known evidence -> specific gap -> one-sentence scope of what data can answer.
- **Methods**: executed steps only, sample flow, exclusions, statistical unit; separate **planned vs completed** and **technical replicates vs independent `n`**.
- **Results**: lead with direct finding, then group, value, direction, precision, unit, denominator, locator. Recompute derived deltas/ratios/CIs with formula; keep **null/non-significant/counter** results. Never infer significance from error-bar overlap.
- **Tables & Captions**: self-contained captions (`n`, panels, legend, error-bar definition only if reported, conditions, symbols). Missing pixels -> state gap honestly.
- **Discussion**: separate observation, interpretation, competing explanations, and limitations.
- **Declarations & References**: include requested fields only. **Never** invent ethics IDs, DOIs, or default `"None"` statements.

## 3. Citations & Zero-Fabrication
- Bind citations directly to supported claims (methods != efficacy proof); separate full-text, abstract-only, and secondary quotes.
- Verify verbatim author, year, title, journal, pages, and DOI against materials. Remove orphan/decorative citations.
- Keep qualifiers exact (`associated` != `causes`, `trend` != `significant`).
- Render PDF/PNG previews for Word/figures when tools exist; if unavailable, keep editable file and note uninspected layout.

## 4. Audit & 1-Turn Self-Repair
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input --draft /app/output/<draft.md>`
On exit code `1`, fix contract drift, placeholders, unverified DOIs, or numeric mismatches and re-run until `0`. See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
