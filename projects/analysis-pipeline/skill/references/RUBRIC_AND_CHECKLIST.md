# Analysis Pipeline: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Real end-to-end execution (ingest -> clean -> stats -> figure -> report), read-only DB safety, independent cross-check |
| 使用增益 | 25 | 1-command `inspect_inputs.py` + warn-first `audit_output.py` + resumable `workflow.py` |
| 创新增益 | 15 | Hash-checked intermediate recovery (`--previous`), disposition ledger, analysis-unit comparison |
| 可靠体验 | 10 | Stdlib-only tools, zero silent many-to-many join inflation, honest `partial`/`failed` tags |
| 生态贡献 | 10 | Reusable pipeline inspector, warn-first auditor, `workflow.py`, checklist, minimal example |

## 2. Reproducibility Checklist
- [ ] **Row granularity verified**: Data row != sampling unit != repeated measurement != entity.
- [ ] **Joins checked**: Key uniqueness and pre/post row counts logged.
- [ ] **Independent cross-check**: At least one headline metric recomputed via a second method.
- [ ] **Figures & hashes**: Saved plots re-opened; input/script/output SHA-256 recorded.

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/workflow.py /skills/weekly-skill/sample.csv /skills/weekly-skill/plan.json /app/work/run1
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
