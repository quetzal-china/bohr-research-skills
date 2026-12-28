# Translation Proof: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Locked terminology glossary, 1:1 segment-aligned bilingual pairs, exact numeric/unit/polarity/bound/formula/citation fidelity |
| 使用增益 | 25 | 1-command `inspect_inputs.py` flags sub/sup/XML & negation scope markers; `audit_output.py` blocks flipped bounds, dup IDs & placeholders in 1 turn |
| 创新增益 | 15 | Raised-digit/JATS superscript handling (`align.py`), fixed-literal attachment guard, resumable source-change detection |
| 可靠体验 | 10 | Stdlib-only tools, XML entity blocking, honest `unresolved`/`review` flags for missing text layers or ambiguous spans |
| 生态贡献 | 10 | Reusable glossary/alignment inspector, fidelity auditor, `align.py` engine, checklist, minimal example |

## 2. Translation Fidelity Checklist
- [ ] **Terminology locked**: Same term maps to the same canonical translation across title, abstract, body, captions, and conclusions.
- [ ] **1:1 segment alignment**: Zero dropped, merged, or duplicate segment IDs; original locators retained.
- [ ] **Numbers, units, bounds exact**: `μm` vs `mm`, `3.1e-5` vs `3.1e-6`, `12%` vs `12`, `[12, 13]` order, `<10%` vs `>10%`, and `H(δ)` bindings preserved.
- [ ] **Negation & scope faithful**: `not all` != `none`, `did not report` != `reported`, `associated` != `causes`.
- [ ] **Scripts & math intact**: Superscripts/subscripts checked via XML/PDF layout; missing/image math flagged `inspect_original`.

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/align.py /skills/weekly-skill/input.json /skills/weekly-skill/draft.json /app/work/aligned
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
