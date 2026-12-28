# Screening Priorities: Adversarial Edge-Case Playbook

| Trap | Failure Pattern | Required Handling |
|---|---|---|
| **Duplicate / preprint double-rank** | Ranking both preprint `v1` and published journal `v2` as separate top-`k` slots | Deduplicate by canonical DOI/title BEFORE top-`k` ranking; keep alias link to merged member |
| **Unexplained tie at cutoff `k`** | Arbitrarily dropping one tied paper at rank `k` with no tie-break rule | Flag `tie_at_cutoff`; state deterministic tie-break rule (e.g., evidence completeness -> recency -> ID) |
| **Silent exclusion of missing abstract** | Scoring missing-abstract / missing-year papers `0` and dropping them silently | Route items with `missing_criteria` into `borderline_review` / manual check instead of auto-reject |
| **Zero-rationale ranking** | Emitting a priority list without per-record criterion scores or text rationale | Flag `missing_rationale_ids`; attach explicit PICO/method/evidence reason for every record |
| **Knife-edge cutoff sensitivity** | Reporting a single rigid top-`k` list without testing `k-1` / `k+1` | Publish `budget_sensitivity` and highlight borderline candidates within `±border_band` |

## Minimal Worked Example (Illustrative Only)
- Records `R1` and `R2` share DOI `10.1000/dup` -> `duplicate_before_ranking` warning; collapse to 1 canonical entry before consuming 2 of `k` reading slots.
- Two records tie at exact cutoff score `0.75` -> `tie_at_cutoff` warning; disclose tie-break rule and include both in borderline review.
