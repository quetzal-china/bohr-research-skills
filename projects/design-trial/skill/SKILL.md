---
name: design-trial
description: Generate and revise auditable numerical, software, and low-risk classroom measurement experiments with falsifiable hypotheses, explicit controls, finite resource/booking bounds, failure recovery, and independent validation.
---

# Design Trial: Falsifiable Plans Under Real Constraints

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` fields/types/enums, and all 3 versioned candidate IDs — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize versioned designs, schedules, control matrices, and independent checks in `/app/output/`.

## 1. Falsifiable Hypothesis & Control Matrix
- State a **one-sentence falsifiable hypothesis**, primary endpoint, unit, minimum meaningful effect, inconclusive band, and stopping rule. Separate hard gates from preferences.
- Trace `experimental unit -> observations -> outcome`: factor levels, measurement method, confounders, order/cache/drift controls, failure handling. Separate **technical repeats vs independent units**.
- Map every control explicitly: `control -> alternative explanation ruled out -> expected reading -> action on failure`. Keep exploratory data distinct from final validation. Never write planned experiments as completed observations.

## 2. Resource, Price & Timeline Grounding
- Intersect allowed parameter domains, equipment limits, and valid measurement ranges before borrowing literature suggestions. Keep exact original values, conversions, rounding, and inclusive/exclusive endpoints.
- Place every step (prep, execution, switching, cleanup, QC, rework buffer) on one shared timeline: verify booking windows, exclusive-resource collisions, billing granularity/minimum lot, stock vs purchase, and total budget. Missing quotes stay `unknown` (never `0`).

## 3. Recompute Original Variants, Then Apply Minimal Revision
- Keep every given candidate version/ID verbatim; check ALL hard constraints from scratch after any edit (watch hidden costs like dropped controls, missed windows, or misused replicates).
- Power / factorial / control check: `python /skills/weekly-skill/scripts/design_power.py /app/work/design.json --out /app/work/power.json` (computes full factorial cell count, approximate two-sample `n` per group, randomization/blinding/control completeness).
- Optional serial-experiment checker: `python /skills/weekly-skill/planner.py --help` (see [METHOD.md](METHOD.md)).
- Independently cross-check tightest constraints (exact boundary, `-1` slot, shortfall, sensor failure). State stop triggers, recovery owner, and pending safety/ethics/equipment approvals honestly.

## 4. Warn-First Audit
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Domain checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
