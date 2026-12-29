---
name: verify-paper-method-replay
description: Verify a published numerical method by replaying candidate implementations on the same inputs, tracing environment and parameters, and comparing comparable metrics with sourced tolerances.
---

# Verify Paper Method Replay: Fair Inputs, Sourced Tolerances

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` fields/types/enums, and status vocabulary — `output_contract` **always overrides** any helper format.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize verified runs, metric comparisons, discrepancy attributions, and limitations in `/app/output/`.

## 1. Scope & Material Inventory Rule
- **Organizer scope rule**: Run the **actual candidate numerical methods supplied in the package** on identical inputs, checking parameter provenance, real runtime versions, and pre-declared tolerances. Synthetic organizer tests are **NOT** the original author's code, wet-lab experiments, or full-scale PMLB reproduction — label missing raw data/repos honestly as `missing`/`partial`.
- Record exact **runtime snapshot**: Python version, key package versions (e.g., `numpy`/`scipy`/`pandas`/`sklearn`), random seed(s), OS/hardware constraints, and file SHA-256 hashes.

## 2. Parameter Provenance & Fair Replay
- Build a parameter table separating three origins: `paper_explicit`, `code_default`, and `agent_assumed` (justify every conflict between prose, appendix, and code).
- Execute candidate implementations cleanly without altering benchmark inputs or tuning tolerances post-hoc to force a pass.
- Record **actual stdout/stderr, runtime, exit code, and raw numeric outputs** — never invent execution results.

## 3. Comparable Metric Check & Discrepancy Attribution
- Optional tolerance comparator: `python /skills/weekly-skill/scripts/compare_metrics.py --help` (see [COMPARISON.md](references/COMPARISON.md)).
- Only compare metrics with matching **dataset split, sample count, unit, direction, and rounding**.
- For any gap outside tolerance, attribute to testable causes ranked by evidence: `parameter_mismatch`, `version_or_library_diff`, `random_seed_variance`, `data_or_preprocessing_diff`, `implementation_bug`, or `underspecified_in_paper`. Separate **verified cause** from **hypothesis**.

## 4. Direct-Output Audit (Warn-First)
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Domain/delta checks (`abs_error`, `rel_error`, direction-of-effect sign flips, tolerance classification, drift attribution, and `blocked`/`partial`-vs-`verified` status consistency) report as `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
