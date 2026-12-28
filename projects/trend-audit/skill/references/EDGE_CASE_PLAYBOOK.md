# Trend Audit: Adversarial Edge-Case Playbook

| # | Adversarial Trap | False Conclusion Without Guard | Required Deterministic Fix |
|---|---|---|---|
| 1 | **Latest-year indexing-lag truncation** | Final year drops >35% vs prior 2-year average and is reported as a "field collapse" | Flag `latest_year_indexing_lag`, mark final year as partial/truncated, and compute trend excluding or normalizing the partial year |
| 2 | **Zero / tiny-baseline `%` explosion** | Going from `0 -> 3` or `1 -> 5` papers is reported as `+Inf%` or `+400% surge` | Set `growth_rate: null` for baseline `0`; for baseline `1–2` (`tiny_baseline_explosion`), report raw counts + percentage-point (`pp_delta`) change instead of `%` growth |
| 3 | **Single-lab / venue HHI concentration** | 1 lab publishes 75% of papers on a keyword (`HHI >= 0.50`), framed as "field-wide adoption" | Compute `top1_group_share` and `group_hhi`; label `single_group_concentration` and explicitly bound claim to that cluster |
| 4 | **Synonym-drift keyword splits** | `large language model` drops while `LLM` surges, misread as decline of the old term | Run strict vs expanded-alias vs acronym sensitivity (`synonym_drift_split`); report combined and split trajectories side-by-side |
| 5 | **Venue-scope shift** | Adding a new workshop/journal changes denominator venue mix by `>= 25 pp`, creating a phantom topic jump | Track early vs recent venue composition (`venue_scope_shift`); stratify trend within constant-venue subset before claiming field shift |
