---
name: translation-proof
description: Translate a specified research paper or passage into traceable bilingual pairs with locked glossary consistency, exact numeric/unit/polarity/bound/formula/reference fidelity, and an editable review queue.
---

# Translation Proof: Faithful Meaning, Traceable Pairs

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` fields/types/enums, target language pair, requested segment range, and glossary rules — `output_contract` **always overrides** any helper schema.
2. Inspect raw inputs directly (zero schema setup):
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize complete bilingual pairs, glossary, and review flags into `/app/output/`.

## 1. Glossary-Locked, Segment-Aligned Workflow
- **Lock terminology once**: extract key domain terms (title, abstract, body, captions, conclusions) into a glossary (`source -> canonical_target`, plus approved variants & rationale) and enforce consistency across **every** segment.
- **No dropped or merged segments**: segment by stable IDs (`page/section/para`), keeping exact 1:1 alignment across page breaks, multi-column PDFs, and section transitions. Preserve original locators.
- **Handle scripts & math safely**: verify superscripts, subscripts, Greek letters, negative signs (`\u2212` vs `-`), and inline formulas against JATS XML or visual PDF spans — never flatten `10^4` into `104` or `δ_{90}` into `δ90`. Mark unreadable/image-only formulas with explicit `inspect_original` tags.

## 2. Scientific Fidelity & Anti-Drift Rules (Higher Priority Than Fluency)
- **Numbers, units & bounds**: preserve exact digits, decimal places, scientific notation (`3.1e-5`), prefixes (`μm` vs `mm`), `%` vs fraction, intervals (`[12, 13]` order!), inequalities (`<10%` vs `>10%`), and variable bindings (`H(δ)=1` vs `H(δ_{90})=0.9` — never swap!).
- **Negation, scope & modality**: distinguish `not all` ("并非所有") from `none` ("全部不"), `did not report` from `reported`, `may/suggest` from `proves/causes`, `associated` from `caused by`, and author findings from cited prior work.
- **Citations & cross-refs**: keep figure/table/equation/reference numbers (`Fig. 2`, `Table 1`, `[12]`) verbatim and anchored to the same claim.
- **Honest gaps**: if a text layer is missing, OCR is garbled, or a passage is ambiguous, flag it explicitly in the review queue (`unresolved` / `partial`) instead of inventing fluent filler.

## 3. Direct-Output Audit & 1-Turn Self-Repair
Optional alignment & numeric/scope checker: `python /skills/weekly-skill/align.py input.json draft.json /app/work/aligned` (see [METHOD.md](METHOD.md)).
Before finishing, run:
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
On exit code `1`, fix contract drift, placeholders, duplicate segment IDs, or flipped inequalities (`<` vs `>`); review `warnings` for bilingual glossary drift, missing number+unit/`±`/`p`-value/swapped-interval `[a, b]` fidelity, or dropped Fig/Table/Eq/citation refs. See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
