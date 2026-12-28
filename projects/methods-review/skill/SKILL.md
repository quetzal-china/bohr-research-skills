---
name: paired-unit-methods-review
description: Review research methods and statistics, especially experimental units, pairing, technical repeats, and overconfident inference. Produce source-located findings with appropriate remedies and uncertainty.
---

# Paired-Unit Methods Review: Estimand First, Verified Checks

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` fields/types/enums, and requested Office/preview artifacts — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize the full evidence-backed review report in `/app/output/`.

## 1. Core Statistical Review Protocol
1. **Map study to estimand**: identify target, independent assigned/sampled unit, observed units, condition, endpoint/time, and comparison. Draw a mapping `assignment/sampling -> observations -> analysis rows`. Cross-check Methods, figures, captions, participant flow, and supplements for what each `n` counts (enrolled vs analyzed, missing/excluded). Shared batch/device/subject/period rows do NOT establish independent replication.
2. **Check model against mapping**: distinguish independent units, paired observations, technical repeats, and higher-level clusters. Follow stated model, clustering, pairing, `df`, and `n`. Correlated rows alone do not prove a defect — confirm mismatch only when **both** design and analysis are documented. Inspect grouping/covariance of hierarchical models before flagging pseudoreplication. Never reconstruct `p` values from guessed pairings.
3. **Cover every requested facet**: design/variables (assignment, comparators, endpoint/time), methods/sample size (dependence, missingness, multiplicity, analysis population, power), results (effect direction, scale, intervals, `df`, `p`, `n` across text/tables), and any extra rubric facets (citations, declarations). Mark each facet `checked`, `pending`, or `unexamined`. Never infer an unreported method was absent.
4. **Actionable, evidence-based findings**: per finding give `ID | category | original location/quote | comparison evidence | type | severity | impact | revision/confirmation request`. Separate verified errors, evidence gaps, and suggestions; separate unsupported causal claims from calculation errors. Never prescribe simple averaging without checking estimand, weighting, missingness, and design.

## 2. Optional Numerical & Rigor Checks (Preserved Core)
- **Two-condition matched measurements**: see [paired-audit.md](paired-audit.md) (`scripts/audit_paired_units.py`). Use sign check for direction among nonzero changes; use paired-mean check for reported paired t-tests (including unchanged units). Never substitute a sign `p` for a mean test.
- **Disjoint independent groups**: see [independent-audit.md](independent-audit.md) (`scripts/audit_independent_groups.py`). Weights unit means equally; reports group `n`/means, difference, SE, and Welch `df` (interval/`p` only when supported). Never invent pairs for separate groups.
- **Statistical-rigor & leakage scan**: `python /skills/weekly-skill/scripts/check_rigor.py /input --out /app/work/rigor.json` (flags missing multiple-testing correction, `df` vs `n` mismatches, small-`n` parametric assumptions, paired/unpaired cues, and preprocessing-before-split leakage).

## 3. Warn-First Audit
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Domain/facet checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
