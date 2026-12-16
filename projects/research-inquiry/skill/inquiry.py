"""Run a local evidence search, check links and stress-test declared conclusions."""
import argparse
import hashlib
import json
from pathlib import Path
from collections import defaultdict


def unique(items):
    result = {}
    for row in items:
        key = row["id"]
        if not isinstance(key, str) or not key.strip() or key in result:
            raise ValueError(f"Missing or duplicate id {key!r}")
        result[key] = row
    return result


def normalize(text):
    return " ".join(text.split()).casefold()


def documents(spec, root):
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected a source directory")
    for key, item in spec.items():
        meta = {**item, "family": item.get("family") or key}
        if item.get("excluded"):
            yield key, {**meta, "state": "excluded"}, []
            continue
        try:
            filename = Path(item["file"])
            if filename.anchor or ".." in filename.parts:
                raise ValueError("not a relative file")
            file = root
            for part in filename.parts:
                file = file / part
                if file.is_symlink() or getattr(file.lstat(), "st_file_attributes", 0) & 0x400:
                    raise ValueError("link")
            if not file.resolve().is_relative_to(root) or not file.is_file():
                raise ValueError("not an in-scope file")
            if file.suffix.lower() not in {".txt", ".md", ".json", ".jsonl", ".csv", ".tsv"}:
                raise ValueError("extract UTF-8 text first")
            data = file.read_bytes()
            meta["observed_sha256"] = hashlib.sha256(data).hexdigest()
            if item.get("sha256") and meta["observed_sha256"] != item["sha256"]:
                yield key, {**meta, "state": "version_changed"}, []
                continue
            text = data.decode("utf-8-sig")
            if "\x00" in text:
                raise ValueError("binary input")
            lines = text.splitlines()
            yield key, {**meta, "state": "read" if text.strip() else "empty"}, lines
        except (OSError, ValueError) as exc:
            yield key, {**meta, "state": "unreadable", "reason": type(exc).__name__}, []


def run(plan, root):
    source = unique(plan["sources"])
    steps = unique(plan["steps"])
    evidence = unique(plan.get("evidence", []))
    claims = unique(plan.get("claims", []))
    if not steps or not source or not plan["question"].strip():
        raise ValueError("Supply a question, sources and steps")
    inventory, lines, by_source = {}, {}, defaultdict(set)
    for key, meta, text in documents(source, root):
        inventory[key] = meta
        lines[key] = text
        if meta["state"] == "read":
            by_source[meta["family"]].add(key)
    aliases = defaultdict(list)
    for key, meta in inventory.items():
        if meta["state"] == "read":
            aliases[meta["observed_sha256"]].append(key)
    log, recalled, cache, hit_lines = [], {}, {}, defaultdict(set)
    for key, step in steps.items():
        depends = step.get("after", [])
        if set(depends) - recalled.keys():
            raise ValueError(f"Order {key} after its prerequisites")
        scope = list(dict.fromkeys(step.get("scope", list(source))))
        if not scope or set(scope) - source.keys():
            raise ValueError(f"Unknown or empty scope for {key}")
        terms = list(dict.fromkeys(normalize(t) for t in step["terms"]))
        if not terms or "" in terms:
            raise ValueError(f"No search terms for {key}")
        hits = []
        for doc in scope:
            if inventory[doc]["state"] != "read":
                continue
            for term in terms:
                token = (doc, term)
                if token not in cache:
                    cache[token] = [i for i, text in enumerate(lines[doc], 1) if term in normalize(text)]
                if cache[token]:
                    hits.append(dict(source=doc, term=term, lines=cache[token]))
                    hit_lines[key, doc].update(cache[token])
        recalled[key] = {r["source"] for r in hits}
        readable = {k for k in scope if inventory[k]["state"] == "read"}
        log.append(dict(request=step, hits=hits, no_hits=sorted(readable-recalled[key]),
                        unavailable=sorted(set(scope)-readable),
                        unresolved_prerequisites=[k for k in depends if not recalled[k]],
                        state="found" if hits else "no_match" if readable else "no_readable_source"))
    links = {}
    for key, edge in evidence.items():
        step, doc, quote = edge["step"], edge["source"], edge["quote"]
        if doc not in source or step not in steps or not quote.strip():
            raise ValueError(f"Invalid evidence {key}")
        record = dict(edge, family=inventory[doc]["family"])
        links[key] = record
        if doc not in recalled[step]:
            record["state"] = "not_retrieved"
            continue
        candidates = []
        for number, text in enumerate(lines[doc], 1):
            if edge.get("line") is not None and edge["line"] != number:
                continue
            start = text.find(quote)
            while start >= 0:
                candidates.append(dict(line=number, begin=start, end=start+len(quote)))
                start = text.find(quote, start+1)
        record["locations"] = candidates
        if len(candidates) == 1:
            number = candidates[0]["line"]
            nearest = min(hit_lines[step, doc], key=lambda i: (abs(i-number), i))
            record["nearest_hit_line"] = nearest
            record["line_sha256"] = hashlib.sha256(lines[doc][number-1].encode("utf8")).hexdigest()
            if lines[doc][number-1].strip() != quote.strip():
                record["review_surrounding_text"] = True
            if nearest != number:
                record["review_context"] = True
        record["state"] = ("linked" if len(candidates) == 1 else
                           "ambiguous" if candidates else "quote_missing")
    groups = {"family:"+k: sorted(v) for k, v in by_source.items()}
    for checksum, ids in aliases.items():
        if len(ids) > 1:
            groups["same_bytes:"+checksum] = sorted(ids)
    for label, ids in plan.get("stress", {}).items():
        if not ids or set(ids)-source.keys():
            raise ValueError(f"Check stress group {label}")
        groups["scenario:"+label] = ids
    ordered = set()
    for key, claim in claims.items():
        if set(claim.get("requires", [])) - ordered:
            raise ValueError(f"Declare upstream conclusions before {key}")
        ordered.add(key)
        needs = claim["needs"]
        against = claim.get("counter", [])
        if not needs or any(not isinstance(g, list) or not g for g in needs):
            raise ValueError(f"Nonempty evidence groups required for {key}")
        if (set(against) | {x for g in needs for x in g}) - links.keys():
            raise ValueError(f"Unknown evidence for {key}")

    def assess(removed):
        def valid(k):
            return links[k]["source"] not in removed and links[k]["state"] == "linked"
        states = {}
        for key, claim in claims.items():
            support = [[k for k in group if valid(k)] for group in claim["needs"]]
            missing = [i for i, group in enumerate(support, 1) if not group]
            counter = claim.get("counter", [])
            blocked = [c for c in claim.get("requires", []) if states[c]["state"] != "linked"]
            absent = [x for x in counter if not valid(x)]
            status = ("blocked" if blocked else "source_gap" if missing else
                      "counter_unavailable" if absent else "check_counter" if counter else "linked")
            states[key] = dict(state=status, blocked_by=blocked, available_by_group=support,
                               missing_groups=missing, counter_available=[x for x in counter if valid(x)],
                               counter_unavailable=absent)
        return states

    # 'requires' declares scientific dependencies. Step order alone is not one.
    full = assess(set())
    loss = defaultdict(dict)
    for label, removed in groups.items():
        for key, trial in assess(set(removed)).items():
            if trial != full[key]:
                loss[key][label] = trial
    conclusions = []
    for key, claim in claims.items():
        shared = {}
        for i, group in enumerate(claim["needs"], 1):
            if len(group) > 1:
                same = [label for label, docs in groups.items()
                        if sum(links[k]["source"] in docs for k in set(group)) >= 2]
                if same:
                    shared[str(i)] = same
        conclusions.append(dict(claim, **full[key], sensitive_to=loss[key], shared_alternatives=shared))
    incomplete = (any(r["state"] not in {"excluded", "read"} for r in inventory.values())
                  or any(r["state"] != "found" for r in log)
                  or any(r["state"] != "linked" for r in links.values())
                  or any(c["state"] in {"source_gap", "counter_unavailable", "blocked"} for c in conclusions))
    return dict(question=plan["question"], retrieval_status="partial" if incomplete else "executed",
                inventory=inventory, steps=log, distinct_term_file_scans=len(cache),
                evidence=links, conclusions=conclusions, groups_removed=groups,
                limitations="Literal, single-line matching. Links and stress groups do not prove scientific validity or independence.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("--root", type=Path, help="Allowed directory, default: plan directory")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
        out = run(plan, args.root or args.plan.parent)
        args.result.parent.mkdir(parents=True, exist_ok=True)
        with args.result.open("x", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
            f.write("\n")
    except (AttributeError, KeyError, TypeError, ValueError, OSError) as err:
        parser.exit(2, f"Inquiry failed: {err}\n")
    print(out["retrieval_status"], len(out["steps"]), "steps,", len(out["conclusions"]), "conclusions")


if __name__ == "__main__":
    main()

