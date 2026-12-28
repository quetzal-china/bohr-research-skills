# Argument Review: Adversarial Edge-Case Playbook (Precision + Anti-False-Positive)

| # | Adversarial Trap | Anti-False-Positive Verification Before Flagging | Required Check & Handling |
|---|---|---|---|
| 1 | **Hidden / unstated assumptions** | Confirm the leap is NOT already scoped in Methods/Limitations or explicitly labeled a hypothesis | State the missing bridge premise explicitly and provide the narrowest still-supported claim + drop-in rewrite |
| 2 | **Correlation-to-causation & subgroup p-hacking** | Verify whether the paper uses randomization/IV/DiD or pre-registered multiplicity correction (Bonferroni/FDR) | Flag causal overclaim or exploratory subgroup inflation only when identification/correction is absent in full text |
| 3 | **Missing negative / baseline controls** | Check Methods, Supplementary tables, and captions for baseline/sham/ablation comparators before flagging | Report missing comparator only after full-text search confirms no control/baseline exists |
| 4 | **Contradictory internal numbers / tables** | Align population, subgroup vs full cohort, study version (`v1` vs `v4`), unit, and time window FIRST | Only report contradiction when same-scope numbers conflict (e.g., total `n = 120` vs `n = 95`, or `−3.0` vs `3.0`), quoting both sides verbatim |
| 5 | **Uncalibrated high-severity inflation** | Separate impact (`high`/`medium`/`low`) from evidence confidence; keep advisory suggestions out of confirmed defects | Reserve `high` strictly for quote-anchored defects that invalidate a main conclusion, with explicit `severity_rationale` and actionable replacement sentence |
