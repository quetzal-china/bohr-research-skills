#!/usr/bin/env python3
"""Optional stdlib-only graph diagnostics helper for claim-graph (strictly advisory exit 0).

Checks dangling edge/node IDs, duplicate & contradicting polarity edges, isolated
components, grounding-span coverage, and directed cycles without rejecting valid schemas.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any


def _as_items(container: Any) -> list[dict[str, Any]]:
    if isinstance(container, list):
        return [x for x in container if isinstance(x, dict)]
    if isinstance(container, dict):
        out = []
        for k, v in container.items():
            if isinstance(v, dict):
                item = dict(v)
                item.setdefault("id", k)
                out.append(item)
        return out
    return []


def verify_graph(doc: dict[str, Any]) -> dict[str, Any]:
    graph = doc.get("graph") if isinstance(doc.get("graph"), dict) else doc
    nodes = _as_items(graph.get("nodes") or graph.get("entities"))
    edges = _as_items(graph.get("edges") or graph.get("claims") or graph.get("relations"))

    node_ids: set[str] = set()
    for n in nodes:
        for k in ("id", "node_id", "entity_id"):
            if n.get(k) is not None:
                node_ids.add(str(n[k]))

    dangling: list[dict[str, Any]] = []
    ungrounded_edges = 0
    seen_triples: dict[tuple[str, str, str], int] = defaultdict(int)
    pol_by_pair: dict[tuple[str, str], set[str]] = defaultdict(set)
    flagged_conflicts: set[tuple[str, str]] = set()
    undirected: dict[str, set[str]] = {nid: set() for nid in node_ids}
    directed: dict[str, list[str]] = defaultdict(list)

    for idx, e in enumerate(edges):
        eid = str(e.get("id") or f"edge_{idx}")
        src = str(e.get("from") or e.get("source") or e.get("subject") or "")
        dst = str(e.get("to") or e.get("target") or e.get("object") or "")
        pred = str(e.get("predicate") or e.get("relation") or "").strip().lower()
        if node_ids:
            if src and src not in node_ids:
                dangling.append({"edge": eid, "endpoint": "source", "node": src})
            if dst and dst not in node_ids:
                dangling.append({"edge": eid, "endpoint": "target", "node": dst})
        if src in undirected and dst in undirected:
            undirected[src].add(dst)
            undirected[dst].add(src)
        if src and dst:
            directed[src].append(dst)
            seen_triples[(src, pred, dst)] += 1
            pol = str(e.get("polarity") or "").lower()
            if pol in {"positive", "supports", "affirmative", "true"}:
                pol_by_pair[(src, dst)].add("pos")
            elif pol in {"negative", "contradicts", "refutes", "false"}:
                pol_by_pair[(src, dst)].add("neg")
            if pol == "conflict" or "conflict" in pred or e.get("conflict") is True:
                flagged_conflicts.add((src, dst))
        has_span = bool(e.get("evidence") or e.get("quote") or e.get("locator") or e.get("source_id"))
        if not has_span:
            ungrounded_edges += 1

    dup_triples = [{"triple": list(t), "count": c} for t, c in seen_triples.items() if c > 1]
    unflagged_conflicts = [list(p) for p, ps in pol_by_pair.items() if ps == {"pos", "neg"} and p not in flagged_conflicts]

    # Connected components (undirected)
    visited: set[str] = set()
    components: list[int] = []
    isolated_nodes: list[str] = []
    for nid in sorted(node_ids):
        if nid in visited:
            continue
        comp_size = 0
        q = deque([nid])
        visited.add(nid)
        while q:
            u = q.popleft()
            comp_size += 1
            for v in undirected[u]:
                if v not in visited:
                    visited.add(v)
                    q.append(v)
        components.append(comp_size)
        if comp_size == 1:
            isolated_nodes.append(nid)

    # Directed cycle detection (3-color DFS)
    color: dict[str, int] = {}
    cycle_nodes: set[str] = set()

    def dfs(u: str) -> None:
        color[u] = 1
        for v in directed.get(u, []):
            st = color.get(v, 0)
            if st == 1:
                cycle_nodes.add(v)
            elif st == 0:
                dfs(v)
        color[u] = 2

    for nid in sorted(node_ids):
        if color.get(nid, 0) == 0:
            dfs(nid)

    warnings: list[str] = []
    if dangling:
        warnings.append(f"dangling_endpoints: {len(dangling)}")
    if dup_triples:
        warnings.append(f"duplicate_triples: {len(dup_triples)}")
    if unflagged_conflicts:
        warnings.append(f"unflagged_polarity_conflicts: {len(unflagged_conflicts)}")
    if isolated_nodes:
        warnings.append(f"isolated_nodes: {len(isolated_nodes)}")
    if ungrounded_edges:
        warnings.append(f"ungrounded_edges: {ungrounded_edges}")
    if cycle_nodes:
        warnings.append(f"directed_cycles_detected: {len(cycle_nodes)} node(s)")

    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "component_count": len(components),
        "isolated_node_count": len(isolated_nodes),
        "grounding_coverage": round((len(edges) - ungrounded_edges) / len(edges), 4) if edges else None,
        "dangling_endpoints": dangling[:30],
        "duplicate_triples": dup_triples[:20],
        "unflagged_conflicts": unflagged_conflicts[:20],
        "cycle_nodes": sorted(cycle_nodes)[:20],
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph_json", type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        doc = json.loads(args.graph_json.read_text(encoding="utf-8"))
        report = verify_graph(doc)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    rendered = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
