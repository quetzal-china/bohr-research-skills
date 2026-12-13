# Paired-unit numerical check

Input is a UTF-8 CSV with the exact columns unit, condition, repeat and value (order is free). Supply one finite numerical measurement per unit/condition/repeat key. Use before and after as the two labels. A repeat ID must identify a genuinely corresponding record across conditions; verify measurement units before exporting. IDs come from the study, never row order.

    PYTHONDONTWRITEBYTECODE=1 python /skills/weekly-skill/scripts/audit_paired_units.py /app/work/measurements.csv --unit-evidence "Methods §2.1 and allocation log" --repeat-evidence "Supplement Table S1, instrument round labels" --out /app/work/unit-audit.json

Evidence arguments are analyst-supplied source locators. Provide them only after verifying the material. Missing locators, unmatched repeats or insufficient candidate units give a descriptive table and evidence requests without inferred p values. Malformed or duplicate rows produce an explicit input error. The snapshot SHA-256 identifies the bytes actually read.

With complete repeat pairs, compute after minus before per repeat and average the paired differences within each unit. Each independent unit contributes one equally weighted change. For the exact two-sided sign test, remove zero differences and use twice the smaller binomial tail with a null positive-sign probability of 1/2, capped at one. Zero informative pairs give no p value. Mean and median changes are descriptive and the sign test does not test the mean. A manuscript may need interval estimates, estimand-specific modeling, or adjustment for order, batch, time and other dependencies. A valid paired contrast does not establish causality in a simple before/after comparison.

The comparison that treats repeat-level contrasts as independent is explicitly invalid when multiple repeats share a unit. It is provided to show sensitivity to the analysis unit, not to claim improved Agent performance. With unequal numbers of paired repeats, it also weights units by repeat count, so differences can reflect both weighting and dependence.

## Paired mean contrast

For a prespecified paired t test of zero mean change, add `--paired-t-evidence` with the actual method locator and assumption review. Check independence across units, approximate normality of unit changes for small samples, and influential differences. A numerical replay alone cannot confirm the design. Preserve the paper's subtraction order by documenting the mapping to after minus before.

This option replaces the sign output. It uses all n independent changes, including zeros, and reports their mean, sample SD divided by √n and n−1 degrees of freedom. With SciPy it also gives t, a two-sided p and a 95% confidence interval. If SciPy is missing or all differences are identical, report the available summary and the reason inference is unavailable. Never choose a test by comparing p values.

References

- [NIST/SEMATECH, Analysis of paired observations](https://www.itl.nist.gov/div898/handbook/prc/section3/prc311.htm)

- [S. E. Lazic, The problem of pseudoreplication in neuroscientific studies](https://pmc.ncbi.nlm.nih.gov/articles/PMC2817684/)
- [NIST, Comparing Instruments, Technical Note 2106](https://nvlpubs.nist.gov/nistpubs/TechnicalNotes/NIST.TN.2106.pdf#page=44)
