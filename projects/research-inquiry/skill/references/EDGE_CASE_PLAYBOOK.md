# Research Inquiry: Adversarial Edge-Case Playbook

| # | Adversarial Trap | False Synthesis Without Guard | Required Deterministic Fix |
|---|---|---|---|
| 1 | **One-sided confirmation bias** | Collecting 3+ supporting snippets with zero counterevidence search or limitations | Run explicit rival-hypothesis/counterevidence query; flag `confirmation_bias_risk` when `supporting >= 2`, `contradicting == 0`, `gaps == 0` |
| 2 | **Circular / secondary-citation double counting** | Counting a primary paper + 2 review/news articles citing it as "3 independent confirmations" | Link `cites_primary` / `derived_from` / `family_id`; flag `circular_or_secondary_double_count` and collapse to 1 independent primary family |
| 3 | **Unweighted conflicting-study synthesis** | Treating a small low-quality observational note as equal to a large high-quality trial (or hand-waving "mixed results") | Assign explicit quality weights (`high=3`, `medium=2`, `low=1`) and write a structured `reconciliation` explaining population/protocol/metric differences |
| 4 | **Conflating evidence gaps with executed steps** | Listing planned follow-up experiments as findings or leaving gaps without a decision trigger | Separate `unresolved_gaps` from `falsifiable_next_step` (exact test + outcome that would flip the recommendation); label proposals `planned` |
| 5 | **Dangling provenance IDs** | Conclusions cite `E99` that does not exist in `evidence_matrix` | Validate every `evidence_ids`/`support_ids`/`counter_ids` reference against `evidence_matrix` via `audit_output.py` before delivery |
