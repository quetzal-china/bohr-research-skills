---
name: source-scoped-claim-graph
description: Build evidence-scoped, multi-paper scientific knowledge graphs with canonical entity resolution, compound (source_id, paragraph_id) citations, polarity/condition attributes, graph integrity checks, and executed multi-hop queries.
---

# Source-Scoped Claim Graph: Queryable Evidence Across Papers

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id` and exact `output_contract` keys, types, enums, and paths — it **always overrides** `graph.py`'s internal schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then write the full editable graph/queries into `/app/output/`.

## 1. Strict Source Separation
- Bucket every file by true paper identity (`corpus-manifest.json`, `primary-material.json`, `secondary-material.json`, `material.json`, `*.xml`). Verify DOI, title, authors, license, and hashes **per source**.
- **Ownership rule**: Top-level `doi`/`title`/`authors` in aggregate JSON typically belong to **paper 1 only** — NEVER copy them onto paper 2.
- **Compound anchor key**: always cite `(source_id, paragraph_id)` + verbatim short quote. Identical `paragraph_id` values recur across papers — never join by `paragraph_id` alone.
- Same paper in JSON/MD/XML = **one source** (not replication). JATS `paragraph_id` is **NOT a PDF page number**.
- Cross-check linearized inline formulas/subscripts against `secondary-publisher.xml` (or supplied XML). Flag missing pixels/supplements explicitly.

## 2. Typed Graph & Cross-Paper Alignment
- **Entities**: local IDs (`<source_id>.<slug>`), explicit `type`, verbatim surface form, canonical name, alias basis, and `(source_id, paragraph_id, quote)`. No unattested background concepts.
- **Directed, qualified edges**: `subject -> predicate -> object`, direction, epistemic role (`direct_finding`, `explicitly_excluded`, `cited_prior_work`, `author_hypothesis`, `insufficient_evidence`), `polarity`, `uncertainty`, and conditions (dataset, split, metric direction, value, unit, baseline, adjacent qualifiers).
  - Co-occurrence != support; secondary quote != replication.
  - Keep contradictions side by side with an explicit `conflict` flag — never vote-average away disagreements.
- **Alignment**: bridge nodes **only** on explicit matching definitions + quotes from both papers. Homonyms/similar terms stay `unresolved`/`do_not_merge`. **Never propagate paper-specific samples, runs, or numeric results across a generic bridge.**
- **Integrity**: zero dangling edge endpoints, zero orphan unanchored claims, no silent self-contradictions without `conflict` flag; keep existing IDs on incremental updates.

## 3. Execute >= 3 Real Queries
Run task queries (at least 3 substantive ones: shared concept comparison, result-to-sample trace, and inverse/unestablished check).
- Log query text, filter, hit count, node/edge IDs, distinct `source_id` locators, conditions, short answer, and gaps/counter-examples.
- Multi-hop paths must follow the **same local instance** (or an explicit verified bridge). Zero hits = `not_established` in graph, not false in reality.

## 4. Audit & 1-Turn Self-Repair
Optional helper: `python /skills/weekly-skill/graph.py tiny.json annotations.json /app/work/graph-out.json` ([METHOD.md](METHOD.md)).
Before finishing, run:
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
On exit code `1`, fix dangling edges, quote mismatches, placeholders, or contract drift and re-run until `0`. See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
