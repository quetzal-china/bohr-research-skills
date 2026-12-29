---
name: sourced-latex-build
description: Edit source-grounded academic LaTeX with multi-pass TeX compile verification, compile-log diagnostics, reference convergence, overfull-box checks, and PDF readback provenance.
---

# Sourced LaTeX Build: Editable Source, Reproducible PDF

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract`, required `.tex`/`.bib`/`.pdf` artifact paths, and template rules — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early; deliver clean, editable `.tex` source (+ supporting files & compiled `.pdf` when TeX is available) into `/app/output/`.

## 1. Source Structure & Fidelity Rules
- **Preserve template & package discipline**: keep existing `.cls`/`.sty`, documentclass options, preamble order, section hierarchy, and `\input`/`\include` layout. Add only minimal packages justified by the task; never break existing cross-package ordering.
- **No silent value drift**: every equation symbol, table cell, unit, citation key, and numeric result must match the source materials. Use `siunitx` / upright units consistently where already used; avoid hiding wide-table overflow via blind `\resizebox` scaling when column wrapping (`p{}`, `tabularx`, `longtable`) solves it cleanly.
- **Reference integrity**: every `\ref`/`\eqref`/`\autoref` must resolve to an existing `\label`; every `\cite` must resolve to an existing `.bib` entry or `\bibitem` (zero fabricated citations).

## 2. Compile -> Log Audit -> Fix -> Convergence Loop
1. Detect the right engine (`xelatex`/`lualatex` for CJK/`fontspec`, `pdflatex` otherwise) and run sufficient passes (plus `bibtex`/`biber` when `.bib` is present) until `.aux` / references **converge** (no rerun prompt left).
2. Optional deterministic builder:
   `python /skills/weekly-skill/scripts/build.py /app/output/main.tex /app/work/build --check /app/work/checks.json` (see [CONTRACT.md](references/CONTRACT.md)).
3. **Never stop at the first error or ignore warnings**: parse the **entire `.log`** for fatal errors (`! `), missing files/packages/fonts, undefined references (`??`), undefined citations, duplicate labels, and `Overfull \hbox`/`\vbox` overflow.
4. **Verify actual PDF readback**: extract text (`pdftotext`/`pymupdf`) and confirm expected numbers, labels, equation numbers, and page count appear in the rendered PDF — do NOT assume "exit code 0" means "content right".
5. If TeX engine or a required `.cls`/font is missing, do NOT fabricate a PDF — keep clean editable `.tex`, record `partial`/`compile_failed` honestly, and list the exact missing dependency & manual command.

## 3. Direct-Output Audit & 1-Turn Self-Repair
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --tex-dir /app/output [--log /app/work/build/main.log] [--pdf /app/output/main.pdf]`
On exit code `1`, fix unresolved `\ref`/`\cite`, placeholders, fatal `.log` errors, invalid PDFs, or contract drift; review `warnings` for unbalanced math/environments (`$`/`\[`/`\begin`), unescaped `%`/`_`/`&`, missing `\includegraphics` assets, package load-order/option clashes (`cleveref` after `hyperref`, no `inputenc` with `xeCJK`/`fontspec`), CJK engine mismatch, rerun prompts, `Overfull`/severe `Underfull` boxes, or `??` in PDF text. See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
