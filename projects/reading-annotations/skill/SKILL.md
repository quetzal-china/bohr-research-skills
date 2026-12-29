---
name: reading-annotations
description: Organize literature annotations, raw files, aliases, and administrative version notes into traceable, searchable notes and indexes with hashes, recovery logs, and strict contract compliance.
---

# Reading Annotations: Traceable Notes & Versioned Library

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` keys/types/enums, and any task-mandated filenames/recovery actions — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize notes, search/index results, and recovery logs into `/app/output/`.

## 1. Inventory, Aliases & Version Discipline
- **Organizer scope rule**: Real multi-document libraries (e.g., 9 docs) include real files, aliases, administrative version notes, metadata, searches/questions, and recovery/index ops. Do **not** invent missing original PDFs, private Zotero accounts, or publisher revisions.
- **Exact identity**: hash every actual file (SHA-256) and inspect real contents — never trust filenames or stale folder labels alone. Separate:
  - exact byte duplicates (same SHA-256)
  - version revisions / administrative notes vs distinct papers
  - aliases / renamed copies (record canonical link + alias basis)
  - unreadable, encrypted, or missing-text-layer files (do NOT mark completed).
- **Zero destructive moves without backup/log**: log every recovery/rename/index action with `before`, `after`, `reason`, `sha256`, and rollback hint.

## 2. Annotation -> Structured Note -> Searchable Index
- Preserve annotation anchor faithfully: `file`, `page/section/para`, `type` (highlight, underline, margin note, handwritten), `color/label` meaning, `verbatim quote`, and `version/hash`.
- Never merge two annotations solely because they share a keyword; require explicit semantic/evidence basis and keep source version intact.
- For retrieval/Q&A tasks: answer real queries using actual indexed items, returning matched `id`, `locator`, `quote`, `version`, and explicit gaps (no fabricated hits when recall is empty).

## 3. Optional Helper & Direct-Output Audit
Optional ledger/column tool: `python /skills/weekly-skill/scripts/ledger.py --help` (see [METHOD.md](METHOD.md)).
Before finishing, run:
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Review `warnings` (exit `0`) for quote-to-page/span mismatches and duplicate-note clusters. See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
