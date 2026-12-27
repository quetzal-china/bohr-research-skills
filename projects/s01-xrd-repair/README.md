# S01 XRD Figure Self-Checking and Repair Skill

Deterministic self-checking and in-place repair tool for two-panel XRD publication figures (`data.json` + `figure.svg` + `figure.png`).

## Usage

```bash
python -X utf8 skill/fix_figure.py <input_pack_dir> <output_dir>
```

Generates in `<output_dir>`:
- `figure.svg`: In-place repaired SVG preserving all valid curves, stick lines, canvas dimensions, and element IDs.
- `figure.png`: Re-exported 600 dpi PNG with exact physical width DPI metadata (`px_width / dpi == width_cm / 2.54`).
- `issues.json`: Exact list of detected and fixed issues (`[{"element", "problem", "fix"}]`), with zero false positives on clean figures.

## Validation

```bash
python -X utf8 -m pytest -v tests/test_s01.py
python -X utf8 tools/pack_check.py
```

To also run the official example pack test, set `S01_EXAMPLE_PACK_DIR` to the example pack directory before running `pytest`.
