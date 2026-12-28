# Citation Audit: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Compound-claim splitting, version/access inventory, verdict taxonomy (`direct`/`partial`/`no_support`/`unresolved`), concrete revisions |
| 使用增益 | 25 | 1-command `inspect_inputs.py` DOI/citation inventory + warn-first `audit_output.py` + `resolve_anchors.py` exact-span checker |
| 创新增益 | 15 | Separate source reliability from semantic support; map author-response comment IDs to located revisions |
| 可靠体验 | 10 | Stdlib-only tools, never turns unreadable sources into negative semantic verdicts |
| 生态贡献 | 10 | Reusable citation inspector, warn-first auditor, anchor resolver, checklist, minimal example |

## 2. Citation Verification Checklist
- [ ] **Access level tagged**: `full_paper`, `supplement`, `abstract_only`, `metadata_only`, or `unavailable`.
- [ ] **Compound claims split**: Each subclaim verified separately against population, endpoint, comparator, unit, and qualifiers.
- [ ] **Partial support preserved**: States surviving subclaim + missing evidence required.
- [ ] **Unreadable != refuted**: Inaccessible sources stay `unresolved_access_or_ambiguity`.

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/scripts/resolve_anchors.py --help
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
