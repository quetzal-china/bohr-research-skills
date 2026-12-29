# Adversarial Edge-Case Playbook — Statistical Analysis

Reference for common statistical inference and reporting traps. `scripts/verify_stats.py` and `scripts/audit_output.py` are **warn-first** (exit `0` on heuristic/assumption warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Trap | Adversarial Example | Required Handling | Helper Signal |
|---|---|---|---|
| Paired-vs-unpaired misuse | Same subject ID appears in both `control` and `treatment` rows; Welch t-test ignores correlation | Pass `--unit-col subject_id`. If duplicate IDs span multiple groups, use paired differences / Wilcoxon signed-rank / mixed-effects model instead of independent tests. | `paired_design_detected` |
| Multiple comparisons without correction | Running 3+ pairwise tests across >=3 groups and reporting raw `p < 0.05` | Declare the testing family up front and report multiplicity-adjusted `p` (`p_bh_fdr`, Holm, Tukey, or Games-Howell) alongside raw `p`. | `multiple_comparisons_warning` + `p_bh_fdr` |
| Non-normal small sample | `n < 15` per group with extreme outlier or heavy skew (`|skew| > 1.0`) | Check skewness/Q-Q plot; report median/IQR and run Mann-Whitney U or permutation test as primary/sensitivity check (note estimand shift). | `small_n_nonnormal_warning`, `recommended_test` |
| Missing effect size or CI | Reporting only `p = 0.012` without magnitude, direction, or uncertainty | Always report point difference (`A - B`), units, `95% CI` for difference, standardized effect (`cohens_d`, `hedges_g` + `hedges_g_ci95`), `t`, `df`, and `n`. | `hedges_g_ci95`, `ci95_diff` |
| Simpson's paradox | Pooled `A - B > 0` while every stratum has `A - B < 0` due to imbalanced strata | Pass `--stratum-col site`. Report within-stratum effects and test interaction/heterogeneity directly (never compare two separate p-values!). | `simpsons_paradox_alert` |

## Reporting Red Lines
- Non-significant `p` (`p >= 0.05`) does **not** prove equivalence or zero effect.
- "Significant in stratum A, non-significant in stratum B" does **not** prove A differs from B — test the interaction term directly.
- Never coerce missing codes (`NA`/`NULL`/blank) to `0`; report exact per-group `n` and excluded rows.
