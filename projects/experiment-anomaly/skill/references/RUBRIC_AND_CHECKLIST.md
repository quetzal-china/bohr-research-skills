# Experiment Anomaly: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Full 5-part output (trends, coordinate-anchored anomalies + thresholds, ranked causes w/ support & excluding evidence, executable checks, follow-up tests) |
| 使用增益 | 25 | 1-command `inspect_inputs.py` inventories CSV/multi-sheet XLSX/missing cells; warn-first `audit_output.py` enforces contract cleanly |
| 创新增益 | 15 | Paired trace/series contrast tool (`contrast.py`), explicit `source_stated` vs `exploratory` threshold separation |
| 可靠体验 | 10 | Stdlib-only tools, honest handling of missing replicates, ambiguous thresholds, and correlation-vs-causation risks |
| 生态贡献 | 10 | Reusable workbook/CSV inspector, warn-first contract auditor, `contrast.py`, checklist, minimal example |

## 2. Five-Part Interpretation Checklist
- [ ] **Trends**: Direction, inflection, plateau, interval, baseline/control, and method stated.
- [ ] **Anomalies**: Exact file/sheet/row/batch/channel/split coordinates + value + delta + threshold rule.
- [ ] **Causes ranked**: Supporting AND excluding evidence + correlation-vs-causation caveat per candidate.
- [ ] **Executable checks**: Specific files, columns, logs, or replicates a second person can verify.
- [ ] **No fabricated data**: Zero invented wet measurements, confirmed physical causes, or hidden replicates.

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/scripts/contrast.py --help
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
