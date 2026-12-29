# Method Reproduction: Rubric Mapping, Checklist & Worked Decision Table

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Real execution of supplied candidates, runtime/hardware/seed snapshot, parameter provenance, sourced-tolerance metric comparison, ranked discrepancy causes |
| 使用增益 | 25 | 1-command `inspect_inputs.py` captures Python/package versions, seeds, hardcoded paths & GPU cues; warn-first `audit_output.py` checks deltas & sign flips |
| 创新增益 | 15 | Strict `paper_explicit` vs `code_default` vs `agent_assumed` separation, direction-of-effect sign-flip & blocked-vs-verified status auditor |
| 可靠体验 | 10 | Stdlib-only inspector/auditor, honest `blocked`/`partial`/`missing` reporting for synthetic vs original-author scope |
| 生态贡献 | 10 | Reusable runtime inspector, warn-first quantitative delta auditor, metric comparator, worked decision table |

## 2. Verification Checklist
- [ ] **Exact scope stated**: Organizer synthetic tests separated from original author code / full-scale PMLB / wet-lab runs.
- [ ] **Environment & hardware snapshot recorded**: Python version, library versions, CPU/GPU/OS platform, random seed(s), and file SHA-256 hashes.
- [ ] **Parameters traced**: `paper_explicit`, `code_default`, and `agent_assumed` clearly labeled.
- [ ] **No post-hoc tolerance tuning & sign checked**: Pre-declared tolerance applied symmetrically to identical splits/units; opposite-sign effects flagged explicitly.
- [ ] **Blocked vs verified separated**: Missing raw dataset, repo, GPU, or dependency sets status to `blocked`/`partial` — never `verified`.

## 3. Worked Delta, Sign-Flip & Blocked-vs-Verified Decision Table
| Observed Outcome | Correct Status | Required Attribution / Action |
|---|---|---|
| `|obs - rep| <= atol + rtol*|rep|` on identical split & unit | `verified` | Cite exact command, seed, package versions, and pre-declared tolerance |
| `|obs - rep| > tol`, same sign (e.g. `0.81` vs `0.86`, `atol=0.01`) | `partial` / `drift` | Rank evidence-backed causes (`seed`, `hyperparam`, `library_version`, `preprocess_split`, `bug`) and separate verified cause from hypothesis |
| Opposite sign (`rep=+0.42` vs `obs=-0.15`) | `failed` / `sign_flip` | Flag `direction_of_effect_flipped` immediately; inspect label encoding, sign convention, or objective minimization vs maximization |
| Required dataset/GPU/repo missing (only synthetic check ran) | `blocked` / `partial` | Never label `verified`; document exact blocker, synthetic scope boundary, and reproducible command once dependency is supplied |

## 4. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/scripts/compare_metrics.py --help
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
