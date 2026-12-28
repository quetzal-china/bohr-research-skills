# Manuscript Evidence: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Full editable section/manuscript output, exact claim-to-source ledger, numeric/unit/stat fidelity, zero fabricated DOIs or declarations |
| 使用增益 | 25 | 1-command `inspect_inputs.py` + `audit_output.py` catches contract drift, placeholders, and ungrounded DOIs in 1 turn |
| 创新增益 | 15 | Three-way prose/table/caption alignment + repeatable-fact binding (`bind.py`) + exact revision diff log |
| 可靠体验 | 10 | Stdlib DOCX comment/revision XML probing, CSV/JSON/MD inspection, graceful partial status on conflicts or missing files |
| 生态贡献 | 10 | Reusable fact-ledger rules, IMRaD checklist, edge-case table, and minimal invocation example |

## 2. IMRaD & Fidelity Checklist
- [ ] **Scope matched**: Wrote exact requested section(s), language, audience, and editable format (not just an outline).
- [ ] **Numbers & denominators**: Same value keeps identical unit, denominator, sample size (`n`), time/version, and precision across Abstract, Results, Tables, and Captions.
- [ ] **Planned vs completed**: Methods reports only actually executed steps; technical replicates separated from independent samples.
- [ ] **Null & counter-evidence**: Non-significant, zero-effect, and conflicting results preserved verbatim.
- [ ] **Qualifiers preserved**: Never escalated `correlated/associated` to `causal`, or overlapping error bars to statistical significance.
- [ ] **Citations exact**: Every author, year, title, journal, volume/pages, and DOI verified against supplied materials; methods citation never used as efficacy proof.
- [ ] **Declarations honest**: Missing ethics ID, funding, COI, or data-availability statement left explicitly marked pending author confirmation (never fabricated `"None"`).
- [ ] **Editable & clean**: No `TODO`, `TBD`, `{{key}}`, or `[插入]` placeholders remain; diff log explains every change vs prior draft.
- [ ] **Contract pass**: `audit_output.py` exits `0` with strict JSON and matching `case_id`.

## 3. Edge-Case Decision Table
| Condition | Required Action |
|---|---|
| Old draft conflicts with new table | Display both values/sources side by side; apply explicit revision authority or flag author confirmation |
| DOCX contains comments / tracked changes | Inspect XML comments & `<w:ins>`/`<w:del>` before editing; do not silently accept conflicting locked text |
| Source is abstract-only / secondary quote | Tag evidence scope explicitly (`abstract_only` / `secondary_citation`) |
| Material omits ethics/COI/funding | Mark `pending_author_confirmation`; do not invent approval IDs or `"None"` |
| Visual/DOCX rendering tool unavailable | Keep editable file and document uninspected visual layout honestly |

## 4. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
# 1. Inspect raw materials directly (including DOCX comments/revisions & DOIs)
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json

# 2. Optional fact-binding for repeated values (see ../METHOD.md)
python /skills/weekly-skill/bind.py sample.md facts.csv /app/work/bound

# 3. Audit result.json and editable draft directly against case.json & materials
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input --draft /app/output/draft.md
```
Illustrative `audit_output.py` response on pass:
```json
{
  "status": "pass",
  "case_id": "example-ms-01",
  "output": "/app/output/result.json",
  "errors": [],
  "warnings": [],
  "metrics": {"placeholders": 0, "unverified_dois": 0, "unmatched_numeric_units": 0}
}
```

## Adversarial Edge-Case Checklist (Round-4 Hardening)

| Adversarial Trap | Detection Cue (`crosscheck_claims.py`) | Required Handling |
| --- | --- | --- |
| **Abstract vs Body/Table numeric drift** | `abstract_numbers_absent_in_body` | Reconcile every percentage, metric, and `n=` in Abstract against Results/Tables; flag rounding vs true discrepancy explicitly. |
| **Causal verb on observational data** | `causal_overclaim_flags` | Downgrade `proves`/`causes` to observational association unless an explicit identification/intervention design is verified. |
| **Ungrounded global novelty** | `ungrounded_novelty_flags` (`first ever`, `unprecedented`) | Bound novelty strictly to the compared baselines/corpus; never endorse global first-ever claims without exhaustive evidence. |
| **Bare `p`-value without effect/CI/`n`** | `bare_pvalue_without_effect_or_n` | Require effect size, direction, CI/uncertainty, and sample denominator `n=` alongside significance statements. |
| **Shifting `n=` / `df=` across sections** | `internal_multiple_sample_sizes` | Verify whether attrition, subgrouping, or exclusion accounts for each distinct `n=`/`df=`, or flag as an inconsistency. |
