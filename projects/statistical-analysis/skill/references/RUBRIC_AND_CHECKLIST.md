# Statistical Analysis: Rubric, Method Selection & Anti-Fallacy Checklist

## 1. Design-to-Method Decision Table

| Study / Data Structure | Primary Estimation & Test | Critical Anti-Fallacy Red Line |
|---|---|---|
| 2 independent groups (continuous) | Welch's `t`-test + mean diff & 95% CI (+ rank/robust sensitivity if small & skewed) | Never coerce missing to `0`; report exact `n` per group |
| >=3 independent groups | One-way / Welch ANOVA + family-controlled pairwise contrasts (Tukey / Games-Howell / Holm / Bonferroni) | Never run unadjusted pairwise tests without stating the family size |
| Stratified / subgroup effects | Per-stratum effects + direct **difference-in-differences / interaction test** | NEVER claim subgroup difference by comparing two separate p-values |
| Paired / repeated / clustered | Align on unit ID -> paired diff or mixed/cluster model | NEVER treat technical replicates or repeated measures as independent `n` |
| Categorical outcomes | Exact (Fisher) when expected cell count small; else chi-square + RD / OR / RR with CI | Report both numerator and explicit denominator per group |
| CSV + SQLite both present | Read-only SQLite inspection + key/row reconciliation with CSV | Never silently pick one source when counts or values disagree |

## 2. 10-Point Statistical Integrity Checklist
1. `case_id` and all `output_contract` keys/types/enums verified against `/input/case.json`.
2. Strict JSON (`allow_nan=False`), zero unresolved placeholders.
3. Explicit analysis unit & denominator flow (`raw -> valid -> deduplicated -> excluded/missing`).
4. Missing tokens separated from legitimate zeros; no value-based deduplication.
5. Every effect carries explicit direction (`B - A`), units, point estimate, CI, statistic, `df`, raw `p`, and adjusted `p`.
6. All p-values in `[0, 1]` and all point estimates lie inside `[ci_low, ci_high]`.
7. Simultaneous vs unadjusted intervals explicitly distinguished for multi-comparison families.
8. Assumptions checked (normality, variance, independence, outliers) with sensitivity notes when small/skewed.
9. Key calculations cross-checked via a second formula or independent library.
10. No overclaiming: CI != individual range; non-significant `p` != equivalence; correlation != causation.

## 3. Minimal CLI Recipes
```sh
# 1. Direct CSV/SQLite schema, missingness, zero-vs-missing & repeated-ID inspection
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json

# 2. Optional reproducible Welch contrast & interaction helper (see METHOD.md)
python /skills/weekly-skill/contrast.py /app/work/plan.json /app/output/contrast_audit

# 3. Direct-output contract & statistical sanity audit (exit 1 on contract errors -> 1-turn self-repair)
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
