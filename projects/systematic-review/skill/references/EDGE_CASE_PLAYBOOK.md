# Systematic Review Edge-Case Playbook

## 1. PRISMA-2020 Count Conservation
- Maintain exact conservation at every stage: `identified - duplicates_removed = screened`, `screened - title_abstract_excluded = full_text_assessed`, `full_text_assessed - full_text_excluded - pending = included`.
- Never merge `pending` / `awaiting_classification` records into `excluded`.

## 2. Multi-Report Single-Study Deduplication
- Separate **records** (database hits), **reports** (papers/preprints/conference abstracts), and **studies** (unique underlying cohorts/trials).
- Link companion reports under one canonical `study_id` to prevent double-counting participants or outcomes.

## 3. RoB-2 / ROBINS-I vs GRADE Certainty Alignment
- Ensure risk-of-bias judgements (`RoB-2` for RCTs, `ROBINS-I` for non-randomized studies) directly inform GRADE certainty downgrades (risk of bias, inconsistency, indirectness, imprecision, publication bias).
- Do not assign high certainty when serious or critical bias remains unaddressed.

## 4. Heterogeneity & Narrative-Synthesis Boundaries
- Do not pool studies meta-analytically when populations, interventions, comparators, or outcome definitions are materially non-comparable.
- Report narrative synthesis structured by direction of effect, study design, and risk of bias with verbatim locators.
