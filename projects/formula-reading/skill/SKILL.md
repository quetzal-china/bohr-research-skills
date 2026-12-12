---
name: article-formula-evidence
description: Explain and verify scientific formulas against source MathML, source passages, units and numeric evidence. Use when reading a paper to recover equation structure, resolve symbol definitions or decide if a reported calculation is reproducible.
---

# Recover a formula from its source

Read `/input/case.json`, the specified task and its `output_contract` first. List actual readable files and select only formulas and claims requested in this case. Save work under `/app/work`. Inspect the paper and neighboring definitions for each equation. Record the formula ID and location before mapping symbols or attempting reasoning.

1. **Structure.** Prefer the publisher MathML when present. A formula subset is an alternate index into that source, so cross-link matching IDs and count the formula once. Preserve fraction grouping, upper and lower scripts, Greek characters, accent/bar marks, signs, and equation labels. Record artifacts and source ID or XML path. If XML and the visible paper disagree, record both and identify the uncertain span. If only a PDF or figure exists, read it visually or with the available extraction tools, then compare transcription against the source. Mark unreadable spans explicitly.
2. **Meaning.** For every material symbol, keep its exact display form and a locator for its definition, units, range, index or applicable equation. Reuse a symbol's definition across equations only where the paper does. Distinguish directly stated, derived from cited facts, and unavailable fields. Preserve distinctions such as case, boldface, hats and indices. A familiar symbol can have a different definition in this paper.
3. **Reasoning.** Follow the requested reasoning across equations and source passages. For each step, state the operation, needed assumptions or boundary conditions, and whether it appears in the paper or is your own derivation. Keep sign, denominator domain, normalization, sample population and limiting assumptions explicit. For a limiting check, substitute at a defined point or reason about the one-sided limit under stated constraints. A few numeric trials are supporting checks for those inputs only.
4. **Replay.** When original numeric inputs and comparison values are actually reported, record their source values and units, show conversion, evaluate intermediate values and compare using the source's precision or a clearly declared tolerance. An independent dimensional check is especially useful for logs, normalized ratios and powers. Tests of guessed inputs are labeled illustrations and cannot establish reproduction. If a formula, observation, tolerance or symbol definition is missing, preserve usable metrics and conditions, and mark the dependent work incomplete. A missing value stays unknown.
5. **Deliver.** Write actual `/app/output/result.json` with `case_id` and all fields required by the specific `output_contract`, using the required status vocabulary. Include source locators, uncertainty and any changes requested by the contract. Distinguish missing evidence, contradictions and an execution error. Reopen the written JSON and verify the requested fields and referenced artifacts.

## Optional local audit

The tool uses Python 3 standard library. Invoke with the actual mounted Skill path:

```sh
python /skills/weekly-skill/scripts/formula_audit.py SOURCE.xml --out /app/work/formula-index.json
python /skills/weekly-skill/scripts/formula_audit.py SOURCE.xml --request /app/work/substitution.json --out /app/work/substitution-audit.json
```

See [audit input and limitations](references/AUDIT.md). The inventory preserves source structure. The calculator checks only explicitly supported MathML and source-bound substitutions. No tool result replaces the case's final output or the original evidence. Unsupported XML, notation or units can be handled by cited manual reasoning or recorded as a limitation.
