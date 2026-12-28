# Library Answers: Adversarial Edge-Case Playbook

| Trap | Failure Pattern | Required Handling |
|---|---|---|
| **ACL / permission leak** | Quoting a number or unique phrase that exists ONLY inside a `restricted`/`denied` document | Run `verify_grounding.py` -> classify `acl_restricted`, withhold restricted content, explain access barrier |
| **Overconfident fabrication** | Answering a question whose facts appear in NO authorized source | Explicitly abstain (`insufficient_evidence` / `missing_evidence`) and state what source is needed |
| **Multi-doc silent merge** | Picking one value silently when two authorized docs report conflicting values | Report `cross_doc_conflict` with both verbatim spans, dates/versions, and authority tie-break rule |
| **Sign / decimal / unit drift** | Dropping `\u2212` minus sign or switching `ppb` to `ppm` while copying a snippet | Verify exact number + sign + unit verbatim against the source line |
| **Same-stem version mix** | Quoting `report_draft_v1.md` as if it were `report_final_v2.md` | Attach exact version/SHA-256 and note superseded clauses explicitly |

## Minimal Worked Example (Illustrative Only)
- Claim `c3` contains `"99.9"` which appears only in restricted `d3` -> `acl_restricted` + `possible_acl_leak` warning; remove the restricted value from the public answer!
- Claim `c4` matches zero authorized docs and does NOT abstain -> `missing_evidence` + `should_abstain` warning; convert to honest abstention.
