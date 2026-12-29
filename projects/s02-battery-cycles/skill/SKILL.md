---
name: battery-cycles-plot
description: Generate Nature-compliant charge-discharge and cycling performance SVG figures from heterogeneous battery cycler CSV exports (Neware, LAND, Arbin, BioLogic) with automatic schema/unit parsing, CC+CV stitching, Rest exclusion, and strict SVG gid tagging.
---

# Battery Charge-Discharge & Cycling Performance Plots

Use the bundled `plot_cycles.py` script in this skill directory to convert raw long-format battery cycler CSV exports and a JSON plot specification into a publication-ready vector SVG (`figure.svg`, plus 300 DPI `figure.png`).

## Quick Usage

```sh
python -X utf8 plot_cycles.py <data.csv> <request.json> <output_dir>
```

Allowed runtime dependencies: Python stdlib + `matplotlib`, `numpy`, `pandas`, `scipy`.

## Request JSON Schema

```json
{
  "active_mass": 3.27,
  "active_mass_unit": "mg",
  "cycles": [1, 2, 5, 10, 50, 100],
  "retention_base_cycle": 1,
  "retention_of": "discharge",
  "coulombic_efficiency": "discharge/charge",
  "width_cm": 8.3
}
```

- `active_mass` + `active_mass_unit` (`mg` or `g`): converts raw capacity to specific capacity (`mAh g⁻¹`).
- `cycles`: requested cycle numbers for Panel (a). Missing cycles in the CSV are skipped without leaving residual curves or `cyclabel-<n>` labels.
- `retention_base_cycle` & `retention_of` (`discharge` or `charge`): computes capacity retention (`%`) only for cycles that actually contain the requested half-cycle.
- `coulombic_efficiency` (`discharge/charge` or `charge/discharge`): computes CE (`%`) only for complete cycles containing both valid charge and discharge half-cycles.
- `width_cm`: exact SVG figure width (`8.3` single-column vertical stack or `17.1` double-column side-by-side).

## Supported Instrument & CSV Variations

`plot_cycles.py` automatically normalizes UTF-8 (with or without BOM) CSVs from Neware, LAND, Arbin, BioLogic, and custom exports:

1. **Flexible column headers & order**: ignores extra columns (`Temp`, `Energy`, `Record ID`, etc.) and detects English/Chinese variants (`Cycle ID`, `Cycle_Index`, `cycle number`, `Cycle`, `循环号`, `Step Type`, `工步状态`, `Voltage`, `Ewe`, `Current`, `I`, `Capacity`, `Charge_Capacity`, `Discharge_Capacity`, `Q charge`, `Q discharge`, `充电容量`, `放电容量`).
2. **Embedded units**: parses `(mAh)`, `/mAh`, `[Ah]`, `/mA.h`, `(mV)`, `/V`, `(A)`, `[mA]` (including full-width parentheses) and converts to `V`, `A`, and `mAh`.
3. **Step classification**: prioritizes text `Step Type` labels (discharge checked before charge; `Rest`/`OCV`/`静置` strictly excluded); falls back to current sign (`I > 0` charge, `I < 0` discharge, `|I| ≈ 0` rest) when no step-type column exists or labels are ambiguous (`CC`/`CV`).
4. **Capacity modes & CC+CV stitching**: supports both single per-step capacity columns (auto-stitching `CC_Chg` + `CV_Chg` resets into one continuous curve starting at `0`) and dual per-cycle `Charge`/`Discharge` capacity columns.

## SVG & Nature Typography Contract

- `svg.fonttype = 'none'` so all text remains editable `<text>` (never paths), using `Arial` font at `5–7 pt` (`7.0 pt` panel letters, `6.5 pt` axis labels, `6.0 pt` ticks, `5.5 pt` legend; superscript `−1` exempted).
- Exact SVG `width` matches `width_cm` (no `bbox_inches='tight'` distortion), linear axes with physical quantities and units, and dynamic padded limits so every data point stays strictly inside the visible frame.
- Deterministic `gid` tagging for automated verification:
  - `chg-<n>` / `dchg-<n>`: one `Line2D` per existing charge/discharge half-cycle.
  - `cyclabel-<n>`: corresponding legend `<text>` for each plotted cycle using high-contrast categorical colors (CIELAB ΔE ≥ 26) placed outside the data axes so labels never overlap curves or text.
  - `retention` / `ce`: cycling performance point series on twin y-axes with line breaks over missing cycles.

## Pre-Delivery Verification

After running `plot_cycles.py`, verify:
1. `figure.svg` exists, root `width` equals `width_cm` in `pt`, and all `<text>` elements use `Arial` within `5–7 pt` (excluding superscripts).
2. Every existing requested cycle has its present `chg-<n>` / `dchg-<n>` and exact `cyclabel-<n>`, while missing cycles have zero residual elements.
3. Point counts in `retention` and `ce` exclude missing cycles and incomplete half-cycles, and all plotted points lie strictly within axis bounds.
