# Data Cleaning — R5 Final Edge-Case Playbook

| # | Trap | Symptom / Risk | Deterministic Guard |
|---|---|---|---|
| 1 | **Mixed locale decimals** | EU `1.234,5` misparsed as `1.234` or string | Flag mixed decimal conventions in `diff_clean.py`; preserve raw string alongside normalized value |
| 2 | **Excel serial dates & sentinels** | `45292` left as integer; `-999`/`NA`/`blank` silently averaged | Decode 1900-epoch Excel serials with preview; normalize sentinel tokens to explicit missing |
| 3 | **Unit-suffixed numbers** | `"12.5 mg"` stripped without converting to target unit | Separate numeric value and unit token; record conversion factor |
| 4 | **Silent row drops & key collisions** | Trimmed-whitespace or case-only key merge drops rows silently | Report exact `row_conservation_ledger` (`input = kept + dropped + merged`) and collision log |
