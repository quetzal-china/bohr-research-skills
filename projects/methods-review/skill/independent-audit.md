# Independent-group numerical check

Start with independent-group evidence and the group assignment roster. Do not derive a pair from row order, equal group sizes, or coincident repeat IDs. Use UTF-8 CSV columns unit, group, repeat and value. Unit IDs are global. A unit may appear in only one group. Confirm that grouping does not hide higher-level dependencies and that repeat readings are commensurate.

    PYTHONDONTWRITEBYTECODE=1 python /skills/weekly-skill/scripts/audit_independent_groups.py /app/work/groups.csv --control standard --comparison candidate --unit-evidence "Methods §2, unit roster" --group-evidence "Supplement S1, assignment" --out /app/work/group-audit.json

The script equally weights unit means, regardless of repeat counts. The output gives each group's independent n and mean, the comparison-minus-control difference, its unpooled standard error, and Welch–Satterthwaite degrees of freedom when estimable. Insufficient units and zero observed variance have explicit states. There are no group comparisons if required metadata is missing or a unit crosses groups.

For a Welch 95% confidence interval and two-sided p value, verify model suitability first and add --welch-evidence with an actual source or analysis note. SciPy must be importable for these two quantities. Without SciPy the standard-library summary, standard error and degrees of freedom remain available. With small groups, inspect the unit values for severe skew, outliers and floor or ceiling effects. Checking n alone does not establish an appropriate sampling model. Do not infer causal impact from assignment labels, and do not interpret a confidence interval as an equivalence result.

Review higher-level clustering, incomplete measurement, informative repeat count, heterogeneity of replicate quality, and the target estimand before generalizing the unit-level analysis.
