---
name: translation-proof
description: Translate a specified research paper or passage into traceable bilingual pairs with locked sense-scoped terminology, exact numeric/sign/unit/bound/formula/reference fidelity, and an editable review queue. 论文翻译、术语统一、图表与公式核对、跨页续译和校稿。
---

# Translation Proof: Faithful Meaning, Traceable Pairs（逐句能回查的科研译稿）

## 0. Contract-First Rule
1. Read `/input/case.json`, `/input/task.md`, and `environment/resources.yaml` (if present). Preserve `case_id`, exact `output_contract` fields/types/enums, translation direction, audience, segment range, and glossary rules — `output_contract` **always overrides** any helper schema. **Deliver the complete actual translation directly — never submit only a summary or audit log（禁止只交摘要或校验日志）.**
2. Optional direct input inventory:
   `python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json`
3. Work in `/app/work`. Save an honest partial checkpoint to `/app/output/result.json` early, then finalize complete bilingual pairs, glossary, source locators, and editable review queue into `/app/output/`.

## 1. Reading Order, Layout & Sense-Scoped Glossary
- **Pin exact source order & locators**: record physical vs printed page numbers, verify cross-column reading order, hyphenated line breaks, and headers/footers. Stitch cross-page sentences into one segment with both page anchors; keep identical sentences in abstract and conclusion separately; never drop or merge segment IDs.
- **Lock sense-scoped terminology**: extract key domain terms and polysemous words with **applicable sense, first-seen locator, preferred translation, allowed variants, or unresolved rationale**. Keep the same sense consistent across title, abstract, body, table headers, and captions; when revising a term, retroactively update earlier segments.
- **Handle scripts & math safely**: verify superscripts, subscripts, Greek letters, negative signs (`\u2212` vs `-`), and inline formulas against JATS XML or PDF layout — never flatten `10^4` into `104` or `δ_{90}` into `δ90`. Keep empty slots + `inspect_original` for unreadable scans/formulas and continue readable spans.

## 2. Scientific Fidelity & Anti-Drift Rules (Higher Priority Than Fluency)
- **Clause structure & epistemic precision**: preserve `主体 / 动作或指标 / 比较对象 / 条件 / 证据强度` in natural target word order. Never conflate `not all`（并非都）with `none`（全都不）, `not significant`（不显著）with `equal`（相同）, `may/might/could/suggest` with `proves/causes`, or `associated with` with `caused by`. Anchor ambiguous pronouns to immediate textual evidence; separate translator notes from source meaning（译注与原意分列）; translate internal source contradictions faithfully with locators instead of smoothing them away.
- **Numbers, signs, precision, acronyms & tables**: preserve exact digits, decimal precision (`0.042` != `0.04`), negative signs (`-12.5` != `12.5`), scientific notation (`3.1e-5`), prefixes (`μm` vs `mm`), `%` vs fraction, denominators, intervals (`[12, 13]` order), inequalities (`<10%` vs `>10%`), variable bindings (`H(δ)=1` vs `H(δ_{90})=0.9`), uppercase domain acronyms (`CRISPR`/`RMSE`/`ANOVA`), proper nouns, product IDs, and code verbatim. Preserve table group hierarchy, row/col headers, units, footnotes, and original Fig/Table/Eq/reference numbers (never renumber references unless asked).
- **Long-manuscript continuation**: carry end-of-batch pronoun context, next segment ID, and glossary changes across batches; never reuse cached translations if the source text changed.

## 3. Optional Helpers & Warn-First Audit
Optional alignment/continuation checker: `python /skills/weekly-skill/align.py input.json draft.json /app/work/aligned` (see [METHOD.md](METHOD.md)).
Before finishing, run:
`python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input`
Exit code `1` triggers **only** on provable contract errors (`case_id`, missing required keys/types/enums, invalid strict JSON/`NaN`, literal placeholders). All domain checks (glossary drift, dropped negative signs, truncated decimals, dropped acronyms, hedging overclaims, flipped bounds, duplicate IDs, number+unit/`±`/`p`-value/swapped-interval/xref drift) report as `warnings` (exit `0`). See [RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md).
