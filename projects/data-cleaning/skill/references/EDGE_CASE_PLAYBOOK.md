# Adversarial Edge-Case Playbook — Data Cleaning

Reference for high-risk tabular cleaning traps. All checks in `scripts/diff_clean.py` and `scripts/audit_output.py` are **warn-first** (exit `0` on domain alerts; exit `1` only on provable `output_contract` / strict-JSON errors).

| Trap | Adversarial Example | Required Handling | Helper Signal |
|---|---|---|---|
| Mixed locale decimals | `1.234,5` alongside `12.5` or `1,234.5` | Never strip commas blindly. Record the column's decimal convention from source metadata/dictionary; parse EU vs US explicitly or quarantine ambiguous rows (e.g., `1,234`). | `mixed_decimal_conventions` |
| Excel serial dates | `44927` in `sample_date` alongside `2023-01-02` | Convert only after confirming 1900 vs 1904 Excel epoch (1900 epoch: `1899-12-30 + days`). Keep raw serial value in ledger. | `excel_serial_dates` |
| Numeric sentinels | `-999`, `-9999`, `9999`, `NA`, `n/a`, `""` | Separate true numeric `0`, censored `<LOD`/`>ULOQ`, missing tokens (`NA`/`n/a`/blank), and sentinel codes (`-999`). Confirm sentinels against the data dictionary before recoding to blank/missing. | `sentinel_suspects` |
| Unit-suffixed numbers | `12.5 mg/L` vs `0.0125 g/L` vs `300K` | Split value and unit; allow **same-dimension conversions only**, recording `raw_value`, `raw_unit`, `factor`, and `target_unit`. | `embedded_units` / `mixed_embedded_units` |
| Whitespace / case key collisions | `"S1 "` vs `"S1"` or `"s1"` vs `"S1"` | Measure exact vs trimmed vs case-folded unique key counts. Treat colliding keys as exact duplicates (keep 1 + record all lines) or conflicting duplicates (quarantine for review; never silently overwrite). | `whitespace_key_collisions`, `case_key_collisions` |
| Silent row loss / missing-to-zero | `clean_rows < raw_rows` without disposition ledger, or `zeros` jumps | Always emit an explicit row-conservation ledger: `raw_rows == sum(dispositions)` (`kept + deduplicated + excluded + quarantined`), `clean_rows == kept`, and verify true-zero count did not silently increase. | `row_conservation_ledger`, `true_zero_shift` |

## Minimal Ledger Reconciliation Snippet
```json
{
  "row_conservation_ledger": {
    "raw_rows": 120,
    "clean_rows": 112,
    "dispositions": {"kept": 112, "deduplicated": 3, "quarantined": 4, "excluded": 1},
    "sum_dispositions": 120,
    "balanced": true
  }
}
```
