# Paper Matrix — R5 Final Edge-Case Playbook

| # | Trap | Symptom / Risk | Deterministic Guard |
|---|---|---|---|
| 1 | **Incomparable baselines/metrics** | Mixing F1 vs accuracy, different splits, or mismatched units in one ranking column | Annotate metric, dataset split, unit, sample size `n`, and baseline per cell; refuse naive ranking across incompatible metrics |
| 2 | **Missing cell vs reported zero** | Empty/unreported value rendered as `0` distorts mean/best-in-table | Disambiguate `not_reported` / `missing` from verified `0.0` in `compare_studies.py` |
| 3 | **Missing cell provenance** | Summary number lacks paper ID, page, or Table/Fig anchor | Require exact `{paper_id, page, table_or_fig}` provenance for every populated cell |
| 4 | **Flat contradiction synthesis** | Averaging conflicting studies without explaining cohort/method differences | Separate `complementarity` from `contradiction` with explicit methodological moderator |
