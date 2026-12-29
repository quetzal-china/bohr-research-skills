# Design Trial — R5 Final Edge-Case Playbook

| # | Trap | Symptom / Risk | Deterministic Guard |
|---|---|---|---|
| 1 | **Missing randomization / blinding** | Allocation bias or unmasked assessment skews primary outcome | Explicitly state randomization unit, allocation concealment, and blinding (or open-label mitigation) |
| 2 | **Carryover / batch confounding** | Crossover period lacks washout; treatment arm coincides with one batch/plate | Flag `crossover_carryover` and `batch_confounding` in `design_power.py`; block/stratify arms across batches |
| 3 | **Primary vs secondary endpoint drift** | Post-hoc endpoint swap or multiple primary tests without multiplicity control | Lock one primary endpoint, power calculation, and alpha adjustment before execution |
| 4 | **No stopping rule / safety trigger** | Adverse events or futility lack pre-declared halt criteria | Record interim futility/safety stopping rules and protocol step parameters |
