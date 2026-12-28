# Formula Reading — R5 Final Edge-Case Playbook

| # | Trap | Symptom / Risk | Deterministic Guard |
|---|---|---|---|
| 1 | **Sign / factor-of-2 / `2π` error** | Dropped minus sign, missing `1/2`, or `ω` vs `f` (`2π`) confusion | Re-derive via `verify_formula.py` (`sign_flip_trap`, `factor_of_2_trap`, `factor_of_pi_or_2pi_trap`) |
| 2 | **Dimensional inhomogeneity** | Adding incompatible SI dimensions across terms or RHS vs LHS | Check base dimensions `[M, L, T, Θ, I, N, J]` and `nondim_groups` |
| 3 | **Limiting-case failure** | Formula diverges or yields wrong sign at `x→0`, `x→∞`, or symmetric limit | Evaluate symbolic/numeric boundary limits before trusting extraction |
| 4 | **Symbol redefinition** | Same letter (e.g. `α`, `k`) used for two quantities across equations | Track per-section symbol table (`symbol_redefinitions`) |
| 5 | **Missing BC / IC** | PDE/ODE solution quoted without boundary or initial conditions | Record `bc_ic_warnings` and mark solution under-specified if absent |
