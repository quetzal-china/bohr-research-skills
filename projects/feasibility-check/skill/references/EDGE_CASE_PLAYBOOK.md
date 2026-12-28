# Edge-Case Playbook — Feasibility Check (R5 FINAL)

All checks in `scripts/audit_output.py` are **warn-first** (exit `0` on domain warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Edge Case | Trap | Resolution |
|---|---|---|
| Hard blocker vs mitigable risk | Treating IRB/biosafety/license denial or impossible physics as a minor delay | Separate **hard blockers** (no-go until resolved) from **mitigable risks** (cost/time/schedule trade-off). |
| Consumable / budget omission | Estimating reagent or compute cost without lead times, waste factor, or overhead | Itemize consumables, equipment, lead times, and budget tiers (100% / 85% / 70%). |
| Optimistic timeline / critical path | Summing tasks without serial dependencies, approvals, or buffer | Map critical-path bottlenecks and approval lead times explicitly. |
| Missing fallback / exit criteria | Giving no contingency if primary assay, dataset, or vendor fails | Pair every top bottleneck with a concrete fallback option and measurable go/no-go trigger. |
