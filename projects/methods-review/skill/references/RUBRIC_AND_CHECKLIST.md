# Methods Review: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Estimand-to-row mapping, paired vs independent vs cluster audit, complete facet checklist, source-located actionable remedies |
| 使用增益 | 25 | 1-command `inspect_inputs.py` stat cue scan + warn-first `audit_output.py` + exact paired/independent calculators |
| 创新增益 | 15 | Separate sign test vs paired-mean test (`audit_paired_units.py`) and Welch independent check (`audit_independent_groups.py`) |
| 可靠体验 | 10 | Stdlib-only tools, never invents pairings or infers unreported methods were absent |
| 生态贡献 | 10 | Reusable unit/stat calculators, warn-first contract auditor, checklist, minimal example |

## 2. Review Checklist
- [ ] **Estimand mapped**: Assignment/sampling unit vs observed rows vs analysis `n` explicitly traced.
- [ ] **No false pseudoreplication claims**: Hierarchical/mixed models inspected before flagging repeated rows.
- [ ] **Right test matched**: Sign check != paired-mean t-test; independent groups never force-paired.
- [ ] **Unreported != absent**: Missing details tagged `pending` / evidence gap rather than "not done".
- [ ] **Actionable findings**: ID, location/quote, severity, impact, and concrete revision/confirmation request.

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/scripts/audit_paired_units.py --help
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
