# Design Trial: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Falsifiable hypothesis, unit-to-outcome chain, explicit control matrix, full timeline/cost check, 3-version audit & minimal revision |
| 使用增益 | 25 | 1-command `inspect_inputs.py` + warn-first `audit_output.py` + optional `planner.py` checker |
| 创新增益 | 15 | Independent boundary cross-check (`-1` slot, exact limit, shortfall), `control -> ruled-out explanation -> failure action` matrix |
| 可靠体验 | 10 | Stdlib-only tools, honest `unknown` quotes & pending approvals, planned != executed separation |
| 生态贡献 | 10 | Reusable constraint inspector, warn-first auditor, `planner.py`, checklist, minimal example |

## 2. Experiment Design Checklist
- [ ] **Hypothesis falsifiable**: Endpoint, unit, min meaningful effect, inconclusive band, stop rule.
- [ ] **Controls mapped**: Each control names the alternative explanation ruled out and action on failure.
- [ ] **Full timeline & budget**: Setup, switching, cleanup, QC, rework buffer, exclusive slots, billing granularity.
- [ ] **All hard checks rerun**: Every edited candidate re-verified from scratch (no dropped controls or hidden double-booking).

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/planner.py --help
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
