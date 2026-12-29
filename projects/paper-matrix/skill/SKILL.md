---
name: paper-matrix
description: Align multiple research papers into a cell-verifiable comparison matrix across object, method, conditions, metrics, and outcomes while strictly separating incomparable settings, duplicates, and unreported values.
---

# Paper Matrix: Compare Only What Is Truly Comparable

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/comparison-workorder.json` (if present), `/input/task.md`, and `environment/resources.yaml`. Preserve `case_id`, exact `output_contract` fields/types/enums, comparison axes, units, and tolerances — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup — reads text, JSON, and PDFs when PyMuPDF is available; extracts `source_document_id`s, shared DOIs, units, table captions, and erratum/version cues):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize the cell-anchored matrix, comparable subsets, discrepancy explanations, and missing-data flags in `/app/output/`.

## 1. Deduplicate Sources & Define One Shared Dictionary
- Inventory every `source_document_id`; group conference/journal/correction/supplement/duplicate copies of the same study (record version choice; never double-count as independent replication).
- Give unreadable/scanned/off-topic documents an explicit row stating scope and handoff point.
- Matrix rows = `paper × distinct experimental arm/setting`. Freeze columns across:
  - **Object & source**: problem, material/model, dataset version, `n`, split, screening filter.
  - **Method & conditions**: control, method, dose/concentration/pH/light/time/irradiation or compute budget (separate optimal vs standard runs).
  - **Metric & outcome**: exact definition, direction, denominator, raw verbatim value + raw unit, precision, error range, canonical converted value + explicit formula (never overwrite raw values; split same-named metrics with differing definitions or lossy proxies like `% decolorization` vs `% TOC mineralization` into separate columns).
- **Per-cell provenance**: exact `source_document_id`, `paragraph_id` (keep verbatim, never renumber), shortest verbatim quote, and table/row/col/page. Distinguish `not_reported_after_search`, `unreadable`, `unverified`, and `conflict`. Never fill missing values with `0`.

## 2. Comparability Gate, 4-Way Contradiction Triage & Subgroup Synthesis
- Check pairwise match on `task`, `metric`, `units`, `material`, `target/pollutant`, `split`, `budget`, and domain-specific conditions (e.g., adsorption vs degradation, initial concentration, weighting).
- Compute signed deltas/rankings **ONLY within comparable subsets** with matching units and definitions. Never average across incompatible tasks, dyes, datasets, or unknown budgets.
- **4-way contradiction triage**: Classify every cross-paper disagreement explicitly as: **(1) `experimental_condition_mismatch`**, **(2) `metric_or_unit_definition_mismatch`**, **(3) `version_or_erratum_supersession`**, or **(4) `genuine_unresolved_contradiction`** (matched conditions, opposite direction/magnitude). Re-check headers, exponents, transforms, and errata; show both sides verbatim with locators.
- **Subgroup synthesis guardrail**: Summarize findings per comparable subgroup with exact counts (`k/N` supporting, `m/N` opposing, `u/N` unreported/incomparable). Never assert causality, significance, or "best method" from raw table order alone.

## 3. Optional Helpers & Warn-First Audit
- **Optional helpers** (use ONLY if helpful; never required): `compare_studies.py /app/work/rows.json --out /app/work/pairs.json` (comparability/contradiction triage) or `matrix.py packet.json new-report` ([METHOD.md](METHOD.md)).
- Before finishing, run the **warn-first** auditor:
  `python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
- Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Cell provenance, ambiguous zero, source-ID, comparability, and contradiction checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
