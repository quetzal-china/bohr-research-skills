# Edge-Case Playbook — Method Reproduction (R5 FINAL)

All checks in `scripts/audit_output.py` are **warn-first** (exit `0` on domain warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Edge Case | Trap | Resolution |
|---|---|---|
| Unseeded randomness | Stochastic split/init without fixed seed yields irreproducible delta | Flag missing seed/hyperparameters; record exact seed and software versions. |
| Hardcoded / missing paths & GPU assumptions | Absolute local paths or mandatory CUDA on CPU-only host | Document hardware/OS snapshot and missing-data/GPU blockers explicitly. |
| Direction-of-effect flip | Reported numeric matches magnitude but opposite sign (`-0.12` vs `+0.12`) | Check signed delta (`reproduced - target`) and direction agreement separately. |
| Blocked vs verified conflation | Marking `status: "verified"` despite missing dataset, dependency, or GPU | Separate `verified`, `partial`, and `blocked` honestly with exact blocker evidence. |
