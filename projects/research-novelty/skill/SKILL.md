---
name: bounded-novelty-assessment
description: Assess a research proposal's novelty and feasibility against supplied literature, deduplicating versions into a prior-art matrix, checking falsifiable hypotheses, and surfacing bounded decisions without overclaiming global novelty.
---

# Bounded Novelty Assessment: Evidence Before Claims

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract`, scope limits, cutoff date, and verbatim proposal — `output_contract` **always overrides** helper schemas.
2. Inspect raw inputs directly (zero schema setup — deduplicates versions/DOIs AND builds a **`prior_art_matrix_seed`** of methods, datasets, metrics, years, limitation & gap cues across all papers):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, write `assessment.md` (or contract-named file) to `/app/output/`, then finalize.
4. **Scope rule**: In bounded multi-source cases (e.g., 9 sources / 10 records), restrict claims to the supplied corpus — never claim global completeness, first-ever novelty, or completed experiments.

## 1. Decompose Proposal & Protocol
- Split each proposal claim into falsifiable fields: `object | goal | method | baseline | dataset | metric | falsification criterion`.
- Separate **prospective search/screening protocol** (planned queries, inclusion/exclusion, stopping rule) from **actual executed log** (real queries, dates, hits, keep/drop reasons).
- Distinguish **missing file**, **unreadable/blank PDF**, and **no match in corpus** — never equate "not found" with "unstudied globally".

## 2. Deduplicate Versions & Prior-Art Matrix
- Inspect every record; merge duplicate/preprint-vs-journal versions under canonical work ID (e.g., DOI) with keep/drop rationale.
- Build a prior-art matrix: `canonical_work | record_ids | access | method | dataset/setting | metric | limitation | overlap | locator + verbatim quote`.
- **Same-study rule**: `prior_in_scope` requires **ONE single canonical study** covering **all** core dimensions — never stitch two papers together.
- Grade novelty vs incrementalism on 5 axes: `method`, `data`, `scenario transfer`, `evaluation protocol`, `result correction`.
- **Conflict rule**: require **two independent canonical works**; align version, object, metric, and protocol before flagging disagreement.

## 3. Bounded Feasibility & Decision
Emit a conditional decision (`proceed_with_pilot`, `narrow_scope`, `reframe_baseline`, `insufficient_evidence`):
- Audit data, compute, setup, timeline, and budget constraints; label each `verified` (requires source quote), `assumption`, or `unknown`.
- Give explicit **go/no-go gates**, **failure triggers**, and **next minimum discriminating experiment** (never present planned pilots as completed).

## 4. Optional Helpers & Direct-Output Audit
Optional strict tools ([packet.md](references/packet.md)):
- `python /skills/weekly-skill/scripts/assemble.py packet.json --source-root <dir> --out /app/work`
- `python /skills/weekly-skill/scripts/publish.py /input/case.json /app/work/packet.json mapping.json --output /app/output`

Always finish with warn-first audit (exit `1` ONLY on provable contract errors; overclaim/DOI/hypothesis/baseline checks emit `warnings` exit `0`):
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
