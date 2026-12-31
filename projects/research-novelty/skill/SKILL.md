---
name: bounded-novelty-assessment
description: Assess a research proposal's novelty and feasibility against supplied literature, deduplicating versions into a prior-art matrix, steelmanning closest baselines, checking falsifiable hypotheses, and surfacing bounded decisions without overclaiming.
---

# Bounded Novelty Assessment: Evidence Before Claims

## 0. Fast-Path 4-Turn Execution Protocol (Anti-Timeout & Contract-First)
Finish cleanly in **4–6 turns** and write a schema-valid `/app/output/result.json` early so slow gateways never cause a 900s zero-score timeout.
1. **Turn 1 — Contract + One-Shot Corpus Digest (single batched shell call)**:
   - Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve exact `case_id`, `output_contract`, scope limits, cutoff date, and verbatim proposal — `output_contract` **always overrides** helper schemas.
   - Run the one-shot inspector + dedup clusterer + locator-anchored digest across ALL input text/JSON/PDF files (prevents reading 9–10 files over 10 slow turns):
     `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json --dump-digest /app/work/corpus_digest.md`
2. **Turn 2 — Reconcile Sources & Write Early Checkpoint**:
   - Read `/app/work/corpus_digest.md` and `inventory.json` (`dedup_clusters`, `summary`, `warnings`) to map total records vs unique canonical works immediately.
   - Save an honest, schema-valid checkpoint to `/app/output/result.json` containing `case_id` and every required `output_contract` key.
3. **Turn 3 — Steelman Verification & Full Evidence Synthesis**:
   - Open ONLY the 2–3 closest/conflicting source files for verbatim quote & page/section locator verification.
   - Finalize `/app/output/result.json` and `assessment.md` (or contract-named files) covering all rubric pillars below without overclaiming.
4. **Turn 4 — Warn-First Audit & Finalize**:
   - Run `python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`.
   - Fix every contract `error` (exit `1`) and resolve real `warnings` (overclaims, unverified DOIs, missing dedup accounting, missing protocol/search-log separation, missing locators/steelman/feasibility), then re-run to confirm `status == "pass"`.
- **Scope rule**: Restrict claims strictly to the supplied corpus and cutoff date — never claim global completeness, first-ever novelty, or completed experiments.

## 1. Decompose Proposal & Falsifiable Protocol
- Split each claim into falsifiable fields: `claim_id | object | goal | method | strongest_baseline | dataset/setting | metric | quantitative_falsification_threshold`.
- Separate **prospective search/screening protocol** (planned queries, inclusion/exclusion rules, priority/stopping rule) from **actual executed log** (real queries, dates, hit counts, per-record include/exclude rationale).
- Distinguish **missing file**, **unreadable/encrypted/blank PDF**, `metadata_only`, and **no match in corpus** — never equate "not found" with "unstudied globally".

## 2. Deduplicate Versions, Prior-Art Matrix & Steelman Stress Test
- Reconcile **total records vs unique canonical works** (e.g., `10 records -> 9 canonical works`): merge duplicate records, byte-identical copies, and preprint-vs-journal versions under one canonical work ID (DOI or normalized title) with explicit keep/drop rationale; never double-count one study.
- Build a locator-anchored **prior-art matrix**: `canonical_work | record_ids | access | method | baseline | dataset/setting | metric | limitation/negative_result | overlap | locator + verbatim quote`.
- **Same-study rule**: `prior_in_scope` requires **ONE single canonical study** covering **all** core dimensions — never stitch two papers together.
- **Steelman closest-prior-art test**: Name the single closest/strongest prior work verbatim (with locator + quote) and steelman the skeptical case that the proposal is incremental or already solved. Separate genuine methodological/theoretical delta from cosmetic reframing, benchmark swap, or weak-baseline comparison (verify matched compute/data/metric/split fairness).
- **5-axis novelty grading & flip condition**: Score each claim across `method`, `data`, `scenario transfer`, `evaluation protocol`, and `result correction` with bounded verdict (`prior_in_scope`, `partially_overlaps`, `unaddressed_in_corpus`, `insufficient_evidence`) and explicit **flip condition** (exact evidence that would overturn the verdict).
- **Conflict rule**: require **two independent canonical works**; align version, object, metric, and protocol before flagging disagreement.

## 3. Bounded Feasibility & Minimum Discriminating Pilot
Emit a conditional decision (`proceed_with_pilot`, `narrow_scope`, `reframe_baseline`, `insufficient_evidence`):
- Audit data, compute, setup, timeline, and budget constraints; label each `verified` (requires verbatim quote + locator), `assumption`, or `unknown`.
- Give explicit **go/no-go gates**, **quantitative disproof triggers**, and **next minimum discriminating experiment** against the steelmanned baseline (always mark as `proposed_pilot`, never completed).

## 4. Optional Helpers & Warn-First Audit
Optional strict tools ([packet.md](references/packet.md)): `assemble.py` and `publish.py`.
Always finish with **warn-first** audit (exit `1` ONLY on provable contract errors; overclaim/DOI/dedup/protocol/locator/steelman/hypothesis/baseline checks emit `warnings` exit `0`):
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
