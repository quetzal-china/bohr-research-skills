# Library Answers: Rubric, Decision Tables & Anti-Hallucination Checklist

## 1. Version & Metric Alignment Decision Table

| Scenario | Required Action | Forbidden Shortcut |
|---|---|---|
| Same metric value in two versions (e.g. MultiNLI `86.7` in v1 & v2) | List BOTH versions side-by-side (`version | split | baseline | absolute | delta | locator`) | Merging by numeric equality or picking `"final"` by filename |
| Same filename/DOI across two files with different SHA-256 | Keep both entries separate; inspect content diff & version lineage | Deduplicating by filename or DOI alone |
| Identical SHA-256 bytes at two paths | Reuse text extraction, preserve distinct paths & per-copy annotations | Dropping second path silently |
| Restricted/unauthorized file in manifest | Exclude content & path; report only contract-permitted scope code | Mentioning restricted filename/snippets or bypassing via alias |
| Scanned/image-only or unreadable PDF | Mark as `unreadable`/`ocr_needed` (excluded from searched count) | Reporting `"not found in corpus"` as if searched |
| Text vs table conflict inside the same version | Report both locators & values, state which anchors the answer and what remains unresolved | Resolving silently by majority vote |

## 2. 10-Point Anti-Hallucination Checklist
1. `case_id` and all `output_contract` keys/types/enums verified against `/input/case.json`.
2. Strict JSON (`allow_nan=False`), zero unresolved placeholders (`TODO`/`TBD`/`FIXME`).
3. Every key claim carries `(file, version, page/paragraph/table/cell, short verbatim quote, sha256)`.
4. Every numeric readout preserves method, metric, unit, split, baseline, and sign (`-`/`\u2212`).
5. Derived calculations list explicit operands, source locators, and formula.
6. Counter-evidence actively searched for every strong claim.
7. Cross-document comparisons aligned on dataset version, split, and evaluation protocol (unaligned values kept side-by-side).
8. ACL/permission boundaries checked before reading and before quoting.
9. Verbatim source facts, bounded inferences, and missing-evidence gaps explicitly separated.
10. For recovery/migration/indexing workorders, hashes, openability, and search visibility verified on actual output files.

## 3. Minimal CLI Recipes
```sh
# 1. Zero-schema direct inventory (hashes, exact duplicates, version cues, ACL manifests, scanned PDFs)
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json

# 2. Optional multi-file literal anchor checker (see METHOD.md)
python /skills/weekly-skill/cite.py /app/work/order.json /app/output/cite_audit

# 3. Direct-output contract & provenance audit (exit 1 on contract errors -> 1-turn self-repair)
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
