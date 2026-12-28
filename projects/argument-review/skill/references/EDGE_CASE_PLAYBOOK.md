# Argument Review: Adversarial Edge-Case Playbook

| # | Adversarial Trap | Common Review Mistake | Required Deterministic Check |
|---|---|---|---|
| 1 | **Hidden / unstated assumptions** | Accepting a leap from a narrow model/cohort to "universally generalizes to all patients" | Flag `hidden_unstated_assumptions`; state the missing bridge premise explicitly and bound the narrowest supported claim |
| 2 | **Correlation-to-causation & subgroup p-hacking** | Treating an observational `p = 0.045` post-hoc subgroup finding as causal proof without multiple-testing correction | Flag `strong_causal_phrasing` and `subgroup_phacking_risk`; verify randomization/IV/identification design and Bonferroni/FDR/pre-registration |
| 3 | **Missing negative / baseline controls** | Accepting "improves accuracy by 12%" with no baseline, sham, or negative control comparator | Flag `missing_baseline_or_control`; check `control_and_baseline_cues_count` and require explicit comparator before validating effect claim |
| 4 | **Contradictory internal numbers / tables** | Missing that Abstract states `total n = 120` while Methods/Table 1 states `total n = 95` (or sign/digit flip `−3.0` vs `3.0`) | Run `inspect_manuscript.py` (`internal_numeric_discrepancies`) + `anchor.locate()` (sign/digit-boundary safe); align cohort/unit/window before reporting contradiction |
| 5 | **Uncalibrated high-severity inflation** | Marking stylistic or unquoted speculation as `high` severity | Flag `uncalibrated_high_severity`; reserve `high` strictly for quote-anchored defects that invalidate a main conclusion, with explicit `severity_rationale` and actionable replacement sentence |
