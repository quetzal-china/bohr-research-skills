# Research Novelty: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Falsifiable claim decomposition, deduplicated prior-art matrix, 5-axis novelty-vs-transfer judgment, conditional feasibility & risk triggers |
| 使用增益 | 25 | 1-command `inspect_inputs.py` surfaces duplicate versions/DOIs; `audit_output.py` intercepts fabricated DOIs & global-novelty overclaims in 1 turn |
| 创新增益 | 15 | Same-single-study prior-art rule, independent-work conflict rule, strict separation of prospective protocol vs executed search log |
| 可靠体验 | 10 | Stdlib-only tools, honest handling of missing/metadata-only/conflicting sources, strict `case.json` contract compliance |
| 生态贡献 | 10 | Reusable inspector, contract auditor, `assemble.py`/`publish.py` helpers, checklist, edge-case table, minimal example |

## 2. Novelty & Feasibility Anti-Hallucination Checklist
- [ ] **Bounded scope honored**: No claim of global completeness, "first in the world", "nobody studied", or completed experiments.
- [ ] **Version deduplication**: Duplicate records / preprint-vs-journal pairs merged under canonical work ID (e.g., 9 sources / 10 records accounted for with keep/drop rationale).
- [ ] **Same-study rule**: `prior_in_scope` requires ONE single canonical study supporting ALL core dimensions (never stitched across two papers).
- [ ] **Novelty vs transfer separated**: Method, data, scenario transfer, evaluation protocol, and result correction graded individually.
- [ ] **Protocol != executed log**: Prospective screening plan kept separate from actually executed searches & hits.
- [ ] **Independent conflict rule**: Conflicts link two distinct canonical works after checking version/object/metric/protocol.
- [ ] **Feasibility grounded**: Each constraint labeled `verified` (with exact source quote), `assumption`, or `unknown`, plus go/no-go trigger & pilot design.
- [ ] **Zero fabricated citations**: Every DOI matches supplied materials (`audit_output.py` exits `0`).

## 3. Edge-Case Decision Table
| Condition | Required Action |
|---|---|
| Two records share DOI or canonical work | Merge to one work; record both record IDs and dedup rationale |
| Source is `metadata_only` or `abstract_only` | Restrict evidence scope; cannot alone establish full prior-art coverage |
| No matching paper found in bounded corpus | Report `no_match_in_corpus` (NOT "unstudied globally") |
| Missing budget/compute/data prerequisite | Label `assumption` or `unknown` with failure trigger and check gate |
| Proposal mentions planned experiment | Keep clearly marked `proposed_pilot`, never `completed` |

## 4. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
# 1. Inspect raw materials, DOIs, dedup clusters & locator-anchored digest in 1 command
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json --dump-digest /app/work/corpus_digest.md

# 2. Optional strict packet assembly & contract mapping (see packet.md)
python /skills/weekly-skill/scripts/assemble.py packet.json --source-root <dir> --out /app/work
python /skills/weekly-skill/scripts/publish.py /input/case.json /app/work/packet.json mapping.json --output /app/output

# 3. Audit final output.json directly against case.json & raw materials
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
Illustrative `audit_output.py` response on pass:
```json
{
  "status": "pass",
  "case_id": "example-nov-01",
  "output": "/app/output/result.json",
  "errors": [],
  "warnings": [],
  "metrics": {"overclaim_count": 0, "unverified_doi_count": 0, "has_falsifiable_or_hypothesis_signal": true, "has_prior_art_matrix_signal": true, "has_feasibility_signal": true, "has_uncertainty_or_boundary_signal": true}
}
```
