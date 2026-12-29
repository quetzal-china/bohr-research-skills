# Library Answers — R5 Final Edge-Case Playbook

| # | Trap | Symptom / Risk | Deterministic Guard |
|---|---|---|---|
| 1 | **ACL / permission leak** | Quoting or paraphrasing restricted/unauthorized document snippets | Check source ACL tier before answering; block restricted spans via `verify_grounding.py` |
| 2 | **Fabricated answer on missing facts** | Guessing from world knowledge when authorized corpus lacks the fact | Abstain explicitly (`insufficient_evidence`) and list exact missing document/field |
| 3 | **Silent multi-doc conflict** | Picking one document without noting disagreement in another authorized doc | Surface both spans with exact `{doc_id, page/section}` provenance and conflict note |
| 4 | **Numeric / date / entity drift** | Slight paraphrase changes date, dosage, unit, or named entity | Verify verbatim dates, numbers, units, and entities against cited spans |
