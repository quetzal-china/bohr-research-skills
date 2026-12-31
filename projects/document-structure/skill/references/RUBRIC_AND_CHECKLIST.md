# Document Structure: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Page/block/bbox anchors, multi-column reading order, cross-page header/footer suppression, section tree, merged & continued tables, formula symbols |
| 使用增益 | 25 | 1-command `inspect_inputs.py --extract-dir` outputs inventory + compact summary + reading-order text + full structure JSON in Turn 1; 4-turn early-checkpoint flow prevents timeouts |
| 创新增益 | 15 | Geometry-based band/column reading-order engine with cross-page repeating chrome filtering, `rowspan`/`colspan` & continued-table linking, and time-budgeted table extraction |
| 可靠体验 | 10 | Stdlib-first tools (PyMuPDF/Poppler optional), warn-first `audit_output.py`, honest scanned/garbled/encrypted PDF handling |
| 生态贡献 | 10 | Reusable PDF inspector, `layout.py` engine, warn-first contract auditor, checklist, edge-case playbook, minimal example |

## 2. Research PDF Parsing Checklist
- [ ] **Reading order clean**: Full-width bands separated from columns; left column read completely before right column.
- [ ] **Chrome separated**: Repeating headers, footers, and page numbers NOT merged into body prose.
- [ ] **Tables preserved**: Merged cells (`rowspan`/`colspan`), multi-row headers, units, footnotes, and cross-page continuations linked explicitly.
- [ ] **Math/symbols intact**: Sub/superscripts, Greek letters, and minus signs checked against visual page where suspicious.
- [ ] **Gaps honest**: Encrypted, scanned/empty text-layer, or garbled-font spans explicitly marked (never guessed).
- [ ] **Early checkpoint & audit**: Valid `/app/output/result.json` saved early and verified with `audit_output.py` (`status == "pass"`).

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json --extract-dir /app/work/parsed
python /skills/weekly-skill/layout.py --engine pymupdf --overwrite --render-flagged /app/work/renders --max-renders 6 /input/paper.pdf /app/work/blocks.json
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
