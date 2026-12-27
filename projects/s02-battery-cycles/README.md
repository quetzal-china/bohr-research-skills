# Battery Charge-Discharge & Cycling Performance Plots (`s02-battery-cycles`)

Publication-ready vector plotting tool for heterogeneous battery cycler exports (Neware, LAND, Arbin, BioLogic, and custom CSV tables). Converts raw long-format cycling data and a JSON plot specification into a Nature-formatted editable SVG (`figure.svg`) plus 300 DPI PNG preview (`figure.png`).

## Usage

```sh
python -X utf8 skill/plot_cycles.py <data.csv> <request.json> <output_dir>
```

### Request Specification (`request.json`)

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

## Key Features

- **Instrument-agnostic CSV ingestion**: handles UTF-8 (with/without BOM), arbitrary column ordering, extra columns, English and Chinese headers, embedded units (`(mV)`, `/V`, `[Ah]`, `/mA.h`, `(mA)`, etc.), single per-step capacity columns, and dual per-cycle charge/discharge capacity columns.
- **Electrochemical correctness**: strictly excludes `Rest`/OCV segments, infers charge/discharge/rest from current sign when no step-type column exists, stitches `CC_Chg` + `CV_Chg` into a single continuous curve starting at `0 mAh g⁻¹`, skips missing cycles with no residual labels, and omits CE or retention points on incomplete cycles.
- **Nature-compliant editable SVG**: `svg.fonttype = 'none'`, Arial font, `5–7 pt` text (superscripts exempted), exact `width_cm` (`8.3 cm` stacked / `17.1 cm` side-by-side), linear axes with physical units, non-overlapping out-of-frame legends with high-contrast colors (CIELAB ΔE ≥ 26), and deterministic `gid` tags (`chg-<n>`, `dchg-<n>`, `cyclabel-<n>`, `retention`, `ce`).

## Testing & Verification

```sh
python -X utf8 -m pytest -v tests/test_s02.py
python -X utf8 tools/pack_check.py
```

Dependencies: Python 3.9+, `matplotlib`, `numpy`, `pandas`, `scipy` (plus `pytest` for running tests).
