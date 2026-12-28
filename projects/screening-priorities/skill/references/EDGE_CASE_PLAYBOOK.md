# Screening Priorities — R5 Final Edge-Case Playbook

| # | Trap | Symptom / Risk | Deterministic Guard |
|---|---|---|---|
| 1 | **Duplicate / preprint double-ranking** | Preprint and published journal version both occupy top-`k` slots | Deduplicate by DOI/title/preprint lineage before scoring in `score_screen.py` |
| 2 | **Untraceable PICO decision** | Record included/excluded without citing which PICO rule triggered | Attach explicit PICO criterion ID and rationale span to every record |
| 3 | **Unstable tie-breaking at cutoff `k`** | Arbitrary sort shifts top-`k` inclusion when scores tie near `k` | Flag boundary ties and report `k-1 / k / k+1` cutoff sensitivity |
| 4 | **Forced inclusion on borderline items** | Uncertain abstract forced into include/exclude instead of review queue | Route ambiguous abstracts to explicit `borderline/abstain` full-text check |
