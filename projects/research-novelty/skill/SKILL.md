---
name: bounded-novelty-assessment
description: Assess a research proposal's novelty and feasibility against supplied literature, deduplicating versions into a prior-art matrix, steelmanning closest baselines, checking falsifiable hypotheses, and surfacing bounded decisions without overclaiming.
---

# Bounded Novelty Assessment: Evidence Before Claims

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract`, scope limits, cutoff date, and verbatim proposal — `output_contract` **always overrides** helper schemas.
2. Inspect raw inputs directly (zero schema setup — reads text/JSON/PDFs, deduplicates versions/DOIs, builds `prior_art_matrix_seed` of methods, baselines, datasets, metrics, years, limitation & gap cues):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, write `assessment.md` (or contract-named file) to `/app/output/`, then finalize.
4. **Scope rule**: Restrict claims strictly to the supplied corpus and cutoff date — never claim global completeness, first-ever novelty, or completed experiments.

## 1. Decompose Proposal & Falsifiable Protocol
- Split each claim into falsifiable fields: `claim_id | object | goal | method | strongest_baseline | dataset/setting | metric | quantitative_falsification_threshold`.
- Separate **prospective search protocol** (planned queries, inclusion/exclusion, stopping rule) from **actual executed log** (real queries, dates, hits, keep/drop reasons).
- Distinguish **missing file**, **unreadable/blank PDF**, and **no match in corpus** — never equate "not found" with "unstudied globally".

## 2. Deduplicate Versions, Prior-Art Matrix & Steelman Stress Test
- Merge duplicate/preprint-vs-journal versions under canonical work ID (e.g., DOI) with keep/drop rationale; never double-count one study.
- Build a prior-art matrix: `canonical_work | record_ids | access | method | baseline | dataset/setting | metric | limitation | overlap | locator + verbatim quote`.
- **Same-study rule**: `prior_in_scope` requires **ONE single canonical study** covering **all** core dimensions — never stitch two papers together.
- **Steelman closest-prior-art test**: Identify the single closest/strongest prior work and steelman the skeptical case that the proposal is incremental or already solved. Separate genuine methodological/theoretical delta from cosmetic reframing, benchmark swap, or weak-baseline comparison (verify matched compute/data/metric/split fairness).
- **Rubric-anchored grading**: Score each claim across 5 axes (`method`, `data`, `scenario transfer`, `evaluation protocol`, `result correction`) with bounded verdict (`prior_in_scope`, `partially_overlaps`, `unaddressed_in_corpus`, `insufficient_evidence`) and explicit **flip condition**.
- **Conflict rule**: require **two independent canonical works**; align version, object, metric, and protocol before flagging disagreement.

## 3. Bounded Feasibility & Minimum Discriminating Pilot
Emit a conditional decision (`proceed_with_pilot`, `narrow_scope`, `reframe_baseline`, `insufficient_evidence`):
- Audit data, compute, setup, timeline, and budget constraints; label each `verified` (requires quote), `assumption`, or `unknown`.
- Give explicit **go/no-go gates**, **quantitative disproof triggers**, and **next minimum discriminating experiment** against the steelmanned baseline (never present planned pilots as completed).

## 4. Optional Helpers & Warn-First Audit
Optional strict tools ([packet.md](references/packet.md)): `assemble.py` and `publish.py`.
Always finish with **warn-first** audit (exit `1` ONLY on provable contract errors; overclaim/DOI/steelman/hypothesis/baseline checks emit `warnings` exit `0`):
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
