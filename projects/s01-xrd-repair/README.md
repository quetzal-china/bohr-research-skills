# S01 · XRD Figure Self-Checking and Repair (`s01-xrd-repair`)

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.10%2B-55524C?style=flat-square&labelColor=141413" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Offline%20Tests-50%20passed-2B5E4E?style=flat-square&labelColor=141413" alt="50 passed">
  <img src="https://img.shields.io/badge/Pack%20Check-PASS%20(7%20files)-2B5E4E?style=flat-square&labelColor=141413" alt="Pack Check PASS">
  <img src="https://img.shields.io/badge/Output-In--Place%20SVG%20%2B%20600%20DPI%20PNG-C85D3E?style=flat-square&labelColor=141413" alt="SVG + 600 DPI PNG">
</p>

> [!TIP]
> **Key Highlights**
> - **Lossless In-Place SVG Repair**: Preserves all valid diffraction curves, reference stick patterns, canvas dimensions, and element IDs while fixing peak labels, chemical formula subscripts, typography (`6–8 pt`), color consistency, x-tick alignment, and label collisions.
> - **118-Element Chemical Formula Parser**: Subscripts stoichiometric numbers (e.g., `In2O3`, `Co9S8`, `Na3V2(PO4)3`) while strictly protecting PDF/JCPDS card IDs (`PDF#71-2194`) and sample tags (`NCM811`, `P25`).
> - **Zero False Positives & Idempotency**: Re-running on a clean or already-repaired figure emits `issues.json == []`, and re-exports `figure.png` at 600 DPI with exact physical width metadata (`px_width / dpi == width_cm / 2.54`).

Deterministic self-checking and in-place repair tool for two-panel XRD publication figures (`data.json` + `figure.svg` + `figure.png`).

[Agent Skill Specification](skill/SKILL.md) · [Submission Overview](skill/SUBMISSION.md)

---

## Quickstart

```bash
python -X utf8 skill/fix_figure.py <input_pack_dir> <output_dir>
```

Generates in `<output_dir>`:
- `figure.svg`: In-place repaired SVG preserving all valid curves, stick lines, canvas dimensions, and element IDs.
- `figure.png`: Re-exported 600 dpi PNG with exact physical width DPI metadata (`px_width / dpi == width_cm / 2.54`).
- `issues.json`: Exact list of detected and fixed issues (`[{"element", "problem", "fix"}]`), with zero false positives on clean figures.

---

## Audit & Repair Capabilities

| Dimension | Deterministic Check & In-Place Repair |
|---|---|
| **Data & Coordinate Alignment** | Least-squares affine calibration (`x_svg <-> 2θ`) directly against `data.json["samples"][i]["two_theta"]` (with intensity-correlation fallback) to verify `xtick-a/b`, `plabel-{i}-{j}` (1-decimal accuracy & peak alignment), `name-{i}`, `legend-{i}`, `card-{i}`, and panel headers. |
| **Chemical Subscripts** | Case-sensitive 118-element lexical parser handling standard `<text>`, `<tspan dy>`, and matplotlib mathtext `<tspan x y>` (including XML comment nodes) while excluding `PDF#` / `JCPDS` card numbers and sample codes. |
| **Color Consistency** | Two-round majority vote aligning `curve-a{i}`, `curve-b{i}`, `name-{i}`, `leghandle-{i}`, `sticks-{i}`, and `card-{i}` (resolving 2v2 swap ambiguities without false positives on default black legend text). |
| **Collision Avoidance** | Single-pass color-tagged PyMuPDF tight ink bounding boxes detect text-curve, text-stick, text-text, legend-curve, and canvas-edge collisions and nudge labels locally without moving any curve or stick coordinates. |
| **PNG Resolution & Sync** | Detects missing/low DPI (`< 300`), physical width drift, aspect ratio mismatch, and SVG-PNG visual desync; re-exports crisp 600 dpi `figure.png`. |

---

## Verification

```bash
python -X utf8 -B -m pytest -p no:cacheprovider -v tests/test_s01.py
python -X utf8 -B tools/pack_check.py
```

To also run the official example pack test, set `S01_EXAMPLE_PACK_DIR` to the example pack directory before running `pytest`.

| Check | Command | Verified Result |
|---|---|---|
| Automated regression suite | `python -X utf8 -B -m pytest -p no:cacheprovider -q tests/test_s01.py` | `50 passed, 1 skipped` (1 optional `S01_EXAMPLE_PACK_DIR` test) |
| Bundle hygiene & size gate | `python -X utf8 -B tools/pack_check.py` | `[PASS]` (7 UTF-8 text files, 138.2 KB total) |
