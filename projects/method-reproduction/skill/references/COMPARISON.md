# Frozen targets and observed metrics

Use one target per comparable metric. Keep sourced metric definitions, configured inputs and data splits in the run manifest. If the case reports no target or the quantities have different meanings, record that uncertainty in the final case result. The comparison helper handles numeric decisions only.

Save this illustrative reference as `targets.json`.

```json
{"residual_ss":{"value":"20","atol":"0.01","rtol":"0","source":"example paper, table 2, residual sum of squares"}}
```

Save the illustrative aligned extraction as `observed.json`.

```json
{"residual_ss":"20.02"}
```

From the Skill root, run `python scripts/compare_metrics.py targets.json observed.json`. The report says `mismatch` and records absolute error 0.02 above limit 0.01. With the value missing or null, it says `partial`. It uses `abs(observed-target) <= atol + rtol*abs(target)`, so equality at the stated boundary passes. Exit 0 means the comparison report was produced, including when a scientific metric misses. Exit 1 means the report input is invalid.

Use a separately sourced rules file frozen before executing any candidate. A matching helper result does not establish that an input split, model version or metric definition matches the paper.
