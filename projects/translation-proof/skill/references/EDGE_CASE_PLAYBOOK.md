# Edge-Case Playbook — Translation Proof (R5 FINAL)

All checks in `scripts/audit_output.py` are **warn-first** (exit `0` on domain/fidelity warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Edge Case | Trap | Resolution |
|---|---|---|
| Dropped negative / inequality flip | `-0.42` → `0.42`, `< 0.05` → `> 0.05` | Verify sign, inequality direction, decimal precision, and units verbatim against source segment. |
| Terminology drift / polysemy | Same technical term translated inconsistently or wrong domain sense | Lock a glossary per document sense; preserve uppercase acronyms and proper nouns on first use. |
| Cross-column / cross-page stitching | Sentence split across PDF columns or pages truncated/merged wrongly | Stitch broken spans before translating; preserve original locator anchor. |
| Hedging / overclaim shift | *"suggested"* / *"not significant"* rendered as *"proved"* / *"equal"* | Preserve epistemic modality (`may`, `associated`, `not significant != equal`). |
| Code / formula / citation drift | Altering inline code, LaTeX, denominator, or `[1]` citation anchor | Keep code, formulas, denominators, and citation keys byte-faithful. |
