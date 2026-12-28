# LaTeX Build — R5 Final Edge-Case Playbook

| # | Trap | Symptom / Risk | Deterministic Guard |
|---|---|---|---|
| 1 | **Unresolved `??` refs/cites** | Single-pass build leaves `??` or `log_requests_rerun` | Run `engine -> bibtex/biber -> engine -> engine` until `.aux` converges |
| 2 | **Unescaped `%`, `_`, `&`** | `15% text` silently truncates line; `_`/`&` breaks prose | Escape as `\%`, `\_`, `\&` outside comments/math/tabular |
| 3 | **Missing `\includegraphics` asset** | Typo or wrong `\graphicspath` breaks figure load | Verify every referenced asset exists on disk (including extensionless lookup) |
| 4 | **Package order / option clash** | `inputenc`+`xeCJK`, `cleveref` before `hyperref`, conflicting `xcolor` opts | Remove `inputenc` on XeTeX/LuaTeX; load `cleveref` after `hyperref`; deduplicate options |
| 5 | **Severe Overfull / Underfull logs** | `Overfull \hbox` or `Underfull (badness 10000)` clips tables/lines | Use `tabularx`/`p{}` instead of blind `\resizebox`; remove stray `\\` |
