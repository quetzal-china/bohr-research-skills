# Figure Evidence Edge-Case Playbook

## 1. Dual-Y & Log-Axis Traps
- Check whether left and right y-axes use different scales, units, or zero baselines before reading correlation or relative height.
- On log-scaled axes (`log10`, `ln`), read gridlines multiplicatively (equal distance = equal ratio, not equal difference).

## 2. SD vs SEM vs 95% CI Error Bars
- Never treat error bars as interchangeable; verify whether the caption specifies SD, SEM, IQR, or 95% CI.
- Flag undefined error bars explicitly as `error_bar_type_unspecified` rather than guessing.

## 3. OCR Digit-Swap Verification
- Double-check visually similar digits (`0`/`O`, `1`/`l`/`I`, `3`/`8`, `5`/`6`, minus signs `−` vs hyphens `-`, and decimal separators) on dense axis ticks and bar labels.

## 4. Caption-vs-Axis-vs-Table Numeric Cross-Checks
- Reconcile headline numbers in the figure caption against plotted values, axis ranges, and companion tables.
- Report exact discrepancies with units and sample sizes (`n`), preserving unverified pixel estimates as approximate rather than exact.
