"""Validate a reader's annotations against immutable text and execute source-aware graph queries."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def fingerprint(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def required(row, key):
    value = row[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing " + key)
    return value


def unique(rows):
    index = {}
    for row in rows:
        identity = required(row, "id")
        if identity in index:
            raise ValueError("Duplicate ID: " + identity)
        index[identity] = row
    return index


def passages(corpus):
    docs = {}
    for src in corpus["sources"]:
        sid = required(src, "source_id")
        if sid in docs:
            raise ValueError("Duplicate source_id: " + sid)
        paragraphs = {}
        for p in src["paragraphs"]:
            key = required(p, "paragraph_id")
            if key in paragraphs:
                raise ValueError("Duplicate locator: " + sid + "/" + key)
            text = required(p, "text")
            if p.get("sha256", fingerprint(text)) != fingerprint(text):
                raise ValueError("Text changed: " + sid + "/" + key)
            paragraphs[key] = text
        docs[sid] = paragraphs
    return docs


def anchor(docs, evidence):
    sid = required(evidence, "source_id")
    pid = required(evidence, "paragraph_id")
    quote = required(evidence, "quote")
    text = docs[sid][pid]
    start = evidence.get("start")
    if start is None:
        start = text.find(quote)
        if start < 0 or text.find(quote, start + 1) >= 0:
            raise ValueError("Missing or ambiguous quote")
    if type(start) is not int or start < 0 or not text.startswith(quote, start):
        raise ValueError("Wrong quote offset")
    result = dict(source_id=sid, paragraph_id=pid, quote=quote, start=start,
                  end=start + len(quote), paragraph_sha256=fingerprint(text))
    if evidence.get("paragraph_sha256", result["paragraph_sha256"]) != result["paragraph_sha256"]:
        raise ValueError("Stale reference")
    return result


def build(corpus, plan):
    docs = passages(corpus)
    if corpus["case_id"] != plan["case_id"]:
        raise ValueError("Different case IDs")
    nodes, claims, links, review = {}, {}, {}, []
    papers = {s["source_id"]:re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", (s.get("doi") or "").strip().casefold())
              for s in corpus["sources"]}
    for section in ["nodes", "claims", "links"]:
        for identity, item in unique(plan.get(section, [])).items():
            try:
                if section == "nodes":
                    hits = [anchor(docs, e) for e in item["mentions"]]
                    if not hits or len({h["source_id"] for h in hits}) != 1:
                        raise ValueError("Node requires one local source")
                    label = required(item, "label")
                    if not any(label in h["quote"] for h in hits):
                        raise ValueError("Label must occur in a mention")
                    nodes[identity] = dict(id=identity, kind=required(item, "kind"),
                        label=label, source_id=hits[0]["source_id"], mentions=hits)
                    continue
                left, right = nodes[item["from"]], nodes[item["to"]]
                relation = dict(id=identity, **{"from": left["id"], "to": right["id"]})
                if section == "claims":
                    e = anchor(docs, item["evidence"])
                    if not (left["source_id"] == right["source_id"] == e["source_id"]):
                        raise ValueError("Cross-source inference needs separate local claims")
                    role = item["role"]
                    if role not in ("direct", "excluded", "reported", "hypothesis", "uncertain"):
                        raise ValueError("Unknown evidence role")
                    qualifiers=[anchor(docs, limit) for limit in item.get("qualifiers", [])]
                    if not all(x["source_id"] == left["source_id"] for x in qualifiers):
                        raise ValueError("Cross-source qualifier")
                    predicate = required(item, "predicate")
                    condition = required(item, "condition")
                    # The reader states what the excerpt supports. Negation is never inferred from absence.
                    claims[identity] = dict(relation, predicate=predicate, condition=condition,
                                           role=role, evidence=e, qualifiers=qualifiers)
                else:
                    decision = item["decision"]
                    if decision not in ("bridge", "separate", "unresolved"):
                        raise ValueError("Unknown alignment")
                    if left["source_id"] == right["source_id"]:
                        raise ValueError("Alignment requires two sources")
                    paper = papers[left["source_id"]]
                    if decision == "bridge" and paper and paper == papers[right["source_id"]]:
                        raise ValueError("Same DOI: check mirrors and versions before bridging")
                    if decision == "bridge" and (left["kind"] != right["kind"] or
                            left["kind"] not in {"concept", "method", "product", "metric_definition"}):
                        raise ValueError("Conflicting types or study-local instances")
                    links[identity] = dict(relation, decision=decision, reason=required(item, "reason"),
                        evidence=[left["mentions"][0], right["mentions"][0]])
            except (ValueError, KeyError, TypeError, AttributeError) as err:
                review.append({"section": section, "id": identity, "reason": str(err)})
    metadata = [{k:v for k,v in src.items() if k in ("source_id","title","doi","authors","license","version","url","raw_sha256")} for src in corpus["sources"]]
    for source in docs:
        if not any(n["source_id"]==source for n in nodes.values()):
            review.append({"section":"sources","id":source,"reason":"No anchored nodes"})
        if not any(c["evidence"]["source_id"]==source for c in claims.values()):
            review.append({"section":"sources","id":source,"reason":"No anchored claims"})
    return dict(case_id=corpus["case_id"], sources=metadata, nodes=nodes, claims=claims,
                links=links, review=review, integrity="partial" if review else "checked")


def query(graph, q):
    name = required(q, "question")
    node = required(q, "node")
    if node not in graph["nodes"]:
        return dict(question=name, status="unknown_node", nodes=[], claims=[], context=[], links=[], paths=[])
    selected, alignments = {node}, []
    for link in graph["links"].values():
        if node in (link["from"], link["to"]):
            if "source_id" not in q:
                alignments.append(link)
            if q.get("expand") is True and link["decision"] == "bridge":
                selected.update([link["from"], link["to"]])
    if "source_id" in q:
        selected={k for k in selected if graph["nodes"][k]["source_id"]==q["source_id"]}
    direction = q.get("direction", "either")
    if direction not in ("from", "to", "either"):
        raise ValueError("Unsupported direction")
    fields = ["from", "to"] if direction == "either" else [direction]
    direct, context = [], []
    evidence_nodes = set(selected)
    for claim in graph["claims"].values():
        if not any(claim[field] in selected for field in fields):
            continue
        if "predicate" in q and q["predicate"] != claim["predicate"]:
            continue
        if "source_id" in q and q["source_id"] != claim["evidence"]["source_id"]:
            continue
        (direct if claim["role"] == "direct" else context).append(claim)
        evidence_nodes.update([claim["from"], claim["to"]])
    paths=[]
    if "follow" in q:
        if direction == "either":
            raise ValueError("A path needs direction from or to on the first hop")
        for step in direct:
            middle=step["to" if direction=="from" else "from"]
            for edge in graph["claims"].values():
                if step["id"]==edge["id"] or edge["from"]!=middle or edge["predicate"]!=q["follow"]:
                    continue
                if edge["role"]!="direct":
                    context.append(edge)
                else:
                    paths.append([step,edge])
                evidence_nodes.add(edge["to"])
    hit = paths if "follow" in q else direct
    status = "direct_records" if hit else ("context_only" if context else "not_established")
    if direct and context:
        status = "check_roles" if hit else "context_only"
    return dict(question=name, status=status, nodes=[graph["nodes"][k] for k in sorted(evidence_nodes)],
                claims=direct, context=context, links=alignments, paths=paths)


def run(corpus, plan):
    g = build(corpus, plan)
    results = {key:query(g,q) for key,q in unique(plan["queries"]).items()}
    return dict(graph=g, queries=results, request=plan["queries"],
                scope="Exact quote check; entity typing, semantics, conditions and alignment are reader judgments.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("corpus", "plan", "output"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    try:
        corpus, plan = (json.loads(path.read_text(encoding="utf-8-sig")) for path in [a.corpus,a.plan])
        report = run(corpus, plan)
        a.output.parent.mkdir(parents=True, exist_ok=True)
        with a.output.open("x", encoding="utf8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
            f.write("\n")
        g = report["graph"]
        print(g["integrity"], len(g["nodes"]), "nodes", len(g["claims"]), "claims", len(report["queries"]), "queries")
    except (ValueError, TypeError, KeyError, OSError) as error:
        p.exit(2, f"Graph build failed: {error}\n")


if __name__ == "__main__":
    main()

