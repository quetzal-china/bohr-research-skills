---
name: xrd-figure-repair
description: Self-check and repair publication XRD multi-panel SVG/PNG figure packs against data.json and journal formatting rules (width, 6-8 pt typography, chemical formula subscripts, color consistency, x-tick alignment, zero overlap, >=300 dpi PNG export).
---

# XRD Figure Self-Checking and Repair Skill

Audits and repairs matplotlib-generated two-panel XRD figure packs (`data.json`, `figure.svg`, `figure.png`) in place, preserving all valid curves, stick patterns, canvas dimensions, and element IDs.

## Quick Start

```bash
python -X utf8 skill/fix_figure.py <input_pack_dir> <output_dir>
```

Outputs written to `<output_dir>`:
- `figure.svg`: In-place repaired vector figure (curves, sticks, canvas size, and untouched IDs preserved).
- `figure.png`: Re-exported raster figure at 600 dpi (>= 300 dpi) with exact DPI metadata matching `width_cm`.
- `issues.json`: Structured list of detected and fixed defects (`[{"element", "problem", "fix"}]`), with zero false positives on clean figures.

## Audit & Repair Coverage

1. **Data Consistency (`data.json`)**:
   - Sample names in `name-{i}` and `legend-{i}`.
   - Reference card names and numbers in `card-{i}`.
   - Peak annotations `plabel-{i}-{j}` (1-decimal 2θ value and peak-top alignment).
   - Panel labels `panel-a` `(a)` and `panel-b` `(b)` (order and position).
   - Axis titles `xlabel-a/b` (`2θ (°)`) and `ylabel-a/b` (`Intensity (a.u.)`).
2. **Chemical Formula Subscripts**:
   - Case-sensitive 118-element parser subscripts stoichiometric numbers after elements or closing parentheses (e.g., `Co9S8`, `CoS1.097`, `LiNi0.5Mn1.5O4`, `In2O3`, `Na3V2(PO4)3`, `g-C3N4`).
   - Preserves card numbers (`PDF#71-2194`, `JCPDS ...`), temperatures/treatments (`TiO2-500`), and sample codes (`S1`, `P25`, `NCM811`) as normal baseline text.
   - Detects both missing subscripts and erroneous subscripts, supporting plain `<text>`, `<tspan dy>`, and matplotlib mathtext `<tspan x y>` inputs.
3. **Typography (6–8 pt)**:
   - Measures physical font size in points from `width` and `viewBox`; fixes main text outside `[6, 8]` pt while allowing smaller chemical subscripts (~0.7×).
4. **Color Consistency**:
   - Two-pass majority voting unifies colors across `curve-a{i}`, `curve-b{i}`, `name-{i}`, `leghandle-{i}`, `sticks-{i}`, and `card-{i}` (plus colored `legend-{i}` when applicable).
5. **X-Tick Alignment**:
   - Fits exact `x_svg <-> 2θ` affine mapping directly from SVG curve paths paired with `data.json`, correcting mismatched `xtick-a{k}` / `xtick-b{k}` labels or misaligned tick text.
6. **Overlap & Canvas Bounds**:
   - Color-tagged single-pass PyMuPDF tight-ink bounding box measurement detects and resolves text-curve, text-stick, text-text, legend-curve, axes-border, and canvas-edge collisions without moving any curve or stick coordinates.
7. **PNG Resolution & Sync**:
   - Checks input `figure.png` for missing file, missing/low DPI (< 300), wrong physical width (`px_width / dpi != width_cm / 2.54`), aspect distortion, or visual mismatch with `figure.svg`.

## Runtime Requirements

- Python 3.10+ with `numpy`, `scipy`, `matplotlib`, `Pillow`, `lxml`, `pymupdf` (offline, no external binaries).
