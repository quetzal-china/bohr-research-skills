# Design Trial: Adversarial Edge-Case Playbook

| Trap | Failure Pattern | Required Handling |
|---|---|---|
| **Unfalsifiable goal** | "Explore whether method X works well" with no endpoint/threshold | Rewrite with endpoint, unit, min meaningful effect, inconclusive band, and stopping rule |
| **Carryover / order bias** | Sequential/crossover runs without washout, cache clearing, or randomization | Flag `carryover_risk` unless `washout`/`cache_reset` and `randomized: true` are specified |
| **Batch confounding** | Running all control samples in batch 1 and all treatments in batch 2 | Flag `batch_confounding`; balance/block treatments across batches/days/operators |
| **Endpoint switching** | Reporting a secondary metric as primary success after missing primary threshold | Separate `primary_endpoint` from `secondary_endpoints` explicitly before execution |
| **Underpowered `n=1` cell** | Factorial design with `replicates_per_cell == 1` claiming variance estimates | Flag `no_replication_within_cell`; run pilot variance check or report pure-error limitation |
| **No negative/positive control** | Comparing treatment only against literature numbers instead of live baseline | Map each control to the exact alternative explanation it rules out & failure action |
| **Planned written as observed** | Describing proposed pilot steps as already executed results | Keep explicit `status: planned` and never fabricate future outcomes or p-values |

## Minimal Worked Example (Illustrative Only)
- 2×3 factorial (`temp=[20,40]`, `dose=[1,2,5]`) = `6` cells; `planned_runs=4` -> `incomplete_factorial`.
- `effect_d=0.8, alpha=0.05, power=0.8` -> normal-approx `~25–26` per group (`50–52` total; note exact noncentral-`t` needed when small).
- Missing `washout` in a `crossover: true` design -> `carryover_risk` advisory; add washout/cache reset or randomize parallel arms.
