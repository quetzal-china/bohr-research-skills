---
name: research-data-cleaning
description: Clean scientific tables with automated raw profiling, auditable field rules, row-level disposition ledgers, detection-limit/missingness fidelity, before/after lossless diff verification, and warn-first contract auditing.
---

# Research Data Cleaning: Auditable Rules, Zero Silent Loss

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, data dictionary, and actual files. Preserve `case_id`, exact `output_contract` fields/types/enums, and required artifact paths — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly & profile format/missingness/PK traps in 1 shot:
   - `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
   - `python /skills/weekly-skill/scripts/diff_clean.py --raw /input/data.csv [--key id_col] --out /app/work/raw_profile.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then deliver cleaned table(s), rules, execution script, ledger, and quality report into `/app/output/`.

## 1. Rule Design From Data Dictionary
- Record encoding, delimiter, physical source lines, observation granularity, and exact primary key (sample + time + treatment + replicate ID as needed). Check empty keys, collisions, and post-normalization collisions.
- **Per-column missingness & censored values**: separate `blank`, `missing`, `not_measured`, `not_detected`, `<LOD`/`>ULOQ` censored limits, and true numeric `0`. Never apply one global missing-token list blindly across every column or coerce missing values to `0`.
- **Duplicates & conflicts**: keep auditable representative for exact duplicates; route conflicting duplicate keys to pending review (never silently overwrite). Document physical-range flags separately from statistical outlier diagnostics; impute/exclude **only** when explicitly authorized (keep raw un-imputed values too).
- **Units, decimals & timestamps**: allow same-dimension conversions only (preserve raw value, raw unit, factor, and target unit; offset conversions need an explicit formula). Flag mixed date formats (`YYYY-MM-DD` vs `MM/DD/YYYY`) and EU/US decimal conventions; never guess missing TZ/location.

## 2. Optional Cleaning Engine (`clean.py`, Stdlib-Only)
For single tables with explicit keys, dictionary, and delimiter:
`python3 -B /skills/weekly-skill/clean.py /input/data.csv /app/work/rules.json /app/work/cleaning-v1`
- Emits `clean.csv` (kept rows only; missing/censored blanked), `ledger.jsonl` (raw values, disposition, `line_end`, censored limit & operator), `measurements.csv` (long-form `measured`/`censored`/missing statuses linked by `clean_row`), and `quality.json` (counts + SHA-256).
- For workbooks, multi-table joins (check key cardinality before joining!), read-only SQLite, or custom imputation, write a dedicated reproducible script producing the same row-level ledger and reconciliation.

## 3. Before/After Lossless Diff & Warn-First Audit
Verify **`input_rows == sum(dispositions)`**, **`len(clean_rows) == kept`**, zero silent missing-to-zero coercion, and distribution shifts:
- `python /skills/weekly-skill/scripts/diff_clean.py --raw /input/data.csv --clean /app/output/clean.csv --ledger /app/output/ledger.jsonl --key id_col`
- `python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input [--raw /input/data.csv --clean /app/output/clean.csv --ledger /app/output/ledger.jsonl]`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Diff/domain checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
