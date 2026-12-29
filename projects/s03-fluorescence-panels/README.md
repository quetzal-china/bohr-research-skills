# S03 · Fluorescence Microscopy Panels and Scale Bars (`s03-fluorescence-panels`)

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.10%2B-55524C?style=flat-square&labelColor=141413" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Offline%20Tests-7%20passed-2B5E4E?style=flat-square&labelColor=141413" alt="7 passed">
  <img src="https://img.shields.io/badge/Pack%20Check-PASS-2B5E4E?style=flat-square&labelColor=141413" alt="Pack Check PASS">
  <img src="https://img.shields.io/badge/Palette-Colorblind--Safe%20Merge-C85D3E?style=flat-square&labelColor=141413" alt="Colorblind-Safe Merge">
</p>

> [!TIP]
> **Key Highlights**
> - **Uniform Cross-Sample Linear LUT**: Pools all samples per channel to compute a single shared `[display_min, display_max]` (`display_min <= median`, `display_max >= p99`), applied identically to grayscale panels and additive Merge—preventing deceptive per-sample contrast stretching.
> - **Colorblind-Safe Additive Merge**: Maps wavelengths strictly to Blue (`< 490 nm`), Green (`490–560 nm`), Magenta (`560–640 nm`), and Gray-White (`≥ 640 nm`), automatically omitting Merge for single-channel stacks.
> - **Exact Per-Sample Vector Scale Bars**: Uses each sample's own `pixel_size_um` (from OME-XML tag 270 or companion `.json`) to draw zero-stroke vector rectangles (`< 0.1%` geometric error) at `{1, 2, 5} × 10ⁿ` covering 8%–40% of image width.

Reproducible, journal-compliant multi-panel fluorescence microscopy figure generator (`figure.svg`, `figure.pdf`, `figure.png`, and `figure_info.json`) built with Python stdlib, `numpy`, `Pillow`, and `matplotlib`.

[Agent Skill Specification](skill/SKILL.md) · [Submission Overview](skill/SUBMISSION.md)

---

## Quickstart

```sh
python -X utf8 skill/make_figure.py <input_dir> <output_dir>
```

Generates in `<output_dir>`:
- `figure.svg` & `figure.pdf`: Journal-width editable vector panels (`svg.fonttype = 'none'`, `6–8 pt` typography) embedding unresampled native-resolution bitmaps.
- `figure.png`: High-resolution raster preview.
- `figure_info.json`: Machine-readable audit record of channel order, shared LUT bounds, pixel sizes, and computed scale bar lengths.

---

## Highlights

- **Dual Metadata Support**: Parses OME-XML from TIFF tag 270 (XML namespaces, HTML entities like `&#181;`, `TiffData` IFD mapping, defaults `µm` and `16`-bit) as well as companion `.json` files with case-insensitive keys.
- **Channel Matching & Wavelength Ordering**: Matches channels by name across samples even when TIFF page orders differ, and sorts columns by ascending `EmissionWavelength`.
- **Uniform Linear LUT**: Pools all samples per channel to compute a single shared `[display_min, display_max]` satisfying `display_min <= median(pooled)` and `display_max >= p99(pooled)`, applied identically to grayscale panels and additive Merge.
- **Colorblind-Safe Merge**: Blue `< 490 nm`, Green `490–560 nm`, Magenta `560–640 nm`, Gray-White `≥ 640 nm` (omitted automatically when only 1 channel is present).
- **Exact Per-Sample Scale Bars**: Computed independently per sample using that sample's own `pixel_size_um`, length in `{1, 2, 5} × 10ⁿ` covering 8%–40% of image width, drawn as zero-stroke vector rectangles (`< 0.1%` geometric error), formatted with `µm` or `nm`.
- **Publication Typography & Geometry**: Finished width matches `width_cm`, all editable SVG text (`svg.fonttype = 'none'`) is strictly within `6–8 pt`, native-resolution unresampled bitmaps preserve aspect ratio without cropping/flip/rotation.

---

## Verification

```sh
python -X utf8 -B tools/pack_check.py
python -X utf8 -B -m pytest -p no:cacheprovider -v tests/test_s03.py
```

| Check | Command | Verified Result |
|---|---|---|
| Automated regression suite | `python -X utf8 -B -m pytest -p no:cacheprovider -q tests/test_s03.py` | `7 passed, 1 skipped` (1 optional external example-pack test) |
| Bundle hygiene & forbidden-import gate | `python -X utf8 -B tools/pack_check.py` | `PACK_CHECK PASS` (no `cv2`/`tifffile`/`skimage`) |
