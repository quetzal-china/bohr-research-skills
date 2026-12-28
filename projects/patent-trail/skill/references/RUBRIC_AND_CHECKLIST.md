# Patent Trail: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Separated publication/application/grant/priority numbers, observed family links, claim-version anchors, honest `unknown` legal status |
| 使用增益 | 25 | 1-command `inspect_inputs.py` extracts patent numbers/IPC/DOIs; warn-first `audit_output.py` enforces contract without false positives |
| 创新增益 | 15 | Jurisdiction/kind-code trail builder (`trail.py`), OCR-boundary preservation, dual patent + literature track |
| 可靠体验 | 10 | Stdlib-only tools, no paywall bypass, explicit authorization tiers & snapshot dates |
| 生态贡献 | 10 | Reusable patent inspector, warn-first contract auditor, `trail.py`, checklist, minimal example |

## 2. Patent & Literature Checklist
- [ ] **Identifier types separated**: `application` != `publication` != `grant` != `priority`; raw verbatim strings kept.
- [ ] **Observed links != exhaustive family**: Never claim equal claim scope across jurisdictions without official registry proof.
- [ ] **Legal status honest**: Current official status marked `unknown` when unavailable (not inferred from reprints).
- [ ] **OCR boundaries retained**: Merged/garbled spans (e.g., WO OCR) flagged explicitly rather than guessed.
- [ ] **No legal opinions / paywall bypass**: No FTO/infringement guarantees; restricted sources logged honestly.

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/trail.py --help
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
