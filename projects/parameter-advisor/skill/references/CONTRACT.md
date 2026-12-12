# Finite-grid helper contract

Python 3.10+ standard library. Input and output use UTF-8 JSON. Invoke `python scripts/optimize.py spec.json audit.json` with an existing parent directory for the output.

| Input | Meaning |
|---|---|
| `case_id`, `scope` | Original case identifier. Scope is one of `statistical_design`, `benign_numerical`, `software_performance`. |
| `axes` | Map from parameter to unique numeric `values`, `unit` and `source`. Cartesian grid of up to 3,000 settings. Booleans are rejected as numbers. |
| `forbidden` | Optional list of exact equality rules, each with a partial parameter `match`, `reason` and `source`. All entries in the match must agree for a rule to exclude a setting. |
| `resources` | Map from resource name to inclusive `max`, `unit` and `source`. Numbers use the documented units; normalize currencies, counts and times before running. |
| `metrics` | Map from response name to `direction` (`min` or `max`), `unit`, measurement `method`, `source` and optional inclusive `threshold`. |
| `primary_metric` | One metric from `metrics`, set before comparing plans. |
| `candidates` | One row per supported parameter setting, with unique `id`, `source`, complete `parameters`, a `resources` usage map and `responses` map. A response stores `estimate`, `interval: [low, high]`, `source` and `basis` (`computed`, `observed` or `predicted`). Use null or omit unavailable values. |

Compare response intervals on the same estimand and compatible uncertainty basis. For a minimized response use the high endpoint. For a maximized response use the low endpoint. Exact deterministic computations can use a point interval when numerical error is negligible at the decision precision. Supply uncertainty bounds for sampled or predicted outcomes according to the case.

The audit records a state and rationale for each grid setting. A known hard violation rejects a setting even if some values are missing. A potentially feasible setting with missing material results in status `partial`. With all remaining settings resolved, `complete` means a feasible recommendation exists and `no_feasible` means there is none. Other scope labels produce `out_of_scope`. Malformed requests exit with code 2. Compare settings on conservative response bounds and raw resource use. Keep candidates whose vector is not dominated. Minimize the primary loss within this frontier, and use ID to settle remaining exact primary ties. The `primary_ties` field exposes all feasible settings sharing the best primary value, including dominated settings.

The grid only supports known candidates and exact forbidden patterns. Keep more general coupled limits in the case-specific normalization by encoding disallowed finite settings or computing a sourced constraint metric. The helper does not fit models or certify provided bounds. The normalized audit does not replace the original case output contract.
