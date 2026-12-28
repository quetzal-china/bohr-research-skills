# Edge-Case Playbook — Methods Review (R5 FINAL)

All checks in `scripts/audit_output.py` are **warn-first** (exit `0` on domain/facet warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Edge Case | Trap | Resolution |
|---|---|---|
| Pseudoreplication vs valid hierarchy | Technical replicates or repeated measures treated as independent `n`; or conversely flagging a properly specified mixed model | Trace `assignment -> observation -> analysis row` and inspect `df` + random-effect/cluster covariance before claiming mismatch. |
| Data leakage / peeking | Scaling, imputation, feature selection, or outlier removal before train/test split; stopping early after checking `p` | Flag exact step ordering and severity (critical if invalidates primary conclusion); recommend nested/entity-grouped CV or pre-specified stopping rule. |
| Multiplicity / p-hacking | Selective subgroup reporting or 3+ pairwise tests without family-wise/FDR control | Name the testing family, count tests, and require BH-FDR/Holm/Tukey/Games-Howell adjustment alongside raw `p`. |
| Underpowered null interpretation | `n=6`, `p=0.18` interpreted as *"no effect / equivalent"* | State that non-rejection is not equivalence; request power/MDE calculation and report CI width relative to practical threshold. |
| Internal vs external validity conflation | Rejecting a clean lab study solely for narrow population without separating construct/internal flaws from generalizability | Grade severity strictly by impact on core conclusion: `major` (design/leakage/wrong unit), `moderate` (missing sensitivity/CI), `minor` (reporting clarity). |
| Unreported method != absent | Assuming randomization/blinding was omitted because it is unmentioned in an abstract | Mark as `evidence_gap` / confirmation request rather than `verified_error` when full text/protocol is unavailable. |
