# Edge-Case Playbook — Experiment Anomaly (R5 FINAL)

All checks in `scripts/audit_output.py` are **warn-first** (exit `0` on domain warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Edge Case | Trap | Resolution |
|---|---|---|
| 6-way root-cause confusion | Blaming biology when cause is saturation, unit jump, blank failure, drift, software bug, or true outlier | Score all 6 hypotheses side by side with supporting and **excluding/falsifying** evidence. |
| Saturation / clipping rail | Repeated flat values at detector min/max ceiling | Inspect raw distribution tails before running parametric stats or dropping points. |
| Control / blank failure | High signal in negative control or zero signal in positive control | Gate experimental readouts on control validity first; mark affected runs suspect. |
| Unit-jump / order-of-magnitude shift | `>=50x` or `<=0.02x` jump from `mg` vs `ug` or `mL` vs `uL` | Verify exact magnitude, affected subset/batch, and unit metadata before re-scaling. |
| Unfalsifiable follow-up | Suggesting vague *"re-run experiment"* | Specify one discriminating check with expected outcome under each competing hypothesis. |
