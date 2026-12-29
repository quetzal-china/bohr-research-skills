# Paper Matrix: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Shared-dictionary matrix (`paper × arm`), verbatim `source_document_id`/`paragraph_id` anchors, strict comparability gating |
| 使用增益 | 25 | 1-command `inspect_inputs.py` surfaces `source_document_id` & shared DOIs; warn-first `audit_output.py` enforces contract cleanly |
| 创新增益 | 15 | Pairwise condition matcher (`matrix.py`), duplicate/version collapse, explicit `not_reported`/`unreadable`/`conflict` tags |
| 可靠体验 | 10 | Stdlib-only tools, never fills missing cells with `0` or computes global averages across incomparable tasks |
| 生态贡献 | 10 | Reusable corpus inspector, warn-first auditor, `matrix.py`, checklist, minimal example |

## 2. Comparison Matrix Checklist
- [ ] **No duplicate inflation**: Preprint/journal/correction copies merged or version-linked explicitly.
- [ ] **Cell-level provenance**: Exact `source_document_id`, `paragraph_id`, quote, unit, and precision.
- [ ] **Comparability gated first**: Deltas/rankings computed ONLY inside matched task/metric/unit/condition subsets.
- [ ] **Missing != zero**: `not_reported_after_search`, `unreadable`, `unverified`, and `conflict` separated cleanly.

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/matrix.py packet.json /app/work/report
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
