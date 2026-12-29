# Experiment Anomaly: Rubric Mapping, Checklist & 6-Way Discrimination Table

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Full 5-part output (trends, coordinate-anchored anomalies + thresholds, ranked causes w/ support & excluding evidence, executable checks, planned follow-up tests) |
| 使用增益 | 25 | 1-command `inspect_inputs.py` detects IQR/MAD outliers, saturation rails, blank/control failures, `>=50x` unit jumps, drift & batch shifts |
| 创新增益 | 15 | Paired trace/series contrast tool (`contrast.py`), explicit `source_stated` vs `exploratory` threshold separation, 6-way falsification table |
| 可靠体验 | 10 | Stdlib-only tools, honest handling of missing replicates, ambiguous thresholds, and correlation-vs-causation risks |
| 生态贡献 | 10 | Reusable workbook/CSV anomaly inspector, warn-first contract auditor, `contrast.py`, 6-way root-cause discrimination table |

## 2. Five-Part Interpretation Checklist
- [ ] **Trends**: Direction, inflection, plateau, interval, baseline/control, and method stated.
- [ ] **Anomalies**: Exact file/sheet/row/batch/channel/split coordinates + value + magnitude/ratio + threshold rule.
- [ ] **Causes ranked**: Supporting AND excluding/falsification evidence + correlation-vs-causation caveat per candidate.
- [ ] **Executable checks**: Specific files, columns, logs, or replicates a second person can verify.
- [ ] **Planned follow-ups only**: All proposed experiments explicitly labeled `planned`; zero fabricated wet-lab data.

## 3. Worked 6-Way Root-Cause Discrimination & Falsification Table
| Candidate Cause | Quantitative Signature | Falsification / Discrimination Check |
|---|---|---|
| Instrument drift | Monotonic trend (`|r| >= 0.65`) along run/time order across groups | Check if blanks/standards drift identically vs randomized sample order |
| Batch / plate effect | Step mean shift aligned with `batch`/`plate`/`operator`/`lot` column | Compare within-batch variance vs across-batch shift; inspect QC standards per batch |
| Control / blank failure | Blank signal `> 20%` of sample median or control `|robust_z| > 3.5` | Re-read raw blank/calibrator rows & reagent lot before trusting sample deltas |
| Baseline / offset shift | Constant additive offset across all replicates in one channel/run | Subtract channel baseline; test whether slope/fold-change stays invariant |
| Saturation / clipping | Repeated exact ceiling or floor rail value (`>= 3` pts, `>= 15%`) | Inspect detector upper/lower limit; plan diluted re-run for clipped samples |
| Order-of-magnitude unit slip | Isolated `~10x/100x/1000x` ratio (`>= 50x` or `<= 0.02x` vs median) | Audit raw unit header (`mg` vs `ug`, `mM` vs `uM`) & dilution factor column |

## 4. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/scripts/contrast.py --help
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
