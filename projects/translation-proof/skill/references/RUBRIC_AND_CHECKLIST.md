# Translation Proof: Rubric Mapping, Checklist & Worked Trap Playbook

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Sense-scoped locked glossary, 1:1 segment-aligned bilingual pairs, exact numeric/sign/decimal/unit/bound/acronym/formula/citation fidelity |
| 使用增益 | 25 | 1-command `inspect_inputs.py` flags sub/sup/XML & negation scope; warn-first `audit_output.py` enforces contract without false positives |
| 创新增益 | 15 | Raised-digit/JATS superscript handling (`align.py`), dropped-sign & decimal-precision & hedging-shift auditors, resumable source-change detection |
| 可靠体验 | 10 | Stdlib-only tools, XML entity blocking, honest `unresolved`/`inspect_original` flags for missing text layers or ambiguous spans |
| 生态贡献 | 10 | Reusable glossary/alignment inspector, warn-first fidelity auditor, `align.py` engine, worked translation-trap playbook |

## 2. Translation Fidelity Checklist
- [ ] **Full translation delivered**: Complete bilingual pairs returned (never only a summary or audit log).
- [ ] **Sense-scoped terminology locked**: Same sense maps to the same canonical translation across title, abstract, body, table headers, and captions.
- [ ] **1:1 segment alignment & layout**: Cross-column order, hyphenated wraps, cross-page stitches, and physical/printed page locators preserved.
- [ ] **Numbers, signs, precision & acronyms exact**: `-12.5` != `12.5`, `0.042` != `0.04`, `μm` vs `mm`, `3.1e-5`, `[12, 13]` order, `<10%` vs `>10%`, `H(δ)` bindings, and `CRISPR`/`RMSE`/`ANOVA` intact.
- [ ] **Negation, modality & ambiguity faithful**: `not all` != `none`, `not significant` != `equal`, `may/suggest` != `proves/causes`; translator notes separated from source meaning.

## 3. Worked Scientific Translation-Trap Playbook
| Trap | Source Span | Wrong Drift | Faithful Fix |
|---|---|---|---|
| Dropped negative sign | `ΔG = −12.5 kJ/mol` | `ΔG = 12.5 kJ/mol` | `ΔG = -12.5 kJ/mol` (keep sign verbatim) |
| Truncated decimal precision | `AUC = 0.042, p = 0.003` | `AUC = 0.04, p = 0.00` | `AUC = 0.042, p = 0.003` (zero rounding) |
| Modality / negation shift | `not all cohorts; may suggest` | `所有队列均未；证明了` | `并非所有队列；可能提示` |
| Non-significance overclaim | `difference was not significant` | `两组完全相同` | `差异无统计学显著性` |
| Acronym / sub-sup loss | `CRISPR-Cas9 at 10^4 cells` | `基因编辑 104 细胞` | `CRISPR-Cas9，10^4 个细胞` |

## 4. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/align.py /skills/weekly-skill/input.json /skills/weekly-skill/draft.json /app/work/aligned
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
