# Claim Graph: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | Multi-source entity/relation extraction, compound `(source_id, paragraph_id)` anchors, canonical alignment criteria, >=3 executed queries |
| 使用增益 | 25 | 1-command `inspect_inputs.py` exposes source buckets & overlapping paragraph IDs; `audit_output.py` verifies graph integrity & verbatim quotes in 1 turn |
| 创新增益 | 15 | Strict primary/secondary DOI ownership separation, non-transitive bridging guard, polarity/condition/qualifier binding |
| 可靠体验 | 10 | Stdlib-only tooling, XML entity safety, honest `unresolved` / `not_established` / `partial` reporting |
| 生态贡献 | 10 | Reusable graph inspector, integrity auditor, `graph.py` query engine, alignment checklist, minimal example |

## 2. Knowledge Graph Integrity & Anti-Hallucination Checklist
- [ ] **Source ownership isolated**: Root DOI/title/authors in aggregate JSON NOT copied onto paper 2.
- [ ] **Compound anchor keys**: Every node/edge cites `(source_id, paragraph_id, verbatim_quote)`. No bare `paragraph_id` joins across papers.
- [ ] **No fake PDF pages**: JATS paragraph IDs labeled as paragraph IDs, never "PDF p.1".
- [ ] **No format-duplicate inflation**: Same paper in JSON + Markdown + XML counted as ONE source.
- [ ] **Epistemic typing**: `direct_finding`, `explicitly_excluded`, `cited_prior_work`, `author_hypothesis`, `insufficient_evidence` separated.
- [ ] **Conditions & qualifiers attached**: Dataset, split, metric direction, value, unit, baseline, and adjacent qualifiers bound to edges.
- [ ] **Canonical alignment disciplined**: Bridges require explicit definition/semantic match + quotes from both papers. Homonyms/similar materials stay `unresolved`. No instance-level metric propagation across generic bridges.
- [ ] **Contradictions flagged**: Opposing polarity claims coexist with explicit `conflict` flag.
- [ ] **Zero dangling / zero orphan**: Every edge/link endpoint resolves to a declared node ID; every substantial claim carries evidence.
- [ ] **>= 3 real queries executed**: With query text, hit count, node/edge IDs, distinct `source_id` locators, conditions, and gaps/counter-examples.

## 3. Edge-Case Decision Table
| Condition | Required Action |
|---|---|
| Same `paragraph_id` in two papers | Disambiguate strictly by `(source_id, paragraph_id)` |
| Same acronym/material term, different samples/conditions | Keep separate local instances; record `do_not_merge` or `unresolved` |
| Linearized inline formula/subscript in JSON text | Cross-check `secondary-publisher.xml` (or supplied XML) before writing numeric edges |
| Multi-hop query lacks verified bridge | Stop at local paper; return `not_established` instead of cross-paper speculation |
| Two papers report contradictory results | Preserve both directed edges with explicit `conflict` flag and condition diff |

## 4. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
# 1. Inspect corpus manifest, source buckets, overlapping paragraph IDs & XML formulas
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json

# 2. Optional strict quote & query engine on tiny fixture (see ../METHOD.md)
python /skills/weekly-skill/graph.py tiny.json annotations.json /app/work/graph-out.json

# 3. Audit final output.json directly against case.json & raw paper JSONs
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
Illustrative `audit_output.py` response on pass:
```json
{
  "status": "pass",
  "case_id": "example-kg-01",
  "output": "/app/output/result.json",
  "errors": [],
  "warnings": [],
  "metrics": {"node_count": 22, "edge_count": 19, "link_count": 3, "query_count": 5, "dangling_edges": 0, "orphan_edges": 0, "quote_mismatches": 0, "source_paragraphs_indexed": 40}
}
```
