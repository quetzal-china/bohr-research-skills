# Claim Graph Edge-Case Playbook

## 1. Entity Canonicalization
- Merge entities only with explicit definition/acronym expansion or verified semantic equivalence across papers.
- Keep same-name/same-acronym concepts separate as `needs_review` when context, dataset, or domain differs.
- Preserve local paper-scoped instance IDs; never propagate numeric results across generic concept nodes.

## 2. Polarity & Negation Preservation
- Preserve negation (`does not improve`, `no significant difference`), hedging (`suggests`, `may`), and attribution (direct observation vs cited prior work vs conjecture).
- When two claims conflict, retain **both** edges with explicit `conflict` flags and condition differences instead of averaging or dropping one side.

## 3. Dangling Node & Edge Hygiene
- Every edge `source` and `target` must resolve to a declared node ID; zero orphan unanchored claims.
- Preserve existing node/edge IDs during incremental updates and record new, bridged, split, and pending items.

## 4. Provenance Spans & Multi-Hop Queries
- Always key citations by compound `(source_id, paragraph_id)` — identical paragraph numbers occur across papers.
- Multi-hop queries must traverse the same local instance (or cross only verified bridges); zero hits means `not_established` in the graph, not false in reality.
