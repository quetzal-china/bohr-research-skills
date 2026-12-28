---
name: nanopub-ledger
description: Decompose scientific papers, tables, and captions into atomic, verifiable assertions with minimal evidence, conditions, versions, and traceable IDs for offline nanopublication authoring and validation.
---

# Nanopub Ledger: Atomic Claims, Minimal Proof

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, native assertion/paragraph IDs, exact `output_contract` fields/types/enums, and requested format (JSON or offline RDF/N-Quads) — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize atomic assertions, provenance graphs/links, conflicts, and coverage checklist in `/app/output/`.

## 1. Atomic Decomposition & Provenance Rules
- Inventory each source ID, readable scope, title, authors, year, version (keep preprint vs conference vs journal separate; separate publication year, revision date, and observation window). Never guess missing DOIs.
- **One falsifiable predicate per row**: split compound sentences across objects, metrics, conditions, and groups. Inherit shared conditions explicitly; keep both endpoints, delta direction, and baseline on comparisons.
- Separate `observation`, `association`, `causation`, `prediction`, `negation`, and `not_reported`. "No significant difference" != "equal".
- Record `subject | predicate (normalized + verbatim verb) | object/value | polarity | conditions | modality | source_id | locator | shortest_verbatim_quote | confidence_rationale | pending_check`.
- **No spliced quotes**: never concatenate non-adjacent sentences into one excerpt. Keep direct evidence separate from multi-step inference (cite premise assertion IDs). Secondary quotes != independent experiments.
- **Conflicts stay side by side**: check sample, denominator, rounding, unit, and version first; never average away or hide contradictory claims.

## 2. Offline Export & Optional Helper
- If RDF nanopublications are requested, give each assertion its own named `assertion`, `head`, `provenance`, and `pubinfo` graphs (see [METHOD.md](METHOD.md)). Keep `pubinfo` describing the generator, not paper authors. Never publish externally.
- Optional decimal table-measurement emitter (stdlib-only): `python /skills/weekly-skill/emit.py packet.json /app/output/records`. Only use for verified numeric table measurements — never force prose claims into measurement format.

## 3. Warn-First Audit
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Domain checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
