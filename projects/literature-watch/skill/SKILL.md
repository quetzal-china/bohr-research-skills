---
name: literature-watch
description: Incremental latest-literature tracking over scoped topics, time windows, and sources; diffs against prior snapshots to separate truly new works, delayed indexing, version revisions, corrections/retractions, and source gaps.
---

# Literature Watch: Separate Genuine New Science from Indexing Noise

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, `environment/resources.yaml` (if present), and existing subscription/snapshot state FIRST. Preserve `case_id` and every `output_contract` key, type, enum, and path — `output_contract` **always overrides** any helper schema.
2. Run the 1-command direct inspector before reading raw feeds manually (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then refine and overwrite cleanly. Unless explicitly authorized, NEVER send external notifications or schedule recurring jobs.

## 1. Source Provenance, Clocks & Window Discipline
- **Per-source ledger**: Record each source's query, field map, exclusions, pagination/cursor, fetch time, record count, snapshot hash, and access boundary (e.g., title/abstract-only). Keep extended queries outside the core subscription in a separate section.
- **Explicit comparison clock**: Use the task-specified clock (ingestion vs update vs observation time) for windowing `[start, end)` (left-closed, right-open), while preserving online-first, issue, and preprint dates with their **actual precision** — never fabricate timestamps when only a year is given.
- **Partial-failure cursor safety**: If a source times out, truncates, or errors, **never** label it `"no new papers"`. Hold that source's cursor at its last verified success, record the exact unverified backfill interval, and rely on stable IDs to deduplicate on replay. If no prior snapshot exists, establish an explicit baseline first.

## 2. Snapshot Diff & Change-Class Decision Tree
Compare incoming observations against the prior snapshot across DOI, source ID, normalized title, authors, venue, and version:
1. **Correction / Retraction / Expression of Concern (Highest Priority)**: Verify target work, notice scope, and notice date. Flag for human review without unilaterally declaring authors' findings true or false.
2. **Genuine New Observation**: First sighting inside `[start, end)` whose publication/registration date matches the current window (not an old backfilled record).
3. **Delayed Indexing / Backfill**: First sighting in this source, yet DOI/publication date predates the window — separate from genuinely new work!
4. **Meaningful Revision / Version Change**: Same DOI or verified publisher link with updated version/revision/venue (e.g., preprint `v1 -> v2` or preprint -> journal edition). Keep both citations linked; do not silently overwrite the prior version.
5. **Suspected Duplicate / Unverified Link**: Same authors + tweaked title or different DOIs across preprint/conference -> keep separate as `needs_review` until publisher/crossref evidence confirms identity.

## 3. Alert Budgeting, Replay & Verification
- Lead with the high-priority digest (corrections/retractions -> genuine new -> material revisions -> delayed backfill -> pending review), giving old-vs-new delta, why it matters, original locator/ID, and next action. Respect user alert budget, report how many duplicates/low-priority items were suppressed, and state omission risk. If paused, save drafts only; on resume, replay uncovered windows.
- Optional multi-window replay helper: `watch.py` ([METHOD.md](METHOD.md)) replays saved observations in arrival order. Always read raw source responses first and back-check at least one alerted hit, one suppressed item, and every failed source against raw lines.

## 4. Snapshot Diff & Warn-First Audit
Optional cross-snapshot delta & version-lineage tracker: `python /skills/weekly-skill/scripts/diff_watch.py /app/work/diff_spec.json --out /app/work/diff.json` (separates `newly_published`, `first_observed_backfill`, `preprint_to_published`, `retraction_or_erratum`, and `source_gaps`).
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
On exit code `1`, fix every item in `errors` and re-run until `0` (review `warnings` for unmentioned source errors, missing timestamps/IDs, or budget drift). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
