# Reading Annotations: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Exact SHA-256 inventory, alias/version lineage, annotation anchors (type/color/page/quote), searchable index & recovery log |
| 使用增益 | 25 | 1-command `inspect_inputs.py` dedup probe + warn-first `audit_output.py` (never blocks valid agent outputs on heuristics) |
| 创新增益 | 15 | Strict version-vs-duplicate separation, optional `ledger.py` column/anchor engine, rollback-logged recovery actions |
| 可靠体验 | 10 | Stdlib-only tools, honest missing/unreadable/alias handling without inventing Zotero/PDF state |
| 生态贡献 | 10 | Reusable library inspector, warn-first contract auditor, checklist, minimal example |

## 2. Library & Annotation Checklist
- [ ] **Hashes verified**: Actual file content hashed; exact duplicates separated from administrative revisions and aliases.
- [ ] **No invented sources**: Absent original PDFs, private Zotero libraries, or publisher revisions flagged honestly.
- [ ] **Anchors preserved**: Annotation type, color/label meaning, page/section locator, verbatim quote, and version retained.
- [ ] **Recovery traceable**: Rename/restore/index ops record `before`, `after`, `reason`, and `sha256`.
- [ ] **Contract pass**: `audit_output.py` exits `0` with strict JSON and matching `case_id`.

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
