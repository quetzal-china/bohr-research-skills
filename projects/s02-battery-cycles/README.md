# S02 · Battery Charge-Discharge & Cycling Performance Plots (`s02-battery-cycles`)

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.9%2B-55524C?style=flat-square&labelColor=141413" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/Offline%20Tests-6%20passed-2B5E4E?style=flat-square&labelColor=141413" alt="6 passed">
  <img src="https://img.shields.io/badge/Pack%20Check-PASS-2B5E4E?style=flat-square&labelColor=141413" alt="Pack Check PASS">
  <img src="https://img.shields.io/badge/Format-Nature%20Editable%20SVG-C85D3E?style=flat-square&labelColor=141413" alt="Nature Editable SVG">
</p>

> [!TIP]
> **Key Highlights**
> - **Instrument-Agnostic Cycler Ingestion**: Parses heterogeneous CSV exports from Neware, LAND, Arbin, BioLogic, and custom tables—supporting arbitrary column order, English/Chinese headers, embedded units (`mV`/`V`, `mAh`/`Ah`/`mA.h`, `mA`/`A`), and both single-column per-step and dual-column per-cycle capacities.
> - **Electrochemical Fidelity**: Excludes `Rest`/OCV segments, infers step polarity from current sign when step-type columns are absent, stitches `CC_Chg` + `CV_Chg` into continuous curves from `0 mAh g⁻¹`, and omits CE/retention points on incomplete cycles.
> - **Machine-Verifiable Nature SVG**: Exact `width_cm` (`8.3 cm` stacked / `17.1 cm` side-by-side), `svg.fonttype = 'none'`, Arial `5–7 pt`, CIELAB ΔE ≥ 26 palette, and deterministic `gid` tags (`chg-<n>`, `dchg-<n>`, `cyclabel-<n>`, `retention`, `ce`).

Publication-ready vector plotting tool for heterogeneous battery cycler exports (Neware, LAND, Arbin, BioLogic, and custom CSV tables). Converts raw long-format cycling data and a JSON plot specification into a Nature-formatted editable SVG (`figure.svg`) plus 300 DPI PNG preview (`figure.png`).

[Agent Skill Specification](skill/SKILL.md) · [Submission Overview](skill/SUBMISSION.md)

---

## Quickstart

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

---

## Key Features

- **Instrument-agnostic CSV ingestion**: handles UTF-8 (with/without BOM), arbitrary column ordering, extra columns, English and Chinese headers, embedded units (`(mV)`, `/V`, `[Ah]`, `/mA.h`, `(mA)`, etc.), single per-step capacity columns, and dual per-cycle charge/discharge capacity columns.
- **Electrochemical correctness**: strictly excludes `Rest`/OCV segments, infers charge/discharge/rest from current sign when no step-type column exists, stitches `CC_Chg` + `CV_Chg` into a single continuous curve starting at `0 mAh g⁻¹`, skips missing cycles with no residual labels, and omits CE or retention points on incomplete cycles.
- **Nature-compliant editable SVG**: `svg.fonttype = 'none'`, Arial font, `5–7 pt` text (superscripts exempted), exact `width_cm` (`8.3 cm` stacked / `17.1 cm` side-by-side), linear axes with physical units, non-overlapping out-of-frame legends with high-contrast colors (CIELAB ΔE ≥ 26), and deterministic `gid` tags (`chg-<n>`, `dchg-<n>`, `cyclabel-<n>`, `retention`, `ce`).

---

## Testing & Verification

```sh
python -X utf8 -B -m pytest -p no:cacheprovider -v tests/test_s02.py
python -X utf8 -B tools/pack_check.py
```

Dependencies: Python 3.9+, `matplotlib`, `numpy`, `pandas`, `scipy` (plus `pytest` for running tests).

| Check | Command | Verified Result |
|---|---|---|
| Automated regression suite | `python -X utf8 -B -m pytest -p no:cacheprovider -q tests/test_s02.py` | `6 passed, 1 skipped` (1 optional external example-pack test) |
| Bundle hygiene & AST import gate | `python -X utf8 -B tools/pack_check.py` | `PACK_CHECK PASS` (stdlib + scientific stack only) |
