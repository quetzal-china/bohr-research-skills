# Screening Priorities: Rubric, Decision Tables & Anti-Omission Checklist

## 1. Role Discrimination Decision Table (Anti-Keyword-Match Trap)

| Paper Role in Text | Example Pattern | Screening Verdict |
|---|---|---|
| Primary target system / empirical study | Paper designs, evaluates, or submits a system for the target task/population | **Priority Include** (rank by directness & evidence completeness) |
| Uses topic as auxiliary feature/tool only | "We use quality estimation scores to filter training data for NMT" | **Borderline / Exclude** (unless protocol explicitly includes downstream uses) |
| Cites topic only as baseline/related work | Mentioned in Intro/Related Work only, not evaluated as primary question | **Exclude** with verbatim counter-evidence |
| Shared-task overview / survey / commentary | Summarizes participating systems without primary empirical data | Separate bucket (`overview`/`background`) per protocol |
| Missing abstract / restricted fulltext / suspected preprint-journal link | Required criterion cannot be confirmed from visible fields | **Needs Review / Borderline** — never hard-exclude without counter-evidence |

## 2. Conservation & Adjudication Checklist
1. `raw_candidates == representatives + exact_duplicate_aliases` (zero silent drops).
2. `representatives == sum(all_tier_counts)` (mutually exclusive tiers: include / borderline / exclude).
3. Every candidate keeps its original raw ID, verbatim title, identifiers, and source locator.
4. Exact duplicates share one representative and inherit ALL reviewer annotations; preprints vs journal editions remain linked, not silently deleted.
5. Reading budget `k`: explicitly explain rank order, ties at `k`, and just-outside-`k` candidates whose status could flip with one missing piece of evidence.
6. Multi-objective queries list per-objective top items & overlap rather than masking gaps with a single total score.
7. Dual-reviewer disagreements: preserve both original votes, source-grounded adjudication, and reversal conditions; never force consensus when evidence is absent.
8. Empty results distinguish genuine zero match vs failed source vs permission barrier vs unread items.
9. Never fabricate precision/recall/F1 when no independent gold standard is supplied.
10. Strict JSON (`allow_nan=False`), exact `case_id` & `output_contract`, zero placeholders.

## 3. Minimal CLI Recipes
```sh
# 1. Direct candidate-pool inspection (counts, duplicate IDs/DOIs/titles, missing abstracts, version cues)
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json

# 2. Optional deterministic queue & tie-vector helper (see METHOD.md)
python /skills/weekly-skill/triage.py /app/work/pool.json /app/output/triage_audit

# 3. Direct-output contract & conservation audit (exit 1 on contract errors -> 1-turn self-repair)
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
