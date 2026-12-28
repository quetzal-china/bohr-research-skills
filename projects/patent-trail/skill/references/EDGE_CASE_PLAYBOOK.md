# Edge-Case Playbook — Patent Trail (R5 FINAL)

All checks in `scripts/audit_output.py` are **warn-first** (exit `0` on domain warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Edge Case | Trap | Resolution |
|---|---|---|
| Post-filing prior-art leakage | Citing documents published **after** earliest priority/filing date | Anchor every prior-art citation against the earliest priority/filing cutoff date. |
| CPC/IPC blind spot | Missing related subclasses using different keywords | Record searched CPC/IPC codes alongside free-text queries and synonym gaps. |
| Independent vs dependent claims | Treating optional dependent-claim features as required to anticipate Claim 1 | Map elements strictly against each independent claim first, then dependent claims. |
| NPL vs patent mixing | Conflating DOI/arXiv/PMID non-patent literature with patent publications | Separate `patent` and `npl` sections and keep identifier types distinct. |
