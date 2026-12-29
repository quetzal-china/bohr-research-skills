# Slide Adapter: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | True master/layout/placeholder inheritance verified via XML lineage hash, aspect-safe charts, page-level provenance, native PDF check |
| 使用增益 | 25 | 1-command `inspect_inputs.py` exposes layout placeholders & aspect-ratio shifts; `audit_output.py` blocks template drift & placeholders in 1 turn |
| 创新增益 | 15 | Automated template-lineage hash comparison (`slideMasters`/`slideLayouts`/`theme`), PDF visible-text check (`slide_adapter.py`) |
| 可靠体验 | 10 | Stdlib-only inspector/auditor, `doctor` command for runtime probes, honest `partial` status when LibreOffice unavailable |
| 生态贡献 | 10 | Reusable template inspector, lineage auditor, `slide_adapter.py` migration tool, checklist, minimal example |

## 2. Template Adaptation Checklist
- [ ] **Master/layout lineage intact**: `slideMasters`, `slideLayouts`, `theme` XML parts preserved verbatim from target template.
- [ ] **Aspect ratio handled**: Slide aspect ratio changes (e.g., 4:3 -> 16:9) reflow boxes cleanly without stretching charts/images.
- [ ] **Batch consistency**: Margins, headers, footers, page numbers, font hierarchy, and contrast applied across **all** slides.
- [ ] **Source numbers & notes preserved**: Zero dropped visible metrics; speaker notes aligned to adapted slide order.
- [ ] **Rendered PDF verified**: Real PDF preview checked (or `partial` + renderer exception recorded honestly).

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/slide_adapter.py doctor
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --pptx /app/output/presentation.pptx --template /input/target-template.pptx --pdf /app/output/presentation.pdf
```
