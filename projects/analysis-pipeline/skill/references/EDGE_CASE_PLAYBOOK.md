# Adversarial Edge-Case Playbook — Analysis Pipeline

Reference for subtle reproducibility and lineage bugs in multi-step scientific pipelines. `scripts/verify_pipeline.py` and `scripts/audit_output.py` are **warn-first** (exit `0` on DAG/risk warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Trap | Adversarial Example | Required Handling | Helper Signal |
|---|---|---|---|
| Silent join inflation | Left table `n=100` joined to right table with duplicate keys yields `n=142` and inflates `sum(amount)` | Always run `check_join_cardinality(left_keys, right_keys)` (1:1 / 1:N / N:1 / M:N) before joining; assert pre/post row count and numeric total invariants. | `unexplained_join_inflation`, `join_total_drift` |
| Filter-order dependence / leakage | `impute` / `scale` / `outlier_trim` runs **before** `filter` or `train_test_split` | Document exact step order in the DAG; fit imputation/scaling strictly inside the training fold or after cohort inclusion filters. Run a sensitivity check if order is ambiguous. | `filter_order_risk` |
| Groupby with NaN / blank keys | `groupby("site")` silently drops `NaN` rows, shrinking denominator | Explicitly set and report `dropna=False` (or document dropped row count in the disposition ledger) and state `null_keys` per aggregation step. | `groupby_nan_key_warning` |
| Off-by-one date windows | `2023-01-01` to `2023-01-31` parsed as `[start, end)` drops Jan 31 | Explicitly declare interval closure (`[start, end)` vs `[start, end]`), timezone (UTC vs local DST), and verify edge timestamps in unit tests. | `date_window_boundary_unspecified` |
| Non-reproducible stochastic steps | Bootstrap, permutation, CV, or train/test split run without a fixed seed | Pin `seed` / `random_state` on every stochastic step; record exact CLI command, package versions, and SHA-256 checksums for raw inputs and key intermediates. | `missing_repro_seed`, `missing_intermediate_checksums` |

## Minimal Step Manifest Snippet
```json
{
  "steps": [
    {"id": "load", "op": "ingest", "n_in": 200, "n_out": 200, "n_dropped": 0, "artifacts": [{"path": "raw.csv", "sha256": "..."}]},
    {"id": "join_meta", "op": "join", "depends_on": ["load"], "expected_cardinality": "N:1", "n_in": 200, "n_out": 200, "sum_before": 1024.5, "sum_after": 1024.5},
    {"id": "agg_site", "op": "groupby", "depends_on": ["join_meta"], "null_keys": 0, "dropna": false},
    {"id": "boot_ci", "op": "bootstrap", "depends_on": ["agg_site"], "seed": 42}
  ]
}
```
