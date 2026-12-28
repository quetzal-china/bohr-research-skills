---
name: article-formula-evidence
description: Parse, explain, and verify scientific formulas against source MathML, symbol definitions, SI dimensions, boundary conditions, and reproducible numeric evidence while honestly handling missing-formula cases.
---

# Article Formula Evidence: Preserve Structure, Verify Math

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id` and exact `output_contract` fields, types, enums, and status vocabulary — `output_contract` **always overrides** any helper format.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize cleanly.
4. **Two-branch rule**:
   - **Branch A (`publisher-source.xml` + `source-formulas.xml`)**: treat `source-formulas.xml` as a derived index into `publisher-source.xml`; cross-link IDs and count each formula **once**.
   - **Branch B (no formula XML, no predictions, no reproducible raw data)**: verify stated metrics/conditions only, mark dependent derivations/replays `partial` or `insufficient_evidence`, and **never** back-infer hidden formulas or fill unknowns with `0`.

## 1. Structure & Symbol Table Fidelity
- Preserve fractions (`mfrac`), sub/superscripts (`msup`/`msub`/`msubsup`), Greek letters, accents/hats/bars, case, boldface, signs (`-` vs `\u2212`), layout (`mtable`), and labels. Record **both** if XML and rendered text disagree.
- Build a symbol table: `exact display | verbatim definition | SI unit / 7-vector dim | domain/range | equation anchor | locator | provenance (direct_stated / derived / unavailable)`. Never assume a textbook meaning overrides the paper's definition.

## 2. Dimensional Analysis & Boundary Verification
- Run the deterministic SI-dimension & safe-AST boundary checker (`verify_formula.py`, zero `eval()`):
  `python /skills/weekly-skill/scripts/verify_formula.py /app/work/spec.json --out /app/work/verify.json`
  Verifies `[M, L, T, I, Theta, N, J]` homogeneity (`+`/`-` match, `log`/`exp`/`sin`/`cos` dimensionless), checks derived `lhs` vs `rhs` at special/boundary points, and catches zero division / invalid domains!
- For every derivation step record operation, input equation IDs, assumptions, domain bounds, index limits, and `paper_stated` vs `agent_derivation`.

## 3. Reproducible Numeric Replay (Only When Source Inputs Exist)
`python /skills/weekly-skill/scripts/formula_audit.py /input/artifacts/publisher-source.xml --request /app/work/substitution.json --out /app/work/substitution-audit.json` (see [AUDIT.md](references/AUDIT.md)).
Show raw value + unit -> SI conversion -> intermediate -> result -> delta vs reported value. Guessed inputs MUST be labeled `illustration_only`.

## 4. Warn-First Audit
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). Anti-zero-fill, missing-formula honesty, and symbol/unit checks emit `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
