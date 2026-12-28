# Paper Matrix: Adversarial Edge-Case Playbook

| Trap | Failure Pattern | Required Handling |
|---|---|---|
| **Duplicate-study inflation** | Counting arXiv preprint + conference + journal + erratum as 4 independent rows | Group by canonical work ID; keep selected version & log superseded values |
| **Zero vs missing cell** | Filling an unreported metric cell with `0` or `—` without distinction | Separate `not_reported_after_search`, `unreadable`, `unverified`, `conflict`, and literal reported `0` |
| **Apples-vs-oranges conflict** | Labeling differing results from different splits/metrics/budgets as "contradiction" | Classify as `incomparable_condition_mismatch`; reserve `potential_genuine_contradiction` for matched axes |
| **Missing cell provenance** | Writing `92.4%` in a table cell with no `source_document_id`/`paragraph_id`/table ref | Flag `missing_provenance`; keep shortest verbatim quote + table row/col/page |
| **Summary-vs-table mismatch** | Taking an abstract headline over a footnote-qualified table value silently | Retain both values side by side with locators and explain transform/rounding/version |
| **Same-name different metric** | Merging "decolorization %" with "mineralization %" or "top-1" with "macro-F1" | Split into separate columns with explicit formula, denominator, and direction |

## Minimal Worked Example (Illustrative Only)
- Study S1 (`seg`, `F1`, `%`, `D1`, `test`, `B1`, `1h`, `positive`) vs S2 (identical axes, `negative`) -> `potential_genuine_contradiction`.
- S1 vs S3 (`metric: IoU`) -> `incomparable_condition_mismatch` (never average or rank together).
- Cell `val: 0` with `source_document_id: null` -> `ambiguous_zero_check` (confirm literally reported zero vs missing placeholder).
