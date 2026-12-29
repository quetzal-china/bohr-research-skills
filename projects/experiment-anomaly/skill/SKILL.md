---
name: trace-pair-review
description: Interpret experimental measurements, curves, replicate series, multi-sheet workbooks, and paired computational comparisons. Locate anomalies at exact coordinates, weigh competing hypotheses, and propose executable checks.
---

# Trace Pair Review: Grounded Trends, Testable Causes

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` fields/types/enums, and source ambiguities — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize the 5-part analysis (trends, anomalies, ranked causes, executable checks, follow-up tests) in `/app/output/`.

## 1. Five-Part Evidence-Backed Analysis Protocol
1. **Trends**: state direction, inflection, plateau, amplitude, **interval**, **baseline/control**, and computation method (e.g., raw summary vs fit). Never just paraphrase rows.
2. **Anomalies**: pinpoint exact coordinates — `file`, `sheet/row/column`, `sample`, `batch`, `channel`, `split/estimator`, or `time/x`. Report **observed value**, **comparator**, **deviation/magnitude**, and **explicit threshold rule** (separate `source_stated` threshold vs `exploratory` threshold — note threshold ambiguity honestly).
3. **Candidate causes (ranked by evidence)**: for every candidate list **supporting evidence**, **excluding/contradicting evidence**, and **correlation-vs-causation risk**. Never declare an unproven physical/chemical mechanism as confirmed root cause.
4. **Executable verification steps**: concrete actions a second researcher can run (exact file/sheet/column to inspect, log to check, control/parallel replicate to re-read) — never vague advice like "check data quality".
5. **Follow-up experiments / checks**: targeted changes tied to top competing hypotheses (missing control, denser sampling, parameter sweep, replicate expansion). Label all proposed tests as **planned**, never executed.

## 2. Anti-Fabrication & Multi-Modal Data Rules
- Preserve exact source units, missing tokens (`NA`/`ND`/`-`), workbook sheet names, saturation/out-of-range flags, and method/threshold ambiguities.
- Never fabricate wet-lab measurements, missing replicates, hidden equipment logs, or causal proofs.
- Optional paired trace/series contrast tool: `python /skills/weekly-skill/scripts/contrast.py --help` (see [METHOD.md](METHOD.md)).

## 3. Direct-Output Audit (Warn-First)
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). `inspect_inputs.py` surfaces IQR/MAD robust Z-score outliers, saturation/clipping rails, blank/control failures, order-of-magnitude unit jumps (`>=50x`/`<=0.02x`), order/time drift, missing-value runs, and batch/confounder shifts; `audit_output.py` emits 5-part, falsification-evidence, magnitude, planned-framing & confounder `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
