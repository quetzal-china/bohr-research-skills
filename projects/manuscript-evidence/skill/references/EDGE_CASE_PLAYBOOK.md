# Manuscript Evidence — R5 Final Edge-Case Playbook

| # | Trap | Symptom / Risk | Deterministic Guard |
|---|---|---|---|
| 1 | **Abstract vs Body/Table numeric drift** | Rounded or outdated percentage/mean/CI in Abstract disagrees with Results/Table | Run `crosscheck_claims.py` across Abstract, Body, and Tables (preserve `%` and `°C`) |
| 2 | **Causal overclaim on observational data** | "proves/causes" used for cross-sectional or correlational design | Flag causal verb + observational cue; narrow to "associated with" |
| 3 | **Ungrounded global novelty** | "first ever / unprecedented" without scoped search or baseline | Require explicit corpus/date scope or downgrade claim |
| 4 | **Bare `p`-value without effect/`n`** | "`p < 0.05`" reported alone hides trivial effect or tiny sample | Flag bare `p`-value; request effect size, 95% CI, and sample size `n` |
