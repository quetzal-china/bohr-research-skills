# S03 — Fluorescence Microscopy Panels and Scale Bars

Reproducible, journal-compliant multi-panel fluorescence microscopy figure generator (`figure.svg`, `figure.pdf`, `figure.png`, and `figure_info.json`) built with Python stdlib, `numpy`, `Pillow`, and `matplotlib`.

## Highlights

- **Dual Metadata Support**: Parses OME-XML from TIFF tag 270 (XML namespaces, HTML entities like `&#181;`, `TiffData` IFD mapping, defaults `µm` and `16`-bit) as well as companion `.json` files with case-insensitive keys.
- **Channel Matching & Wavelength Ordering**: Matches channels by name across samples even when TIFF page orders differ, and sorts columns by ascending `EmissionWavelength`.
- **Uniform Linear LUT**: Pools all samples per channel to compute a single shared `[display_min, display_max]` satisfying `display_min <= median(pooled)` and `display_max >= p99(pooled)`, applied identically to grayscale panels and additive Merge.
- **Colorblind-Safe Merge**: Blue `< 490 nm`, Green `490–560 nm`, Magenta `560–640 nm`, Gray-White `≥ 640 nm` (omitted automatically when only 1 channel is present).
- **Exact Per-Sample Scale Bars**: Computed independently per sample using that sample's own `pixel_size_um`, length in `{1, 2, 5} × 10ⁿ` covering 8%–40% of image width, drawn as zero-stroke vector rectangles (< 0.1% geometric error), formatted with `µm` or `nm`.
- **Publication Typography & Geometry**: Finished width matches `width_cm`, all editable SVG text (`svg.fonttype = 'none'`) is strictly within 6–8 pt, native-resolution unresampled bitmaps preserve aspect ratio without cropping/flip/rotation.

## Usage

```sh
python -X utf8 skill/make_figure.py <input_dir> <output_dir>
```

## Verification

```sh
python -X utf8 tools/pack_check.py
pytest -v tests/test_s03.py
```
