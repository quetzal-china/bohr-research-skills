# Feasibility Check: Adversarial Edge-Case Playbook

| Trap | Failure Pattern | Required Handling |
|---|---|---|
| **Missing quote = $0** | Treating an unpriced reagent/service as zero cost to stay under `budget_cap` | Keep `cost: null`, report `missing_quote`, compute *known* subtotal + explicit pending risk |
| **Lower-bound fallacy** | Sum of durations <= deadline, ignoring serial deps or exclusive instrument bookings | Run topological critical path (`bottleneck_analyzer.py`) and check `[start, end]` collisions |
| **Consumable net loss** | Multiplying `n * volume_per_run` with 0% loss/dead-volume/QC reserve | Check `n * per_sample * (1 + loss_rate) + qc_units <= stock` (or procure lead time <= start) |
| **Replicates != independent `n`** | Counting 3 technical reads per unit as 3 independent replicates for QC/power | Separate technical repeats from independent units; count QC runs once in budget & schedule |
| **Self-approved gate** | Marking IRB/biosafety/equipment booking "approved" when no approval record exists | Keep `approval_status: pending` with owner and latest confirmation deadline |
| **Half-rechecked revision** | Relaxing a failing parameter without re-checking cost, booking, controls, & safety | Re-verify ALL 7 categories after every minimal revision; give counter-example for rejected variants |
| **Mixed currency / billing unit** | Summing USD + RMB, or prorating a full-day minimum booking into 20 minutes | Normalize currency with cited rate (or keep separate) and apply actual minimum billing increment |

## Minimal Worked Example (Illustrative Only)
- Variant `v1`: 2 tasks on exclusive `rig` (`[0,3]` and `[2,6]`), critical path `7 > deadline 5`, task `B` has `cost: null` and `approval_status: pending`.
- Verdict: `feasible: false` with 2 `hard_blockers` (`deadline_exceeded`, `resource_booking_collision`) and 2 `mitigable_risks` (`missing_quote`, `approval_pending`).
- Required minimal revision: serialize `B` to `[3,7]`, request deadline extension to `>=7` (or shorten `B` to `<=2`), obtain quote + owner sign-off, then re-audit all 7 categories.
