# Search Coverage Edge-Case Playbook

## 1. Boolean Precedence & Parentheses
- Always parenthesize `OR` groups before combining with `AND` (`(A OR B) AND C`, never `A OR B AND C`).
- Verify `NOT` exclusions do not accidentally remove eligible records that mention a comparator or excluded population in context.

## 2. MeSH Explosion vs Free-Text
- Pair controlled vocabulary (MeSH/Emtree terms, noting whether exploded) with free-text title/abstract synonyms and acronyms.
- Watch for unexploded narrow terms, spelling variants (US/UK), and hyphenation differences.

## 3. Date, Language & Grey-Lit Blind Spots
- Explicitly document date cutoffs, timezone/indexing lag, and language filters that may bias recall.
- Flag missing grey-literature sources (preprints, conference proceedings, theses, trial registries) when relevant to the review question.

## 4. Capture-Recapture & Sensitivity Bounds
- When estimating missed studies from overlapping databases, report the exact overlap matrix and distinguish observed recall from model-estimated completeness.
- Always treat reference-set misses as concrete recall failures to diagnose (term gap, field restriction, or database omission), never hand-wave them.
