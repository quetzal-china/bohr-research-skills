---
name: citation-evidence-review
description: Audit manuscript citations and factual claims with bidirectional in-text/bibliography closure, 4-way author/year/DOI/overclaim fidelity scanning, reproducible source anchors, and warn-first contract auditing.
---

# Citation Evidence Review: Claim-by-Claim, Anchor-by-Anchor

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and material files. Preserve `case_id` verbatim and every `output_contract` key, type, enum, filename, and category requirement — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs & run bidirectional citation closure + 4-way fidelity preflight in 1 shot:
   - `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
   - `python /skills/weekly-skill/scripts/check_citations.py --manuscript <draft.md> [--bibliography <refs.bib>] --sources /input --out /app/work/closure.json`
3. Work in `/app/work`. Save an editable report and contract-valid `/app/output/result.json` early, then refine with verified source anchors in `/app/output/`.

## 1. Versioned Source Inventory & Compound Claim Splitting
- Inventory every source by version and access level: `full_paper`, `supplement`, `abstract_only`, `metadata_only`, or `unavailable`. Never turn an unreadable source into a negative semantic verdict.
- Cover all requested facets (facts, citation support, methods, statistics, reasoning, declarations), marking each `checked`, `pending`, or `unexamined`. Preserve PDF page identity; inspect rendered pages when symbols, footnotes, or layout affect meaning.
- **Bidirectional closure & 4-way fidelity**: flag orphan in-text citations, uncited bibliography entries, duplicate entries, and mismatches in **author surname, publication year, DOI, and claim-strength/overclaim** (`proves`/`always`/`causes` cited onto observational/hedged sources).
- **Split compound claims** into individually verifiable parts. Pair each claim verbatim with the best actual source passage and version, comparing `population/material`, `endpoint`, `comparator`, `direction`, `magnitude & units`, `conditions/period`, `uncertainty`, and `design`. Check surrounding qualifiers!
- Verdict taxonomy: `direct_support`, `partial_support` (name surviving subclaim + needed evidence), `no_support` / `mismatch`, or `unresolved_access_or_ambiguity`. Compare like with like before flagging conflicts.

## 2. Actionable Issue Ledger
For each finding give: `ID | category | manuscript sentence/cell | exact location | source excerpt/location/version | verdict | reasoning | severity | concrete revision or evidence request`.
- Type: `error` (demonstrable mismatch), `evidence_gap` (unresolved), or `format/recommendation`. Severity reflects impact on conclusions/reproducibility (cosmetic = low). Keep defensible claims including null findings.
- For author responses, map each comment ID/subrequest to issue IDs; claim a change "completed" ONLY when located in the specified revised version.

## 3. Optional Anchor Resolver & Warn-First Audit
Optional exact-span resolver: `python /skills/weekly-skill/scripts/resolve_anchors.py --help` (see [anchor-verification.md](anchor-verification.md)).
Before finishing, run:
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input [--manuscript <draft.md>]`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Closure/fidelity/DOI signals emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
