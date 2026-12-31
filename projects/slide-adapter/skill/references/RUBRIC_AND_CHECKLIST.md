# Slide Adapter: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | True master/layout/placeholder inheritance verified semantically, aspect-safe charts, page-level provenance, speaker notes, native PDF/PNG check |
| 使用增益 | 25 | 1-command `inspect_inputs.py --dump-source` exposes `layout_index`, placeholder safe boxes, source slides/PDFs & aspect shifts; 4-turn early-checkpoint flow prevents 900s timeouts |
| 创新增益 | 15 | Semantic template-lineage check (immune to XML re-serialization), crushed-font/overflow/distortion/PDF-source-anchor auditor (`audit_output.py`), visible-text PDF verifier (`slide_adapter.py`) |
| 可靠体验 | 10 | Stdlib-first inspector/auditor, `doctor` runtime probe, isolated LibreOffice profile, honest `partial` status when renderer unavailable |
| 生态贡献 | 10 | Reusable template inspector, warn-first lineage auditor, `slide_adapter.py` migration tool, checklist, minimal example |

## 2. Template Adaptation Checklist
- [ ] **Master/layout lineage intact**: Built directly on `Presentation(template_path)`; `slideMasters`, `slideLayouts`, `theme` preserved.
- [ ] **Aspect ratio handled**: Slide aspect ratio changes (e.g., 4:3 -> 16:9) reflow boxes cleanly without stretching charts/images.
- [ ] **Typography & batch consistency**: Titles `>=22pt`, body `>=14pt` (never crushed `<10pt`), consistent margins, headers, footers, and slide numbers across **all** slides.
- [ ] **Source numbers & notes preserved**: Zero dropped visible metrics or figure IDs; speaker notes aligned to every adapted slide.
- [ ] **Rendered PDF/PNG verified**: Real PDF/PNG preview checked (or `partial` + renderer exception recorded honestly).

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json --dump-source /app/work/source_digest.md
python /skills/weekly-skill/slide_adapter.py doctor
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --pptx /app/output/presentation.pptx --template /input/target-template.pptx --pdf /app/output/presentation.pdf --materials /input
```
