# Literature Watch: Rubric, Change-Class Table & Anti-Noise Checklist

## 1. Change-Class Decision Table

| Observation Pattern | Correct Classification | Required Provenance |
|---|---|---|
| Retraction / corrigendum / erratum / expression of concern targeting a tracked work | **Priority Risk Alert** (top of digest) | Target work ID/DOI, notice scope, notice date, human-review flag |
| First sighting inside `[start, end)` AND publication/registration date inside window | **Genuine New Work** | Source ID, DOI, observed clock + publication date precision |
| First sighting inside `[start, end)` BUT DOI/publication date predates window | **Delayed Indexing / Backfill** | Observed timestamp vs original registration/publication date |
| Same DOI or verified publisher relation with new version (`v1 -> v2`, preprint -> journal) | **Material Revision / Version Update** | Old vs new fields/version delta; preserve both citations |
| Same authors + slightly altered title, different DOI, no publisher link | **Pending Identity Review** | Both records kept separate; do NOT silently merge |
| Source timeout / HTTP 429/503 / truncated pagination | **Incomplete Source / Cursor Hold** | Last successful cursor, unverified backfill range — NEVER `"0 new papers"` |

## 2. 10-Point Verification Checklist
1. `case_id` and all `output_contract` keys/types/enums match `/input/case.json`.
2. Strict JSON (`allow_nan=False`), zero unresolved placeholders.
3. Explicit comparison clock (ingestion / update / observation) separated from publication date precision (never invent seconds for year-only dates).
4. Adjacent half-open time windows `[start, end)` with explicit timezone.
5. Failed/truncated sources separated from genuine empty results, with cursor held at last verified checkpoint.
6. Missing prior snapshot handled by establishing an explicit baseline before computing deltas.
7. Corrections/retractions surfaced first without judging scientific truth on authors' behalf.
8. Alert budget respected; suppressed duplicates/low-priority counts and omission risk disclosed.
9. At least one alerted hit, one suppressed item, and every failed source back-checked to raw input lines.
10. No external messages sent or cron/scheduled tasks created unless explicitly authorized.

## 3. Minimal CLI Recipes
```sh
# 1. Direct snapshot/feed/failure inspection
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json

# 2. Optional multi-window offline replay helper (see METHOD.md)
python /skills/weekly-skill/watch.py /app/work/stream.json /app/output/watch_audit

# 3. Direct-output contract & watch audit (exit 1 on contract errors -> 1-turn self-repair)
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
