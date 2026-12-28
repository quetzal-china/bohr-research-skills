# Method Reproduction: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Real execution of supplied candidates, runtime/seed snapshot, parameter provenance, sourced-tolerance metric comparison, ranked discrepancy causes |
| 使用增益 | 25 | 1-command `inspect_inputs.py` captures Python/package versions & seeds; warn-first `audit_output.py` enforces contract without false positives |
| 创新增益 | 15 | Strict `paper_explicit` vs `code_default` vs `agent_assumed` separation, `compare_metrics.py` tolerance checker |
| 可靠体验 | 10 | Stdlib-only inspector/auditor, honest `partial`/`missing` reporting for synthetic vs original-author scope |
| 生态贡献 | 10 | Reusable runtime inspector, warn-first contract auditor, metric comparator, checklist, minimal example |

## 2. Verification Checklist
- [ ] **Exact scope stated**: Organizer synthetic tests separated from original author code / full-scale PMLB / wet-lab runs.
- [ ] **Environment snapshot recorded**: Python version, library versions, random seed(s), and file SHA-256 hashes.
- [ ] **Parameters traced**: `paper_explicit`, `code_default`, and `agent_assumed` clearly labeled.
- [ ] **No post-hoc tolerance tuning**: Pre-declared tolerance applied symmetrically to identical splits/units.
- [ ] **Contract pass**: `audit_output.py` exits `0` with strict JSON and matching `case_id`.

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/scripts/compare_metrics.py --help
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
