# Adversarial Edge-Case Playbook — Citation Audit

Reference for high-risk bibliographic and claim-grounding traps. `scripts/check_citations.py` and `scripts/audit_output.py` are **warn-first** (exit `0` on domain warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Trap | Adversarial Example | Required Handling | Helper Signal |
|---|---|---|---|
| Retracted / withdrawn paper | Bibliography or source notice contains `RETRACTED`, `withdrawn`, or `Expression of Concern` | Flag immediately as `retracted_alert` (high severity if cited for a core claim); never silently drop or treat as valid support. | `retracted_refs` |
| Wrong year / volume / page | Cited `2021, 14(2):110-120` vs source `2022, 14(3):110-120` | Verify year, volume, and starting page directly against the matched source file/PDF before approving the entry. | `fidelity_flags` (`year`, `volume_or_page`) |
| Author surname misspelling | Cited `Zhnag` vs source `Zhang` | Use fuzzy edit-similarity check alongside exact match; distinguish harmless transliteration variants from real typos. | `fidelity_flags` (`author` with near-miss hint) |
| DOI-to-title mismatch | Real DOI resolves to a completely different paper title | Cross-check significant title tokens against the source matching that DOI; mark `metadata_mismatch` when overlap < 35%. | `fidelity_flags` (`title_doi_mismatch`) |
| Claim-vs-source overstatement | Manuscript states *"proved X causes Y"* citing an observational paper that *"suggested X may be associated with Y"* | Split compound claims; downgrade verdict to `partial_support` or `no_support` and propose hedged wording matching source design/evidence. | `overclaim_cues` |

## Per-Citation Verdict Taxonomy
| Verdict | Meaning | Required Evidence Span |
|---|---|---|
| `direct_support` | Source directly supports claim magnitude, direction, population, and qualifiers | Verbatim quote + page/section/version |
| `partial_support` | Subclaim holds; qualifier/magnitude/causality exceeds source | Surviving subclaim + gap description + source quote |
| `no_support` / `mismatch` | Contradicts source or misattributes metadata/DOI | Manuscript sentence + contradicting source excerpt |
| `retracted_alert` | Cited work carries a retraction/withdrawal/expression-of-concern notice | Retraction marker location + affected claims |
| `unresolved_access_or_ambiguity` | Full text/supplement unavailable or metadata insufficient | Exact access level (`abstract_only`/`metadata_only`/`unavailable`) |
