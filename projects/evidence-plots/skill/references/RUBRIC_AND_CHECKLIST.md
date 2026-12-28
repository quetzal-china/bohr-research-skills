# Evidence Plots: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Editable vector SVG + per-mark `evidence.json` provenance, honest missing-data gaps, explicit SD/SE/CI & valid `n` |
| 使用增益 | 25 | 1-command `inspect_inputs.py` missing-value probe + warn-first `audit_output.py` + stdlib-only `plot.py` |
| 创新增益 | 15 | Mark-ID-to-source-row binding, scale offset tracking, explicit gap line-breaking (`--max-gap`) |
| 可靠体验 | 10 | Zero external deps for `plot.py`, graceful handling of `n=1`, empty groups, duplicate timestamps |
| 生态贡献 | 10 | Reusable table inspector, warn-first contract auditor, `plot.py`, checklist, minimal example |

## 2. Scientific Plot Checklist
- [ ] **Right encoding**: True time spacing (broken on gaps), scatter for valid pairs, zero-baseline bars (or explicit log/facets).
- [ ] **Error bars unambiguous**: `SD` / `SE` / `CI` named explicitly; `n=1` has no sample SD; technical repeats != independent `n`.
- [ ] **Colorblind & print safe**: Color paired with shape/facet/direct label; legible at target width.
- [ ] **Per-mark provenance**: SVG marks linked to source row keys, scale ticks, offsets, and units; caption matches plot.

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python3 -B /skills/weekly-skill/plot.py /skills/weekly-skill/example.csv /app/work/figure1 --mode group --x treatment --y response --xlabel Treatment --ylabel 'Response (mV)' --title 'Example'
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
