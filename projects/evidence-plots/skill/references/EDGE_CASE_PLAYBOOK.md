# Edge-Case Playbook — Evidence Plots (R5 FINAL)

All checks in `scripts/audit_output.py` and `scripts/preflight_figure.py` are **warn-first** (exit `0` on plot/domain warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Edge Case | Trap | Resolution |
|---|---|---|
| Chart-type mismatch | Bar chart for paired/small-`n` distributions hiding bimodality or outliers; pie chart for >5 similar shares | Match encoding to data: scatter/strip + summary for small `n`, paired slopegraph for matched units, Cleveland dot/lollipop or sorted bars for categories. |
| Truncated bar axis / dual-y / log trap | Bar chart starting at nonzero baseline; unaligned dual-y axes creating fake crossings; log axis hiding `0` or negative values | Always start bars at `0`; prefer aligned stacked/faceted panels over dual-y; state log base and explicitly mark `0`/negative handling. |
| Colorblind / grayscale failure | Red-green palette with no shape/pattern/direct label redundancy | Use colorblind-safe palettes (Okabe-Ito / Viridis / blue-orange) paired with distinct markers, line styles, or direct end labels. |
| Undefined error bars & hidden `n` | Whiskers plotted without saying `SD`, `SEM`, or `95% CI`; missing per-group `n` | Label error-bar type + exact formula in caption and legend; show valid & total `n` per group (`n=1` cannot plot sample SD). |
| Silent missing-data bridging | Connecting line across explicit `NA` or large time gap | Use true numeric/date spacing and break line segments across missing points or gaps > `--max-gap`. |
| Figure-to-data / caption drift | Rounded table numbers disagree with plotted bar height or SVG mark lacks source row ID | Reconcile representative marks from raw CSV back to plotted coordinates and verify caption stats match plotted statistics exactly. |
