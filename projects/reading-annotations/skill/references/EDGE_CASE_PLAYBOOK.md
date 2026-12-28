# Edge-Case Playbook — Reading Annotations (R5 FINAL)

All checks in `scripts/audit_output.py` are **warn-first** (exit `0` on domain warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Edge Case | Trap | Resolution |
|---|---|---|
| Alias / renamed copy | Same paper appears under `draft_final.pdf` and `Smith2022.pdf` | Hash every file (`sha256`). If bytes match, link canonical ID + alias basis; if bytes differ, treat as distinct versions (never overwrite). |
| Administrative note vs paper | `README_v2.txt` or `review_notes.md` mixed with real PDFs | Classify explicitly as administrative/version note with its target paper ID; never count as a separate primary study. |
| Unreadable / scanned PDF | Encrypted PDF or image-only scan without text layer | Record `unreadable` / `no_text_layer` status; never fabricate highlights or mark annotation extraction completed. |
| Keyword-only false merge | Two annotations both mention `"baseline"` across different sections/versions | Do NOT merge notes solely on keyword overlap; require shared semantic anchor + version/page provenance. |
| Color/highlight ambiguity | PDF highlight color has unstated meaning | Preserve raw color + annotation type (`highlight`, `underline`, `margin_note`, `handwritten`); document color legend only if given in source. |
| Empty-recall retrieval query | Query matches no indexed note | Return empty match list + explicit evidence gap; never invent plausible-sounding hits or quotes. |
| Destructive re-organization | Renaming/moving files without rollback record | Log `before`, `after`, `reason`, `sha256`, and rollback command before modifying any authorized writable copy. |
