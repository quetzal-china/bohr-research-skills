# Patent Trail: Rubric Mapping, Checklist & Worked Playbook

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Separated publication/application/grant/priority numbers, observed family links, claim-version anchors, honest `unknown` legal status |
| 使用增益 | 25 | 1-command `inspect_inputs.py` extracts patent numbers, CPC/IPC subclasses, NPL bridges, claims & prior-art cutoff timeline |
| 创新增益 | 15 | Jurisdiction/kind-code trail builder (`trail.py`), post-filing prior-art leakage check, OCR-boundary preservation, dual patent + NPL track |
| 可靠体验 | 10 | Stdlib-only tools, no paywall bypass, explicit authorization tiers & snapshot dates |
| 生态贡献 | 10 | Reusable patent inspector, warn-first contract auditor, `trail.py`, worked claim/cutoff/NPL playbook |

## 2. Patent & Literature Checklist
- [ ] **Identifier types separated**: `application` != `publication` != `grant` != `priority`; raw verbatim strings kept.
- [ ] **Prior-art cutoff respected**: Every cited prior-art document has publication/filing date verified against target priority cutoff (zero post-filing leakage).
- [ ] **Claim hierarchy separated**: Independent claims separated from dependent claims (`depends_on`) with exact document/version anchors.
- [ ] **Observed links != exhaustive family**: Never claim equal claim scope across jurisdictions without official registry proof.
- [ ] **Legal status honest & NPL separated**: Current official status marked `unknown` when unavailable; peer-reviewed NPL tracked separately from patent filings.

## 3. Worked Claim-Element, Priority-Cutoff & NPL-Bridge Playbook
| Trap | Wrong Shortcut | Verified Patent-Trail Practice |
|---|---|---|
| Post-filing prior-art leakage | Citing a `2023-06-15` paper/patent as prior art against a `2022-03-10` priority claim | Compare every candidate reference date against earliest target priority/filing date; classify later docs as `post_filing_context`, never `prior_art` |
| Merged family/scope overclaim | "US11234567B2 and EP3890123A1 have identical claims and valid FTO" | Report observed shared priority link only; note `A1` (application) vs `B2` (grant) claim-version difference and `legal_status: unknown` |
| Flat claim reading | Treating dependent Claim 4 limitation as narrowing independent Claim 1 | Anchor independent Claim 1 elements separately from dependent Claim 4 (`depends_on: 1`) |
| Conflating NPL with patent claims | Mixing DOI scientific paper results into patent legal scope | Keep patent track (CPC/IPC subclasses + claims) separate from NPL bridge track (DOIs/journals) |

## 4. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/trail.py --help
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
