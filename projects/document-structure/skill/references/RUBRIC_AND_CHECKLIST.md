# Document Structure: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Page/block/bbox anchors, multi-column reading order, header/footer suppression, section tree, complex/continued tables, formula symbols |
| 使用增益 | 25 | 1-command `inspect_inputs.py` flags encrypted/low-text/mojibake PDFs; warn-first `audit_output.py` enforces contract without false positives |
| 创新增益 | 15 | Optional `layout.py` geometry-based band/column reading-order engine kept decoupled from contract schema |
| 可靠体验 | 10 | Stdlib-first tools (optional PyMuPDF), honest scanned/garbled/encrypted PDF handling |
| 生态贡献 | 10 | Reusable PDF inspector, warn-first contract auditor, `layout.py`, checklist, minimal example |

## 2. Research PDF Parsing Checklist
- [ ] **Reading order clean**: Full-width bands separated from columns; left column read completely before right column.
- [ ] **Chrome separated**: Repeating headers, footers, and page numbers NOT merged into body prose.
- [ ] **Tables preserved**: Merged cells, multi-row headers, units, footnotes, and cross-page continuations linked explicitly.
- [ ] **Math/symbols intact**: Sub/superscripts, Greek letters, and minus signs checked against visual page where suspicious.
- [ ] **Gaps honest**: Encrypted, scanned/empty text-layer, or garbled-font spans explicitly marked (never guessed).

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/layout.py --help
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
