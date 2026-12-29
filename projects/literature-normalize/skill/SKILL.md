---
name: literature-normalize
description: Provenance-aware cleaning and standardization of literature extraction tables: locale numbers, explicit unit/affine conversion, asymmetric uncertainty & LOD preservation, and layered deduplication vs independent replicates.
---

# Literature Normalize: From Raw Extractions to Statistically Honest Tables

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, `environment/resources.yaml` (if present), and all supplied extraction tables/source texts FIRST. Preserve `case_id` and every `output_contract` key, type, enum, and path — `output_contract` **always overrides** any helper schema.
2. Run the 1-command direct table/anomaly inspector before writing cleaning code (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`, deliver outputs in `/app/output`. Save an honest partial checkpoint to `/app/output/result.json` early, then refine and overwrite cleanly. Internal helper files (`summary.json`) never replace `output_contract`.

## 1. Identity & Source Provenance First
- **Inventory & raw preservation**: Record file version, encoding, sheet, original row number, paper ID, page/table/row/col locator, extractor tool, and exact raw string for EVERY row. Never overwrite raw values or attribute manual reformatting to original authors. Keep unmapped columns; when splitting wide multi-metric rows into long form, bind every child row to its `parent_row_id`.
- **Cross-check source text**: Verify headers, footnotes, captions, multipliers (`×10^3`), signs (`-`/`\u2212`), error semantics (`SD`/`SEM`/`95% CI`/`IQR`/asymmetric `+a/-b`), conditions, and locale number format (comma decimal vs thousands separator). Record header-inherited units explicitly. Separate: `not_reported`, `extraction_failed`, `unknown_unit`, `below_lod` (`<x`), `source_unavailable`, and true `0`.

## 2. Explicit Unit & Uncertainty Conversion
- Convert ONLY via explicit, traceable rules (`raw_value`, `raw_unit`, `target_unit`, `formula`, `parameter_source`, `converted_value`). Round ONLY after conversion.
- **Case & affine traps**: Case changes order of magnitude (`mM` != `MM`, `mW` != `MW`). Under positive affine transforms `y = a*x + b` (e.g., `°C -> K`), shift center AND absolute interval endpoints by `+b`, while scaling uncertainties/differences (`SD`, `SEM`, `±err`, `+err/-err`) by `a` ONLY (never add `+b` to errors!).
- **Intervals & LOD**: Preserve censored inequalities (`<`, `<=`, `>`); never replace intervals lacking a center with synthetic midpoints. Check denominators, time/concentration bases, and external parameters — hold rows with missing parameters, nonlinear mappings, or semantic conflicts in `needs_review`.

## 3. Layered Deduplication (Never Merge by Value Alone)
- Entity aliases require explicit vocabulary, ID, or source-text evidence. Match on full identity: `(paper_version, measurement, metric, entity, condition, replicate_id, stat_definition, method)` PLUS comparator, value, and uncertainty semantics.
- **Duplicate export vs independent replicate**: Merge duplicate extractions of the SAME measurement while retaining all member IDs; NEVER delete independent experimental replicates. Missing keys cannot prove identity; never merge merely because rounded center values match (asymmetric errors or version revisions may differ!). Keep same-key conflicts separate, exclude from pooled stats, and list verification steps.
- Optional batch reconciler: for linear/affine long tables, `reconcile.py` ([METHOD.md](METHOD.md)) produces deterministic audit logs (`python /skills/weekly-skill/reconcile.py /app/work/rows.csv /app/work/rules.json /app/output/audit`). Do not edit files in the install dir.

## 4. Unit/LOD Normalizer, Conservation & Warn-First Audit
Optional SI/molar/temp/energy converter + LOD inequality + asymmetric uncertainty + EU-decimal disambiguator: `python /skills/weekly-skill/scripts/normalize_units.py /app/work/norm_spec.json --out /app/work/normalized.json`.
Account for EVERY row: `raw_rows -> expanded_records -> accepted_representatives + duplicate_members + needs_review_rows`. State clearly which subset is safe for pooling and which conflicts/rows must be excluded. Then run:
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
On exit code `1`, fix every item in `errors` and re-run until `0` (review `warnings` for conservation drift, dropped units/provenance, or unreviewed conflicts). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
