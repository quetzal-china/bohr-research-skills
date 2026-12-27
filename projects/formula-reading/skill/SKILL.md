---
name: article-formula-evidence
description: Parse, explain, and verify scientific formulas against source MathML, symbol definitions, SI dimensions, boundary conditions, and reproducible numeric evidence while honestly handling missing-formula cases.
---

# Article Formula Evidence: Preserve Structure, Verify Math

## 0. Contract-First Rule (Always Execute First)
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Record `case_id` and exact `output_contract` fields, types, enums, and required status vocabulary. The case's `output_contract` **always overrides** any helper script format.
2. Run the direct-input inspector first (single command, zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then refine and overwrite cleanly once verified.
4. **Two-branch organizer rule**:
   - **Branch A (MathML XML present — e.g., `artifacts/publisher-source.xml` + `artifacts/source-formulas.xml`)**: treat `source-formulas.xml` as a derived index into `publisher-source.xml`; cross-link matching IDs and count each formula **once**.
   - **Branch B (no formula XML, no predictions, no reproducible raw data)**: keep explicit metrics/conditions only, mark dependent derivations/replays `partial` or `insufficient_evidence`, and **NEVER** back-infer hidden formulas or fill unknown values with `0`.

## 1. Structure & Symbol Table Fidelity
- Preserve exact fraction hierarchy (`mfrac`), superscripts/subscripts (`msup`, `msub`, `msubsup`), Greek letters, accents/hats/bars, case, boldface, signs (`-` vs `\u2212`), brackets, matrix/piecewise layout (`mtable`), and equation labels. If XML and rendered text disagree, record **both** and mark the uncertain span.
- Build an explicit symbol table for every requested equation:
  `symbol (exact display) | definition (verbatim basis) | dimension / SI unit | domain / range | equation anchor | source locator | provenance (direct_stated / derived / unavailable)`.
- Never reuse a familiar textbook definition without checking how **this** paper defines the symbol (e.g., case, hat, subscript, index).

## 2. Dimensional Analysis & Step-by-Step Derivation Audit
- Check **dimensional homogeneity** independently on every equation, especially sums/differences, exponents, logs/ratios (arguments must be dimensionless), and unit prefixes (`m`, `µ`, `k`, `%` vs fraction).
- For every derivation step record: `(step #, transformation/operation, input equation IDs, assumptions/approximations, boundary/domain conditions — e.g. denominator != 0, positive log arg, sample population, limiting behavior, provenance: paper_stated vs agent_derivation)`.
- Check signs, normalization constants, index bounds (`i=1..N` vs `0..N-1`), and one-sided limits explicitly.

## 3. Reproducible Numeric Replay (Only When Source Inputs Exist)
- When real numeric inputs and a comparison value are both reported in the materials, run `formula_audit.py` (see [AUDIT.md](references/AUDIT.md)):
  `python /skills/weekly-skill/scripts/formula_audit.py /input/artifacts/publisher-source.xml --request /app/work/substitution.json --out /app/work/substitution-audit.json`
- Show raw input value + unit -> SI conversion -> intermediate value -> computed result -> delta vs reported value using source precision or a declared tolerance.
- Guessed/example inputs MUST be labeled `illustration_only` and can **never** establish reproduction. Unknown inputs remain `unknown` (never `0`).

## 4. Direct-Output Audit & 1-Turn Self-Repair
Before finishing, run:
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
If exit code is `1`, repair every reported error (contract drift, placeholders, `NaN`/`Infinity`, missing-formula over-claim/zero-fill, unanchored formula IDs, `status` mismatch) and re-run until exit code `0`.

See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md) for the scoring map, checklist, edge-case table, and minimal example.
