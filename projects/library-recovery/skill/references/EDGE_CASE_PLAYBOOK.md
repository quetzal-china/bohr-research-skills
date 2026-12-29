# Library Recovery — Adversarial Edge-Case Playbook

| Adversarial Trap | Detection Cue (`verify_recovery.py`) | Required Handling |
| --- | --- | --- |
| **Silent filename / target-path collision** | `target_collisions` non-empty | Append deterministic source-path digest suffix or separate subfolder; never overwrite an existing distinct-byte target. |
| **Case-insensitive filesystem trap (`Report.pdf` vs `report.pdf`)** | `case_insensitive_collisions` non-empty | Ensure target paths remain unique under `.casefold()` so Windows/macOS handovers never clobber distinct files. |
| **Truncated or corrupted PDF** | `corrupted_pdfs` (missing `%PDF-` header or `%%EOF` trailer) | Preserve original bytes untouched, log explicit `corrupted_pdf` exception, and never fabricate metadata. |
| **Byte-identical vs metadata-conflicting duplicate** | `metadata_conflicting_duplicates` non-empty | Share archive object by SHA-256 only within one permission domain; keep conflicting metadata side-by-side for review. |
| **Incomplete rollback map** | `actions_missing_rollback_or_hash` warning | Record `before`, `after`, and `sha256` for every managed copy so `rollback`/`restore` can verify hashes before unlinking. |
