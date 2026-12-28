# Edge-Case Playbook — Bounded Novelty Assessment (R5 FINAL)

All checks in `scripts/audit_output.py` are **warn-first** (exit `0` on overclaim/DOI/pillar warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Edge Case | Trap | Resolution |
|---|---|---|
| Global novelty overclaim | Writing *"nobody has ever studied X"* or *"globally first"* from a 9-paper packet | Bound every verdict strictly to the supplied corpus (`in_supplied_corpus`); explicitly note cutoff date and unexamined literature. |
| Two-paper stitching fallacy | Claiming `prior_in_scope` by combining method from Paper A with dataset from Paper B | `prior_in_scope` requires **one single canonical study** covering **all** core dimensions. Otherwise score as incremental/novel combination with overlap notes. |
| Incremental vs breakthrough inflation | Calling a hyperparameter tweak or dataset swap a *"paradigm shift"* | Score separately on 5 axes: `method`, `data`, `scenario transfer`, `evaluation protocol`, `result correction`. Steelman the closest prior art first. |
| Hidden overlap via synonym/negation | Prior paper uses different terminology (e.g., `"attention gating"` vs `"soft routing"`) or reports a **null/negative** result | Map synonyms before declaring a gap; never omit negative findings that falsify or narrow the proposal's premise. |
| Missing/unreadable PDF = unstudied | Treating `encrypted_pdf` or missing supplement as evidence of novelty | Separate `missing_file`, `unreadable`, and `no_match_in_corpus`; route unreadable closest-prior-art to `insufficient_evidence`. |
| Unfalsifiable proposal claim | *"Our model will improve efficiency"* with no baseline, metric, or failure threshold | Decompose into `object | goal | method | baseline | dataset | metric | falsification criterion`; propose one minimum discriminating pilot with go/no-go gates. |
