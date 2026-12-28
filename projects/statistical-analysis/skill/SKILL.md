---
name: statistical-analysis
description: Reproducible statistical analysis of CSV tables and read-only SQLite databases with independent-unit verification, denominator accounting, effect size + CI + multiplicity correction, assumption checks, and interaction testing.
---

# Statistical Analysis: Every Claim Must Carry Denominator, Effect & Uncertainty

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, data dictionaries, and raw datasets FIRST. Preserve `case_id` and every `output_contract` key, type, enum, and path — `output_contract` **always overrides** any helper schema.
2. Run the 1-command direct data/DB inspector before writing analysis code (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then overwrite with verified calculations. Never rely on summaries or domain priors in place of reading actual tables.

## 1. Units, Data Hygiene & Read-Only DB Reconciliation
- **Lock design before testing**: Fix analysis unit, repeated/clustered structure, stratification/blocks, exposure denominator, units, contrast direction (`B - A`), primary endpoint, sidedness, confidence level, and multiplicity family. Execute the specified protocol first; keep sensitivity checks separate — never choose tests by significance.
- **Provenance & missingness**: Keep original IDs and row numbers. Never deduplicate by numeric value (distinct units can share identical readings). Distinguish duplicate imports, technical replicates (aggregate per unit first), independent units, and longitudinal follow-ups. Report per-metric flow: `raw -> valid -> deduplicated -> excluded/missing` (complete-case vs available-case). Never coerce missing codes (`NA`/`NULL`/blank) to `0`; verify legitimate zeros separately.
- **SQLite is strictly read-only**: Inspect schema, keys, exact SQL, and row counts before/after joins (catch silent fan-out or dropped rows). When both CSV and SQLite exist, reconcile row counts and key values explicitly — never silently pick one.

## 2. Method Selection & Estimation Decision Tree
Report per-group `n`, mean, sample SD (`ddof=1`), median, Q1/Q3, min/max (or counts + explicit denominators for categorical outcomes):
- **2 independent groups**: Welch's `t`-test + mean difference & CI (or rank/robust sensitivity for small skewed samples; note estimand change).
- **>=3 independent groups**: One-way or Welch ANOVA (when omnibus test needed) + pre-specified pairwise/family multiplicity control (Tukey, Games-Howell, Holm, Bonferroni). Never run unadjusted 2-sample tests across 3+ groups without declaring the family.
- **Stratified / subgroup effects**: Report each stratum's effect, then test heterogeneity DIRECTLY via **difference-in-differences / interaction term** — NEVER compare two separate p-values ("significant in A, non-significant in B" does NOT prove A != B). Optional helper: `contrast.py` ([METHOD.md](METHOD.md)) computes reproducible Welch within-stratum & interaction contrasts with unadjusted + family-adjusted intervals.
- **Paired / repeated / clustered**: Align on unit ID and analyze paired differences or mixed/cluster-aware models; never treat repeated observations as independent.
- **Categorical / regression**: Check expected cell counts (Fisher/exact vs chi-square), report risk diff / OR / RR with CI. For regressions, report coding, reference level, slope units, covariates, residuals, and influential points.
- **Assumptions**: Check normality (Q-Q / Shapiro), homoscedasticity (Levene), independence, and outliers (remember: non-rejection does not prove the assumption). Fix random seeds for any permutation/bootstrap.

## 3. Verification & Reporting Red Lines
- Report effect direction, units, point estimate, CI, test statistic, `df`, raw `p`, adjusted `p`, and scope. Cross-check key numbers via a second formula or library (`scipy`/`statsmodels`).
- **Interpretation red lines**: CI is for the parameter, not individual range; non-significant `p` does NOT prove equivalence; observational association does NOT prove causation; do not judge practical importance without a pre-specified threshold.

## 4. Independent Recomputation & Warn-First Audit
Deterministic recomputation (Welch t/df, Cohen's d, Hedges' g, 95% CI, BH-FDR, optional SciPy exact p/Mann-Whitney): `python /skills/weekly-skill/scripts/verify_stats.py /input/data.csv --group-col group --value-col value --out /app/work/stats_check.json`.
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
On exit code `1`, fix every item in `errors` and re-run until `0` (review `warnings` for invalid p/CI bounds, missing `n`/CI/effect, or omitted multiplicity/assumption notes). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
