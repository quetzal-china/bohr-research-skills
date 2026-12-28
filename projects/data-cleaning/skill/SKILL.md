---
name: research-data-cleaning
description: Clean scientific tables with auditable field rules, row-level disposition ledgers, detection-limit/missingness fidelity, unit conversion checks, and reproducible quality reports.
---

# Research Data Cleaning: Auditable Rules, Zero Silent Loss

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, data dictionary, and actual files. Preserve `case_id`, exact `output_contract` fields/types/enums, and required artifact paths — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then deliver cleaned table(s), rules, execution script, ledger, and quality report into `/app/output/`.

## 1. Rule Design From Data Dictionary
- Record encoding, delimiter, physical source lines, observation granularity, and exact primary key (sample + time + treatment + replicate ID as needed). Check empty keys, collisions, and post-normalization collisions.
- **Per-column missingness & censored values**: separate `blank`, `missing`, `not_measured`, `not_detected`, `<LOD`/`>ULOQ` censored limits, and true numeric `0`. Never apply one global missing-token list blindly across every column.
- **Duplicates & conflicts**: keep auditable representative for exact duplicates; route conflicting duplicate keys to pending review (never silently overwrite). Document physical-range flags separately from statistical outlier diagnostics; impute/exclude **only** when explicitly authorized (keep raw un-imputed values too).
- **Units & timestamps**: allow same-dimension conversions only (preserve raw value, raw unit, factor, and target unit; offset conversions need an explicit formula). Parse dates with explicit format and timezone — never guess missing TZ/location.

## 2. Optional Cleaning Engine (`clean.py`, Stdlib-Only)
For single tables with explicit keys, dictionary, and delimiter:
`python3 -B /skills/weekly-skill/clean.py /input/data.csv /app/work/rules.json /app/work/cleaning-v1`
- Emits `clean.csv` (kept rows only; missing/censored blanked), `ledger.jsonl` (raw values, disposition, `line_end`, censored limit & operator), `measurements.csv` (long-form `measured`/`censored`/missing statuses linked by `clean_row`), and `quality.json` (counts + SHA-256).
- For workbooks, multi-table joins (check key cardinality before joining!), read-only SQLite, or custom imputation, write a dedicated reproducible script producing the same row-level ledger and reconciliation.

## 3. Reconciliation & Warn-First Audit
Verify **`input_rows == sum(dispositions)`** and **`len(clean_rows) == kept`**, spot-check unit conversions, conflict groups, and out-of-range flags against raw lines.
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Accounting/domain checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
