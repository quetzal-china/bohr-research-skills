# Edge-Case Playbook — Library Classifier (R5 FINAL)

All checks in `scripts/audit_output.py` are **warn-first** per Lesson #13 (exit `0` on coverage/hash/duplicate warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Edge Case | Trap | Resolution |
|---|---|---|
| Same bytes, conflicting metadata | Two SHA-256-identical PDFs labeled with different years or authors in filenames/catalogs | Quarantine exact duplicate under `duplicates/<sha256[:16]>/` and record `conflicting_exact_alias_metadata:<field>` for human verification. |
| Same DOI/arXiv, different bytes | Preprint (`v1`) vs camera-ready / journal PDF | NEVER classify as `exact_duplicate`; retain both files and link via version relationship (`relation_to`). |
| Timestamp-based preferred guess | Marking newest `mtime` file as `preferred: true` | Only set `preferred: true` when uniquely specified by source text or work order; otherwise leave unset and flag `uncertainty`. |
| Filename collision across folders | Two distinct files both named `report.pdf` | Never overwrite; disambiguate deterministically with `--<short_hash>` suffix and record source path mapping. |
| Corrupted / encrypted / scanned PDF | Invalid `%PDF-` header, password lock, or zero text layer | Keep original bytes untouched; record exact anomaly (`corrupted_file`, `encrypted_pdf`, `scanned_no_text_layer`); do not crack or fabricate OCR. |
| Non-UTF-8 / mojibake filenames or notes | GB18030/GBK Chinese text decoded blindly as UTF-8 | Preserve raw bytes, decode with safe fallback, and flag `mojibake_encoding`. |
| Symlinks / permission errors / empty files | Following external symlinks or marking skipped files done | Do not follow symlinks; log `skipped_link`, `permission_denied`, or `empty_file` explicitly in `operations.jsonl` and `result.json`. |
