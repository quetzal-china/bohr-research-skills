# Feasibility Check: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Full 7-category versioned review, exact schedule/cost/domain checks, minimal counter-examples, honest approval gaps |
| 使用增益 | 25 | 1-command `inspect_inputs.py` version/constraint scan + warn-first `audit_output.py` + `audit.py`/`schedule.py` discrete solver |
| 创新增益 | 15 | Evidence-tier separation (`literature` vs `contract` vs `claim` vs `assumption`), exact integer/fraction domain verification |
| 可靠体验 | 10 | Stdlib-only tools, missing quote never treated as `0`, missing approval never self-approved |
| 生态贡献 | 10 | Reusable constraint inspector, warn-first contract auditor, discrete scheduler, checklist, minimal example |

## 2. Seven-Category Review Checklist
- [ ] **Assumptions & variables** / **Controls** (repeats != independent `n`)
- [ ] **Equipment & materials** (booking, lead time, net loss/reserve)
- [ ] **Time & cost** (slot collisions, missing quote != 0, currency & headroom)
- [ ] **Parameter domains** (open/closed bounds, tolerances, units)
- [ ] **Risks & anomalies** (trigger, stop, fallback, recovery) / **Ethics & safety** (missing approval stays `pending`)

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/audit.py --help
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
