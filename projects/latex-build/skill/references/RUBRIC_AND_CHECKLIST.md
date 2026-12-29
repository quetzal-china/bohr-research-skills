# LaTeX Build: Rubric Mapping, Checklist & Worked Error-Recovery Playbook

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Clean editable `.tex` source, resolved `\ref`/`\cite`, multi-pass `.aux` convergence, actual PDF text/label readback |
| 使用增益 | 25 | 1-command `inspect_inputs.py` recommends engine & catches pre-existing ref/bib bugs; `audit_output.py` parses full `.log` & source in 1 turn |
| 创新增益 | 15 | Automated `.aux`-stability multi-pass builder (`build.py`), static graphics/package/special-char preflight, PDF text assertion checks |
| 可靠体验 | 10 | Stdlib-only inspector/auditor, graceful honest `compile_failed`/`partial` when TeX engine or package is missing |
| 生态贡献 | 10 | Reusable LaTeX inspector, log/ref/package auditor, `build.py` runner, annulus example, error-recovery playbook |

## 2. LaTeX Verification Checklist
- [ ] **Template & package order intact**: Minimal justified package additions only; CJK/`fontspec` routes to `xelatex`/`lualatex` (without `inputenc`); load `cleveref` after `hyperref`.
- [ ] **Special chars & graphics clean**: Escape `%`, `_`, `&` in prose/tables (`12.5\%`); verify every `\includegraphics{...}` target exists on disk.
- [ ] **Zero duplicate `\label` / undefined `\ref` / undefined `\cite`**: Verified statically in `.tex`/`.bib` AND dynamically in `.log`.
- [ ] **Converged build**: No "Rerun to get cross-references right" prompt left in `.log`.
- [ ] **Layout clean**: `Overfull \hbox`/`\vbox` and severe `Underfull (badness 10000)` warnings reviewed; fix wide tables with `tabularx`/`p{}` instead of blind `\resizebox`.
- [ ] **PDF readback confirmed**: Expected numbers, equation numbers, and page count verified in compiled PDF (never fabricate PDF if TeX missing).

## 3. Worked Error-Recovery Playbook
| Failure Pattern | Diagnostic Clue | Exact Recovery Action |
|---|---|---|
| CJK/fontspec fails on `pdflatex` | `! Package fontspec Error` or `engine_mismatch` | Switch engine to `xelatex`/`lualatex` and remove `\usepackage[utf8]{inputenc}` |
| Silent table/prose truncation | `12.5% compared to` drops tail of row (`bare_percent_hazard`) | Escape literal percent signs as `12.5\%` everywhere outside comments |
| Option clash / broken `\cref` | `! LaTeX Error: Option clash for package xcolor` or `package_load_order` | Deduplicate `\usepackage` options via `\PassOptionsToPackage` and move `cleveref` after `hyperref` |
| Unconverged `[?]` / `??` | `log_requests_rerun` or `??` in PDF text | Run `engine -> bibtex/biber -> engine -> engine` until `.aux` hash stabilizes |
| Wide table overflow | `Overfull \hbox (18.4pt too wide)` | Replace raw `l`/`c` text columns with `p{...}` or `tabularx` `X` columns + `booktabs` |

## 4. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/scripts/build.py /app/output/main.tex /app/work/build --check /app/work/checks.json
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --tex-dir /app/output --log /app/work/build/main.log --pdf /app/output/main.pdf
```
