---
name: source-scoped-claim-graph
description: Build evidence-scoped, multi-paper scientific knowledge graphs with canonical entity resolution, compound (source_id, paragraph_id) citations, polarity/condition/conflict attributes, and executed multi-hop queries.
---

# Source-Scoped Claim Graph: Queryable Evidence Across Papers

## 0. Contract-First Rule (Highest Priority)
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). **Use the exact node/edge/query schema, field names, `case_id`, types, and enums required by `/input/case.json`'s `output_contract`** — never replace them with `graph.py`'s or any helper's custom field names.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then enrich canonical alignment, conflict flags, and executed queries in `/app/output/`.

## 1. Strict Source Separation (Two Independent Papers)
- Bucket every file by true paper identity (`corpus-manifest.json`, `primary-material.json`, `secondary-material.json`, `material.json`, `*.xml`). Record DOI, title, authors, license, and SHA-256 **per source**.
- **Ownership rule**: Top-level `doi`/`title`/`authors` in an aggregate index typically belong to **paper 1 only** — NEVER copy them onto paper 2.
- **Compound anchor key**: always cite `(source_id, paragraph_id)` + concise verbatim quote. Identical `paragraph_id` values recur across papers — never join by `paragraph_id` alone.
- Same paper in JSON/MD/XML = **one source** (format variants are NOT replication). JATS `paragraph_id` is **NOT a PDF page number**.
- Cross-check linearized inline formulas/subscripts against `secondary-publisher.xml` (or supplied XML). Flag missing pixels, supplements, or raw data explicitly.

## 2. Canonical Entity Resolution & Qualified Relations
- **Canonical entities**: assign local source-scoped IDs (`<source_id>.<slug>`), explicit `type`, verbatim surface form, canonical name, alias/expansion list, and `(source_id, paragraph_id, quote)` span(s). Never invent background concepts absent from the papers.
- **Explicit alignment table (bridge vs `do_not_merge`)**: merge/bridge two local nodes **ONLY** on matching explicit definitions/expansions + quotes from both papers (list merge basis). Homonyms, shared acronyms, different samples, runs, or date snapshots stay **separate / `unresolved`**. Never propagate paper-specific metrics or samples across a generic bridge.
- **Directed, qualified edges**: for every relation capture `subject -> predicate -> object`, direction, **epistemic role** (`direct_finding`, `explicitly_excluded`, `cited_prior_work`, `author_hypothesis`, `insufficient_evidence`), `polarity` (`positive`/`negative`/`neutral`/`conflict`), `uncertainty`, and **binding conditions** (dataset, split, metric direction, value, unit, baseline, adjacent qualifiers).
  - Co-occurrence != support; secondary quote != independent replication.
  - **Conflict coexistence**: when two claims disagree or have opposing polarity, keep **both** edges with an explicit `conflict` flag and condition diff — never average away or silently drop one side.
- **Integrity**: aim for zero dangling endpoints and zero orphan unanchored claims; preserve existing IDs on incremental updates.

## 3. Execute >= 3 Real Queries
Run the task's questions (at least 3 substantive queries: e.g., shared-concept cross-paper comparison, result-to-sample evidence trace, and inverse/unestablished check). Log query text, filter/expression, hit count, node/edge IDs, distinct `source_id` locators, conditions, short answer, and gaps/counter-examples. Multi-hop paths must stay on the same local instance (or cross only a verified bridge). Zero hits = `not_established` in graph, NOT false in reality.

## 4. Optional Helper & Warn-First Audit
Optional helpers: `python /skills/weekly-skill/graph.py tiny.json annotations.json /app/work/graph-out.json` ([METHOD.md](METHOD.md)) and advisory `python /skills/weekly-skill/scripts/verify_graph.py /app/output/result.json --out /app/work/graph_diag.json` (dangling/duplicate/conflict/cycle/isolation diagnostics, exit `0`).
Before finishing, run:
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Dangling-endpoint, quote-match, conflict-flag, and query-count checks report as **warnings (exit `0`)** so valid alternate schemas are never blocked — review warnings carefully and fix real errors. See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
