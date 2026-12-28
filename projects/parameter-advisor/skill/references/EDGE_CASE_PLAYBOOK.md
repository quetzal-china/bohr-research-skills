# Parameter Advisor — Adversarial Edge-Case Playbook

| Adversarial Trap | Detection Cue (`pareto_sensitivity.py`) | Required Handling |
| --- | --- | --- |
| **Out-of-domain extrapolation presented as verified** | `extrapolation_or_provisional_candidates` | Flag any parameter outside `observed_domain` as `provisional` / extrapolated and require a low-cost validation run before adoption. |
| **Hard constraint vs soft objective conflation** | `constraints` (feasibility gate) vs `soft_constraints` (`soft_penalties`) | Reject candidates violating hard safety/budget limits; keep soft-target misses feasible with explicit trade-off disclosure. |
| **Razor-thin safety margins (`<10%`)** | `tight_safety_margins (<10%)` | Evaluate conservative uncertainty endpoints (`_low`/`_high`) and warn when measurement noise could push a candidate infeasible. |
| **Budget-tier sensitivity blind spot** | `budget_sensitivity` (`100%`/`85%`/`70%` tiers) | Report whether tighter budgets flip the recommended Pareto point and quantify the exact response trade-off in native units. |
| **Unit or 50x order-of-magnitude mismatch** | `unit_or_oom_alerts` (`mixed_units` or `>=50x`/`<=0.02x` jump) | Reconcile parameter and cost units (e.g., `mL` vs `L`, `s` vs `min`, `mM` vs `M`) before ranking candidates. |
