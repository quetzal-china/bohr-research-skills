---
name: research-evidence-plots
description: Generate editable scientific vector plots from real data with per-mark source provenance, honest missing-data gaps, sample sizes, explicit SD/SE/CI definitions, and visual export verification.
---

# Research Evidence Plots: Honest Marks, Verified Sources

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, data dictionary, and actual files. Preserve `case_id`, exact `output_contract` fields/types/enums, and required chart/code/caption paths — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early; write actual editable figure(s) (`.svg`/`.pdf`/`.png`), plotting code, caption, and source provenance into `/app/output/`.

## 1. Data Integrity & Visual Encoding Rules
- Keep original row/record keys (`source_id` or physical line), units, missing codes (`NA`/`N/A`/blank), duplicates, and read-only SQL queries if applicable. Aggregate **only** when authorized; state whether `n` counts rows, pairs, or independent replicates.
- **Time series**: use true spacing (never compress unequal dates); break lines across explicit missingness or gaps > threshold (`--max-gap`); never impute silently.
- **Correlation**: scatter plot using valid paired rows (report excluded count); pair color with shape/facet/direct label for colorblind & grayscale legibility. Distinguish trend from causation.
- **Group comparisons**: show per-group valid & total `n` and exact error-bar definition (`SD` = spread, `SE` = mean precision, `CI` = interval method). Empty group = no data; `n=1` cannot compute sample SD. Start bars at zero; use log axis/facets for multi-order ranges. Significance brackets **only** when backed by authorized statistical output.
- **Matrices / multivariate**: match axis scales across facets (or label differing scales + colorbars + missing color explicitly); check coverage before claiming higher density.

## 2. Optional Vector Builder (`plot.py`, Stdlib-Only)
`python3 -B /skills/weekly-skill/plot.py /app/work/plot.csv /app/work/figure1 --mode group --x treatment --y response --key source_id --xlabel Treatment --ylabel 'Response (mV)' --title 'Observed response' --width-mm 180`
- Modes: `--mode time` (`--time-type numeric` or ISO date, `--max-gap`, `--series` up to 4, optional `--aggregate mean`), scatter (two numeric cols), and `group` (mean ± 1 sample SD).
- Outputs editable `figure.svg` + `evidence.json` mapping every SVG mark ID to source rows, scale ticks, offsets, and counts. For CI/paired/complex panels, write a reproducible script preserving the same per-mark provenance.

## 3. Preflight, Render & Warn-First Audit
Run publication preflight on the SVG (`units`, truncated bar axis, red+green colorblind pairing, error-bar/`n` cues, CSV overlap):
`python /skills/weekly-skill/scripts/preflight_figure.py /app/output/figure.svg --data /input/data.csv --out /app/work/preflight.json`
Spot-check representative marks, caption-to-plot stat agreement, and font embedding/clipping on rendered export (PDF/PNG if tools exist).
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Domain/plot checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) and [EDGE_CASE_PLAYBOOK.md](references/EDGE_CASE_PLAYBOOK.md).
