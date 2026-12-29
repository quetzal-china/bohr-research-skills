---
name: replayable-analysis
description: Execute end-to-end replayable research analyses from CSV, workbooks, or read-only databases with DAG lineage verification, sample-flow conservation, checksummed artifacts, and warn-first contract auditing.
---

# Replayable Analysis: Every Number Recomputable

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` fields/types/enums, and required paths — `output_contract` **always overrides** any helper schema. Execute **real computations** (never just a plan).
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then update with final tables, figures, code, hashes, and verification logs in `/app/output/`.

## 1. Know What One Row Is
- Inventory every file, sheet, table/view, column type, encoding, row count, and missing code. Distinguish **data row**, **sampling unit**, **repeated measurement**, and **entity**. Keep read-only DB connections; never mutate raw sources.
- Before joining tables, check key uniqueness, unmatched keys, null keys, pre/post row counts, and totals (never silently inflate denominators via accidental many-to-many joins).

## 2. Clean With Disposition Ledger & Compute Faithfully
- Preserve raw snapshot + cleaned table + row-level disposition ledger (raw value, revised value, rule, source line, reason). Run sensitivity check for disputed rules rather than silently dropping rows.
- Specify numerator, denominator, direction, filter, effective `n`, and unit for every statistic. Repeated measurements on the same entity cannot inflate independent `n`. For predictive tasks: split by entity/time, fit preprocessing inside train fold only, report baseline + out-of-sample error (zero leakage).
- **Independent cross-check**: recompute at least one headline number via a second independent path (e.g., `verify_pipeline.py --raw-csv ... --value-col ...`) to confirm row conservation, sign, denominator, and precision.

## 3. Figures, DAG Lineage & Optional Helper
- Drive figures directly from unrounded stats tables; label point meaning, true spacing/gaps, `SD`/`SE`/`CI`, and analysis unit. Re-open saved images/PDFs to verify legibility and zero clipping.
- Optional two-group descriptive workflow (stdlib-only, see [METHOD.md](METHOD.md)):
  `python /skills/weekly-skill/workflow.py input.csv plan.json /app/work/run1` (add `--previous old_run` to resume).
- Verify multi-step DAG acyclicity, sample-flow conservation (`n_in - n_dropped == n_out`), and SHA-256 replay checksums:
  `python /skills/weekly-skill/scripts/verify_pipeline.py --manifest /app/output/result.json --base-dir /app/output`

## 4. Warn-First Audit
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). DAG/sample-flow/checksum checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
