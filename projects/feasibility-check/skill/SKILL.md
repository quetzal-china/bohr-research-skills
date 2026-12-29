---
name: feasibility-check
description: Audit software, numerical, and low-risk measurement plans for versioned feasibility across assumptions, controls, equipment, time/cost budgets, parameter domains, failure risks, and safety approvals with concrete pass/block decisions.
---

# Feasibility Check: Verify Every Gate Before Starting

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` fields/types/enums, and all versioned candidate IDs — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup — extracts versions, numeric constraint lines, missing quotes, pending approvals, and exclusive-resource booking cues):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize the complete versioned review table, minimal counter-examples, and revision plan in `/app/output/`.

## 1. Freeze Evidence Hierarchy & Audit All 7 Categories
Separate **external literature facts**, **organizer contract constraints**, **candidate claims**, and **agent assumptions**. Cite exact file, version, section/table row, short quote, and applicability. Flag contradictions side by side (never silently pick one); distinguish missing pages, unreadable files, and completely absent data.
For every candidate version, review all 7 rows with `requirement | evidence | gap/uncertainty | impact | remedy | owner | deadline`:
1. **Assumptions & variables**: falsifiable question, independent/fixed/response variables, success threshold, direction.
2. **Controls**: baselines, blanks, calibration, independent units (technical repeats != independent `n`), QC counted once in budget/schedule.
3. **Equipment & materials**: model, range, precision, booking window, net consumption `samples * per_sample * (1 + loss_rate) + QC <= stock`, lead time (`available / external / procure / missing / pending`).
4. **Time & cost**: serial/parallel critical path, setup, turnover, rework, exclusive-device collisions, unit price × billable qty + fixed fee + currency + cap + headroom. **Missing quote != 0.** Check actual start/end slot intervals — lower-bound duration sum below deadline can still be unschedulable!
5. **Parameter domains**: exact finite domains, open/closed bounds, tolerances, dimensions, coupled constraints (use exact integers/fractions when possible).
6. **Risks & anomalies**: observable trigger, stop rule, preserve record, concrete fallback, review & recovery criterion (no fabricated probabilities).
7. **Ethics, safety & approvals**: licenses, privacy, permissions, owners, confirmation deadlines (missing approval stays `pending`, never self-approved).

## 2. Quantitative Bottlenecks, Verdict Separation & Minimal-Revision Re-Audit
- Separate **Hard Blockers** (violates domain bound, budget cap, exclusive slot collision, consumable shortfall, missing mandatory control/approval) from **Mitigable Risks** (tight headroom, missing quote, lead-time risk) and emit an explicit per-version verdict (`feasible` / `conditional_revise` / `infeasible`).
- Give minimal counter-examples for rejected versions, full verified schedules + arithmetic headroom for passing versions, and re-check **ALL 7 categories** (with cost/time deltas) after any minimal revision so fixes introduce zero new violations. Distinguish truncated search, incomplete data, and hard-constraint infeasibility; never present expected future gains as measured results.
- **Optional helpers** (use ONLY if helpful for complex discrete schedules/contention): `bottleneck_analyzer.py /app/work/plan.json --out /app/work/bottlenecks.json`, or `audit.py`/`schedule.py` ([METHOD.md](METHOD.md)).

## 3. Warn-First Audit
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Seven-category coverage and missing-quote checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
