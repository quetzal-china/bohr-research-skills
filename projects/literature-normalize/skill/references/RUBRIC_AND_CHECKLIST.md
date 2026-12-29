# Literature Normalize: Rubric, Conversion Traps & Deduplication Checklist

## 1. Conversion & Identity Decision Table

| Hazard Pattern | Correct Handling | Forbidden Shortcut |
|---|---|---|
| Case-sensitive SI prefix (`mM` vs `MM`, `mW` vs `MW`, `ms` vs `Ms`) | Preserve exact case; map via explicit unit lookup + formula | Case-insensitive `.lower()` unit matching |
| Affine conversion (`°C -> K`: `y = x + 273.15`) | Shift center AND absolute bounds by `+273.15`; scale `±err` / `SD` by `1.0` ONLY | Adding `+273.15` to uncertainty/error bars |
| Censored / LOD (`<0.05 mg/L`, `BDL`, `ND`) | Preserve comparator (`<`) & detection limit; exclude from naive mean | Dropping `<` or turning `ND` into `0` |
| Interval without center (`[1.2, 3.8]`) | Keep `low`/`high` bounds explicitly | Synthesizing midpoint `(1.2+3.8)/2` as reported mean |
| Same entity + same rounded center, different asymmetric errors or revision | Keep separate OR flag as same-key conflict for human review | Merging on `(entity, center_value)` alone |
| Dual-format export of SAME catalog event (e.g. CSV + JSON of GWTC-1) | Merge into 1 representative recording ALL duplicate member IDs | Double-counting in pooled statistics OR silently dropping member IDs |

## 2. 10-Point Normalization Integrity Checklist
1. `case_id` and all `output_contract` keys/types/enums match `/input/case.json`.
2. Strict JSON (`allow_nan=False`), zero unresolved placeholders.
3. Every record preserves original file, version, row number, paper/table locator, and exact raw string.
4. Locale numbers (comma decimals vs thousands separators) disambiguated before numeric parsing.
5. Header-inherited units and multipliers (`×10^3`) explicitly traced into each row.
6. Explicit separation of `not_reported`, `extraction_failed`, `unknown_unit`, `below_lod`, `source_unavailable`, and true `0`.
7. Rounding applied ONLY after unit conversion; formula and parameter source logged.
8. Independent experimental replicates NEVER deleted as duplicates; missing keys never prove equality.
9. Row conservation verified: `raw_rows -> expanded -> accepted + duplicate_members + needs_review`.
10. Summary states explicitly which subset is safe for pooling and which conflicts/rows must be excluded.

## 3. Minimal CLI Recipes
```sh
# 1. Direct table/unit/LOD/locale/uncertainty hazard inspection
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json

# 2. Optional deterministic linear/affine reconciler (see METHOD.md)
python /skills/weekly-skill/reconcile.py /app/work/rows.csv /app/work/rules.json /app/output/audit

# 3. Direct-output contract & normalization audit (exit 1 on contract errors -> 1-turn self-repair)
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
