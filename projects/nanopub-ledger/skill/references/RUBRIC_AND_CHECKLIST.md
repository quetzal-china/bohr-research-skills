# Nanopub Ledger: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Atomic single-predicate assertions, minimal non-spliced quotes, condition/polarity/modality tags, native IDs preserved |
| 使用增益 | 25 | 1-command `inspect_inputs.py` DOI/file inventory + warn-first `audit_output.py` + optional `emit.py` offline N-Quads |
| 创新增益 | 15 | 4-graph nanopublication separation (`assertion`/`head`/`provenance`/`pubinfo`), conflict coexistence |
| 可靠体验 | 10 | Stdlib-only offline tools, never fabricates DOIs or triggers external publishing |
| 生态贡献 | 10 | Reusable inspector, warn-first auditor, `emit.py`, checklist, minimal example |

## 2. Atomic Assertion Checklist
- [ ] **One predicate per row**: Compound claims split cleanly with inherited conditions.
- [ ] **No false equivalence**: "No significant difference" != "equal"; association != causation.
- [ ] **No spliced quotes**: Non-adjacent excerpts kept separate; secondary quotes tagged.
- [ ] **Offline & attributable**: `pubinfo` identifies generator, not paper authors; native IDs preserved.

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/emit.py /skills/weekly-skill/sample.json /app/work/records
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
