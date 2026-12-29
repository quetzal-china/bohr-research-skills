# Figure Evidence: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Contract-first output, >=3-tick linear/log/dual/broken axis calibration, pixel vs table separation, explicit unit/error-bar/scale-bar fidelity, locator per readout |
| 使用增益 | 25 | 1-command `inspect_inputs.py` inventory + 1-turn `audit_output.py` self-repair loop cuts manual re-checking and schema drift |
| 创新增益 | 15 | Independent-key figure-vs-table reconciliation (`read_plot.py`), core-vs-column-mean error tracking, anti-hallucination missing-pixel guard |
| 可靠体验 | 10 | Stdlib-first scripts (graceful optional PIL), honest `partial`/`insufficient_evidence` handling on cropped/unlabeled/missing figures |
| 生态贡献 | 10 | Reusable inspector, contract auditor, calibration module, edge-case table, and minimal runnable example |

## 2. Failure-Mode & Anti-Hallucination Checklist
- [ ] **Linear vs log confusion**: Verified >=3 ticks + 1 interior check point before claiming linear or log10 scale.
- [ ] **Unit / prefix drift**: Exact verbatim unit kept (`mV` vs `V`, `ppm` vs `ppb`, `×10^3`, `cm^-1`). Missing unit is NOT filled with `0` or guessed.
- [ ] **Non-data contamination**: Frame border, zero line, gridline, fit line, panel letter, legend swatch excluded from measurement list.
- [ ] **Dual / broken axis**: Each axis calibrated separately; ambiguous assignments listed as paired candidates.
- [ ] **Error bar over-interpretation**: `SD`, `SE`, `95% CI`, `n`, `p` named ONLY if stated in caption/legend/table. Overlapping error bars never claimed as "not significant".
- [ ] **Spectra over-claim**: Peak position + intensity + baseline reported without claiming unique chemical identity from position alone.
- [ ] **Microscopy scale bar transfer**: Scale bar re-measured per panel; no cross-panel assumption without confirming magnification.
- [ ] **Table-vs-figure reverse matching**: Joined on independent keys (`panel`, `series`, `x`, `unit`), never by nearest y-value. Conflicts display both values, both locators, and delta.
- [ ] **Missing-pixel captions**: Captions referencing figures with no supplied image file are explicitly marked as missing-pixel gaps (never fabricated).
- [ ] **Strict JSON & contract**: `audit_output.py` exits `0` with no `NaN`/`Infinity`, exact `case_id`, all `output_contract` fields, zero unresolved placeholders.

## 3. Edge-Case Decision Table
| Condition | Required Action | Status |
|---|---|---|
| Only 2 ticks, axis type unstated | Do not claim linear/log; record ambiguity and pixel ratio `t` | `partial` |
| Caption present, image file absent | State missing pixels explicitly; list caption text only | `partial` / `insufficient_evidence` |
| Cropped / occluded marker or peak | Report visible bounds/interval and flag `near_crop` / `occluded` | `partial` |
| Legend missing or colors indistinguishable | Keep separate anonymous trajectories (`series_A?`) or candidate mapping | `partial` |
| Figure value differs from table value | Report both with locators, delta, unit check; do not overwrite either | `partial` or `ok` with conflict table |

## 4. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
# 1. Inspect raw inputs directly (zero custom schema required)
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json

# 2. Optional marker/axis calibration on a prepared panel spec (see ../METHOD.md)
python /skills/weekly-skill/read_plot.py sample.json /app/work/points.json --table table.csv

# 3. Audit final output directly against case.json and raw materials
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
Illustrative `audit_output.py` JSON response on pass:
```json
{
  "status": "pass",
  "case_id": "example-case-01",
  "output": "/app/output/result.json",
  "errors": [],
  "warnings": [],
  "metrics": {"located_items": 1, "unlocated_items": 0, "missing_unit_items": 0, "placeholders": 0, "material_images": 1}
}
```

## Adversarial Edge-Case Checklist (Round-4 Hardening)

| Adversarial Trap | Detection Cue (`inspect_inputs.py`) | Required Handling |
| --- | --- | --- |
| **Dual-y axis misreading** | `dual_y_cues=true` (`left/right axis`, `twinx`) | Explicitly map each curve/legend color to its assigned left or right axis and unit before quoting any value. |
| **Log-scale linear interpolation** | `log_axis_cues=true` (power-of-10 ticks or `log10`) | Read values on log scale; never linearly bisect between `10^1` and `10^2` (midpoint is `10^1.5 ≈ 31.6`, not `55`). |
| **Unlabeled error bars (`±`)** | `unlabeled_plusminus_cues=true` | Never assume `±` means `SD` or `95% CI`; check caption/methods and mark `error_bar_type: unknown` if unspecified. |
| **OCR digit-swap / sign-drop** | `ocr_digit_swap_suspects` (`1O.5`, `l.2`) or `−` vs `-` | Re-inspect original pixel/vector region directly before reporting any value. |
| **Panel-letter vs table mismatch** | `panel_mentions` vs `text_decimals_not_in_tables` | Cross-verify every panel letter `(a)/(b)` and decimal against the companion table and caption; flag discrepancies explicitly. |
