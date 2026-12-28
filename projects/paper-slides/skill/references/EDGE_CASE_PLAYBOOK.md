# Paper Slides — R5 Final Edge-Case Playbook

| # | Trap | Symptom / Risk | Deterministic Guard |
|---|---|---|---|
| 1 | **Missing 5-pillar talk arc** | Jumping straight to plots without problem/method/results/limitations/takeaways | Verify all 5 pillars appear cleanly across slide titles/content |
| 2 | **Paper-to-slide numeric/figure drift** | Slide quotes rounded or wrong Table/Fig number vs source PDF | Ground Fig/Table IDs and key metrics directly against extracted PDF text |
| 3 | **Bullet & speaking-time overload** | >80 words/slide or dense paragraph blocks unreadable in a talk | Cap slide bullets to crisp scannable takeaways; move detail to speaker notes |
| 4 | **Clean geometry & readability** | Overlapping shapes or `<12pt` tiny labels | Check 2D shape overlap and minimum font size in warn-first `audit_output.py` |
