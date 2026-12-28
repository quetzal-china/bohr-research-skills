---
name: patent-trail
description: Search and trace patents and technical literature with normalized publication/application/grant numbers, observed family links, source-located claim versions, explicit unknown legal status, and authorization boundaries.
---

# Patent Trail: Verifiable Numbers, Bounded Claims

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` fields/types/enums, and authorized data scope — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize normalized patent records, topic/literature hits, claim-version anchors, and explicit gaps in `/app/output/`.

## 1. Identifier, Family & Legal-Status Discipline
- **Normalize & separate patent numbers**: never mix `application`, `publication`, `grant`, and `priority` numbers (or jurisdiction/kind codes like `US`, `WO`, `EP`, `CN`, `A1`, `B2`). Keep verbatim raw string alongside normalized form.
- **Organizer scope rule (finite corpus)**: distinguish supplied original facsimiles (e.g., USPTO PDFs) from secondary records and scientific comparison papers. Retain merged/garbled OCR boundaries (e.g., `WO` merged OCR) honestly instead of guessing characters.
- **Observed links != exhaustive family**: document shared priority/citation links actually observed; never declare an exhaustive simple/extended patent family or equal claim scope across jurisdictions without official registry proof.
- **Legal status honesty**: when current official registry status is unavailable, explicitly report `unknown` (with source snapshot date) — never infer "active/valid/expired" from old reprints or static snapshots.

## 2. Dual-Track Retrieval & Authorization Boundaries
- Separate **number/entity lookup** (publication/application/priority/assignee) from **topic/literature search** (keywords + IPC/CPC + citations). Keep patent disclosures distinct from peer-reviewed scientific papers.
- Never claim infringement, freedom-to-operate (FTO), or patentability legal opinions. Never bypass paywalls, scrape login-gated commercial databases, or expose restricted full text. Tag each source's access/license tier (`authorized_open`, `provided_corpus`, `restricted_unavailable`).

## 3. Optional Helper & Warn-First Audit
Optional trail checker: `python /skills/weekly-skill/trail.py --help` (see [METHOD.md](METHOD.md)).
Before finishing, run:
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Domain checks (post-filing prior-art date leakage vs priority cutoff, identifier-type separation, independent/dependent claim hierarchy, NPL-vs-patent track separation, FTO/legal-status overclaims, OCR gaps) emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
