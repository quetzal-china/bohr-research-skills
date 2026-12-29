# Deck Revisions — R5 Final Edge-Case Playbook

| # | Trap | Symptom / Risk | Deterministic Guard |
|---|---|---|---|
| 1 | **Unclosed XML reviewer comment** | Native PPTX `comment*.xml` note addressed partially or skipped | Extract all `comment*.xml` items into a slide-to-reviewer closure matrix |
| 2 | **Text overflow / tiny font `<12pt`** | Dense edits shrink font below readable threshold or clip box | Flag `<12pt` runs in warn-first `audit_output.py`; split or condense slide |
| 3 | **2D shape overlap** | New callout/badge overlaps chart, table, or sibling text box | Run 2D non-background bounding-box overlap check after edits |
| 4 | **Visual hierarchy inversion** | Body text >= title font size breaks scannability | Verify title > section > body > caption size ordering on every slide |
