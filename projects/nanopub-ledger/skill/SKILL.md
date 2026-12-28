---
name: nanopub-ledger
description: Decompose scientific papers, tables, and captions into atomic, verifiable assertions with 3-graph Nanopublication validation (Assertion/Provenance/PublicationInfo), URI/DOI/ORCID checksum verification, and warn-first contract auditing.
---

# Nanopub Ledger: Atomic Claims, Minimal Proof

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, native assertion/paragraph IDs, exact `output_contract` fields/types/enums, and requested format (JSON or offline RDF/N-Quads) — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize atomic assertions, provenance graphs/links, conflicts, and coverage checklist in `/app/output/`.

## 1. Atomic Decomposition & Provenance Rules
- Inventory each source ID, readable scope, title, authors, year, version (keep preprint vs conference vs journal separate; separate publication year, revision date, and observation window). Never guess missing DOIs or ORCIDs.
- **One falsifiable predicate per row**: split compound sentences across objects, metrics, conditions, and groups. Inherit shared conditions explicitly; keep both endpoints, delta direction, and baseline on comparisons.
- Separate `observation`, `association`, `causation`, `prediction`, `negation`, and `not_reported`. "No significant difference" != "equal".
- Record `subject | predicate (normalized + verbatim verb) | object/value | polarity | conditions | modality | source_id | locator | shortest_verbatim_quote | confidence_rationale | pending_check`.
- **No spliced quotes**: never concatenate non-adjacent sentences into one excerpt. Keep direct evidence separate from multi-step inference (cite premise assertion IDs). Secondary quotes != independent experiments.
- **Conflicts stay side by side**: check sample, denominator, rounding, unit, and version first; never average away or hide contradictory claims.

## 2. 3-Graph Structural Validation & Optional Emitter
- If RDF nanopublications are requested, give each assertion its own named `head`, `assertion`, `provenance`, and `pubinfo` graphs (see [METHOD.md](METHOD.md)). Keep `pubinfo` describing the generator/creator + timestamp, not paper authors. Never publish externally.
- Validate 3-graph structure, URI/DOI syntax, **ORCID ISO-7064 Mod 11-2 checksums**, and premise-chain IDs on JSON or `.nq`/`.trig` exports:
  `python /skills/weekly-skill/scripts/validate_nanopub.py /app/output/result.json`
- Optional decimal table-measurement emitter (stdlib-only): `python /skills/weekly-skill/emit.py packet.json /app/output/records`. Only use for verified numeric table measurements.

## 3. Warn-First Audit
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input [--nquads /app/output/nanopubs.nq]`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). 3-graph/URI/DOI/ORCID checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
