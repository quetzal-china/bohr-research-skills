---
name: figure-evidence
description: Inspect scientific figures, axes, error bars, spectra, microscopy scale bars, multi-panel captions, and source tables; produce contract-compliant, pixel- and table-grounded readouts with explicit uncertainty and missing-pixel gaps.
---

# Figure Evidence: Read What Is Actually Plotted

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id` and exact `output_contract` keys, types, enums, and paths — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then refine and overwrite cleanly.
4. **Scope rule**: Read every supplied image and every supplied table/text file. Figures cited only by caption with NO image pixels MUST be listed as missing-pixel gaps — **never** fabricate or interpolate absent plots.

## 1. Visual Calibration Protocol
Read the full image first; map zoomed crops back to original top-left `(x, y)` pixels.
- **Ignore non-data elements**: borders, gridlines, legend boxes, panel letters, fit/reference curves, annotations, zero lines.
- **Axis type (>= 3 ticks required, verify >= 1 interior tick)**:
  - **Linear**: `t=(p-p0)/(p1-p0)`, `v=v0+t*(v1-v0)`.
  - **Log10**: check positive ticks & decade spacing; `log10(v)=log10(v0)+t*(log10(v1)-log10(v0))`, `v=10**log10(v)`. Watch `\u2212` minus & `10^k`.
  - **Dual / broken axes**: calibrate each separately; list candidate assignments when ambiguous.
  - **Units**: preserve exact prefix (`mV`/`V`, `µM`/`mM`, `nm`/`µm`, `×10^3`, `%`/fraction, normalization). Never turn missing units into `0`.
- **Series tracking**: bind via verbatim legend + color + marker + linestyle; trace crossings from separated segments.

## 2. Figure-Type Decision Trees
- **Scatter / line / kinetics**: use `read_plot.py` ([METHOD.md](METHOD.md)) for solid-marker extraction; read sparse/table values directly. Tag each value as `direct_table_value`, `direct_pixel_readout`, `visual_estimate`, or `derived_calculation`.
- **Spectra**: record axis direction, baseline, peak position/intensity/FWHM (ranges for plateaus), and overlap zones. Do not infer unique composition from peak position alone.
- **Statistical plots**: verify bar baseline, stacked deltas, box/whisker/cap definitions, reference group, brackets. Name `SD`/`SE`/`95% CI`/`n`/`p` **only** when stated; overlapping error bars never prove/disprove significance.
- **Microscopy**: calibrate each panel against its **own** scale bar; record dimensions and ROI bounds.
- **Tables & reconciliation**: keep original headers, merged labels, footnotes, missing tokens (`NA`/`ND`/`-`), and sig figs. **Join figure vs table on independent keys** (`panel`, `series`, `x`, `unit`) — never match by nearest y-value. On conflict, report **both** values, locators, delta, and unit check without overwriting either.

## 3. Honesty & Anti-Hallucination
- Separate observed image features, verbatim table/text reports, computed values, and conditional inferences.
- Never claim causality/significance without test output, nor decimals beyond pixel resolution (quote `±` step).
- Keep `status` honest (`ok`/`partial`/`insufficient_evidence` or contract enum) with exact human-review handoffs.

## 4. Audit & 1-Turn Self-Repair
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
On exit code `1`, fix every item in `errors` and re-run until `0`. See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
