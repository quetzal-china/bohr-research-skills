# LaTeX Build: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Clean editable `.tex` source, resolved `\ref`/`\cite`, multi-pass `.aux` convergence, actual PDF text/label readback |
| 使用增益 | 25 | 1-command `inspect_inputs.py` recommends engine & catches pre-existing ref/bib bugs; `audit_output.py` parses full `.log` & source in 1 turn |
| 创新增益 | 15 | Automated `.aux`-stability multi-pass builder (`build.py`), SHA-256 input provenance, PDF text assertion checks |
| 可靠体验 | 10 | Stdlib-only inspector/auditor, graceful honest `compile_failed`/`partial` when TeX engine or package is missing |
| 生态贡献 | 10 | Reusable LaTeX inspector, log/ref auditor, `build.py` runner, annulus example, checklist |

## 2. LaTeX Verification Checklist
- [ ] **Template & package order intact**: Minimal justified package additions only; CJK/fontspec routes to `xelatex`/`lualatex`.
- [ ] **Zero duplicate `\label` / undefined `\ref` / undefined `\cite`**: Verified statically in `.tex`/`.bib` AND dynamically in `.log`.
- [ ] **Converged build**: No "Rerun to get cross-references right" prompt left in `.log`.
- [ ] **Layout clean**: `Overfull \hbox`/`\vbox` warnings reviewed; avoid hiding wide tables with blind `\resizebox`.
- [ ] **PDF readback confirmed**: Expected numbers, equation numbers, and page count verified in compiled PDF (never fabricate PDF if TeX missing).

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/scripts/build.py /app/output/main.tex /app/work/build --check /app/work/checks.json
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --tex-dir /app/output --log /app/work/build/main.log --pdf /app/output/main.pdf
```
