# Quality Evidence — Adversarial Edge-Case Playbook

| Adversarial Trap | Detection Cue (`calibrate_quality.py`) | Required Handling |
| --- | --- | --- |
| **Abstract-only conflated with full-text** | `visibility == "abstract_only_pending"` + `abstract_only_hard_defect_warnings` | Never penalize an abstract-only paper for unstated methods details; mark unseen dimensions `unknown` and cap confidence. |
| **Critical-flaw ceiling bypassed** | `downgrade_violations` (`critical_flaw_must_downgrade`) | Fatal flaws (`no_control_arm`, `data_leakage`, `post_hoc_endpoint_switching`) strictly cap overall rating below `high`/`supported`. |
| **Critical unknown masked by high rating** | `critical_unknown_blocks_high_rating` | Defer or downgrade overall rating whenever a critical domain lacks verifiable evidence; never mask gaps with minor passes. |
| **Undisclosed COI / funding bias** | `coi_bias_flags` (`undisclosed`, `industry_unmitigated`) | Record funding/COI explicitly in the bias domain and adjust overall uncertainty band accordingly. |
| **Uncalibrated confidence band** | `uncertainty_bands` (`narrow`/`moderate`/`wide`) | Match narrative claim strength to the calibrated uncertainty band (`wide` when abstract-only or >=2 critical unknowns). |
