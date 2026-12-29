# Literature Normalize — Adversarial Edge-Case Playbook

| Adversarial Trap | Detection Cue (`normalize_units.py`) | Required Handling |
| --- | --- | --- |
| **SI prefix case trap (`mM` vs `MM`, `mW` vs `MW`)** | `CASE_SENSITIVE_TRAPS` (`MM` flagged `needs_review`) & 1e9x `mW`/`MW` scaling | Treat unit prefixes as strictly case-sensitive; route suspicious `MM` to manual review instead of auto-lowercasing. |
| **EU decimal comma vs US thousands** | `parse_number()` raises ambiguity on `1,234` in `auto` mode | Disambiguate locale (`eu` vs `us`) from companion rows/journal convention before converting; never silently strip commas. |
| **`<LOD` / `>ULOQ` censored values coerced to zero** | `status == "censored"` + preserved `operator` (`<`, `<=`, `>`) | Keep operator and numeric threshold separate; never coerce censored measurements to `0` or raw bare numbers. |
| **Asymmetric `±` and IQR intervals** | `normalized_asymmetric` (`err_plus`/`err_minus`) & `normalized_interval` (`interval_low`/`interval_high`) | Preserve both bounds and convert using delta scaling for uncertainties and absolute scaling for interval endpoints. |
| **Temperature `°C`/`K` delta vs absolute offset** | `temperature_mode="delta"` vs `"absolute"` | Never add `273.15` to a temperature difference (`ΔT = 5 °C == 5 K`, whereas `25 °C == 298.15 K`). |
