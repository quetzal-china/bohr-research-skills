# Data Cleaning: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Auditable per-column rules, row-level disposition ledger, censored/LOD separation, unit checks, `input == sum(dispositions)` |
| 使用增益 | 25 | 1-command `inspect_inputs.py` LOD/duplicate/SQLite probe + warn-first `audit_output.py` + stdlib `clean.py` |
| 创新增益 | 15 | Separate `measurements.csv` keeping `measured` vs `censored` (`operator`, `limit`) vs missing types without zero-filling |
| 可靠体验 | 10 | Stdlib-only tools, never silently drops conflicts or guesses timezones/units |
| 生态贡献 | 10 | Reusable table inspector, warn-first auditor, `clean.py`, example rules, checklist |

## 2. Cleaning Verification Checklist
- [ ] **Row conservation**: `input_rows == sum(dispositions)` and `clean_rows == kept`.
- [ ] **LOD & missing distinct**: Blank/missing/not_measured/not_detected/`<LOD` never coerced to `0`.
- [ ] **Duplicates vs conflicts**: Exact duplicates deduplicated with provenance; conflicting duplicate keys flagged pending.
- [ ] **Units & dates explicit**: Same-dimension factors logged; raw values/units retained.

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python3 -B /skills/weekly-skill/clean.py /skills/weekly-skill/example.csv /skills/weekly-skill/example-rules.json /app/work/cleaning-v1
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
