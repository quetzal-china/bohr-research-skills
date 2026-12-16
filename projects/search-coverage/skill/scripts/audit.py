"""Replay explicit local queries against a frozen, external known set."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from collections import defaultdict


def norm(s):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", str(s or "")).casefold()))


def doi(item):
    raw = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "",
                 str(item.get("doi") or "").strip().casefold())
    return raw if re.fullmatch(r"10\.\d{4,9}/\S+", raw) else ""


def digest(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def compare(a, b):
    """A title is a review lead, never sufficient proof."""
    x, y = doi(a), doi(b)
    same_title = bool(norm(a.get("title"))) and norm(a.get("title")) == norm(b.get("title"))
    shared = [k for k in ("title", "author", "year", "pmid", "pmcid", "accession")
              if norm(a.get(k)) and norm(b.get(k))]
    shared_ids = [k for k in shared if k in ("pmid", "pmcid", "accession")
                  and norm(a[k]) == norm(b[k])]
    if not (same_title or (x and x == y) or shared_ids):
        return None
    conflicts = [k for k in shared if norm(a[k]) != norm(b[k])]
    if x and y and x != y:
        conflicts.append("doi")
    if conflicts:
        return "review", "discordant:" + ",".join(conflicts)
    if x and x == y:
        return "verified", "doi"
    if shared_ids:
        return "verified", "+".join(shared_ids)
    return "review", "title_only"


def evaluate(q, row):
    if q.get("mode") == "retained":
        return "retrieved", [{"recorded_query": q["expression"]}]
    if q.get("years"):
        lo, hi = q["years"]
        if type(row.get("year")) is not int:
            return "missing_year", []
        if not lo <= row["year"] <= hi:
            return "year_window", []
    matches = [{"field": f, "term": term} for f in q["fields"] for term in q["terms"]
               if norm(term) in norm(row.get(f))]
    if matches:
        return "retrieved", matches
    if any(not norm(row.get(f)) for f in q["fields"]):
        return "missing_field", []
    return "term_absent_in_fields", []


def keys(row):
    if doi(row):
        yield "doi", doi(row)
    for name in ("title", "pmid", "pmcid", "accession"):
        if norm(row.get(name)):
            yield name, norm(row[name])


def freeze(rows):
    """Index independent references first. Preserve conflicting registrations intact."""
    groups, owners = defaultdict(list), defaultdict(set)
    ids, excluded = set(), []
    for row in rows:
        if not row.get("origin") or not row.get("reason") or not row.get("id") or row["id"] in ids:
            raise ValueError("Each reference needs a distinct id, origin and reason")
        ids.add(row["id"])
        if row.get("exclude_reason"):
            excluded.append(row)
        unit = ("doi", doi(row)) if doi(row) else ("row", row["id"])
        groups[unit].append(row)
        for key in keys(row):
            if key[0] != "title":
                owners[key].add(unit)

    # Every vertex in a shared-identifier component is held. Do not merge
    # different DOI units, even when an identifier connects them transitively.
    components, linked = {}, defaultdict(set)
    for key, units in owners.items():
        if len(units) < 2:
            continue
        anchor = min(units, key=str)
        for unit in units:
            linked[anchor].add(unit)
            linked[unit].add(anchor)
    for start in linked:
        if start in components:
            continue
        stack, component = [start], set()
        while stack:
            unit = stack.pop()
            if unit in component:
                continue
            component.add(unit)
            stack.extend(linked[unit] - component)
        component_id = digest(sorted(component, key=str))[:16]
        for unit in component:
            components[unit] = component_id
    refs, aliases, inherited, pending = {}, [], defaultdict(dict), {}
    index, excluded_keys, stable = defaultdict(set), defaultdict(set), {}
    fields = ("pmid", "pmcid", "accession", "title", "author", "year")
    for unit, members in groups.items():
        if all(r.get("exclude_reason") for r in members):
            for row in members:
                for key in keys(row):
                    if key[0] != "title":
                        excluded_keys[key].add(row["id"])
            continue
        disputed = [f for f in fields if len({norm(r[f]) for r in members if norm(r.get(f))}) > 1]
        if any(r.get("exclude_reason") for r in members):
            disputed.append("eligibility")
        all_keys = {k for r in members for k in keys(r)}
        shared = sorted(k for k in all_keys if k[0] != "title" and len(owners[k]) > 1)
        if disputed or shared:
            # Reserve one accounting unit. No member is selected as the true record.
            target = "pending-" + digest(unit)[:16]
            while target in ids:
                target = "_" + target
            ids.add(target)
            refs[target] = {"id": target, "pending": True}
            if unit[0] == "doi":
                refs[target]["doi"] = unit[1]
            pending[target] = dict(component=components.get(unit, digest([unit])[:16]), decision="pending",
                                   conflicting_fields=disputed, shared_ids=shared,
                                   members=sorted(members, key=lambda r: str(r["id"])))
        else:
            target = members[0]["id"]
            ref = refs[target] = dict(members[0])
            for other in members[1:]:
                for f in fields:
                    if not norm(ref.get(f)) and norm(other.get(f)):
                        ref[f] = other[f]
                        inherited[target][f] = {"id": other["id"], "origin": other["origin"]}
                if other.get("retracted") and not ref.get("retracted"):
                    ref["retracted"] = other["retracted"]
                    inherited[target]["retracted"] = {"id": other["id"], "origin": other["origin"]}
                aliases.append({"canonical": target, "alias": other})
        stable[target] = f"{unit[0]}:{unit[1]}"
        for key in all_keys:
            index[key].add(target)
    return refs, aliases, excluded, inherited, pending, index, stable, excluded_keys


def run(data):
    for k in ("case_id", "question", "reference_version", "sources", "queries"):
        if not data.get(k):
            raise ValueError(f"Missing {k}")
    queries = data["queries"]
    n = data["baseline_queries"]
    if type(n) is not int or not 1 <= n <= len(queries) or len({q["id"] for q in queries}) != len(queries):
        raise ValueError("Check baseline length and unique query IDs")
    refs, aliases, excluded, inherited, pending, index, stable, excluded_keys = freeze(data["references"])
    n_resolved = len(refs) - len(pending)
    ledger = {i: [] for i in refs}
    covered, steps, cautions, by_source = set(), [], [], defaultdict(set)
    if pending:
        cautions.append(["pending_references", sorted(pending)])
    for (field, value), group in index.items():
        if field == "title" and len(group) > 1:
            cautions.append(["reference_title_collision", sorted(group)])
    for i, ref in refs.items():
        if i not in pending and not any(k != "title" for k, _ in keys(ref)):
            cautions.append(["no_strong_reference_id", i])
        if ref.get("retracted"):
            cautions.append(["retracted_in_known_set", i])
    observed = False
    for q in queries:
        if q.get("mode", "local") == "local":
            if (not isinstance(q["fields"], list) or not q["fields"] or not isinstance(q["terms"], list)
                    or not q["terms"] or not all(norm(t) for t in q["terms"])):
                raise ValueError("Use explicit nonempty fields and terms")
            if "years" in q and (len(q["years"]) != 2 or any(type(y) is not int for y in q["years"])
                                  or q["years"][0] > q["years"][1]):
                raise ValueError("Use an ordered pair of integer years")
        elif q.get("mode") != "retained" or not q.get("expression"):
            raise ValueError("Retained mode needs the original query expression")
        src = data["sources"][q["source"]]
        status = src["status"]
        if status in ("ok", "partial") and not isinstance(src.get("records"), list):
            raise ValueError("A successful source must supply records, even for an empty response")
        if status not in ("ok", "partial"):
            if src.get("records"):
                raise ValueError("Use partial for retained records plus an error")
        if status != "ok":
            cautions.append([q["id"], status, src.get("detail")])
        events = defaultdict(list)
        returned = []
        for rec in src.get("records") or []:
            if not rec.get("locator"):
                raise ValueError("Missing original source locator")
            gate, evidence = evaluate(q, rec)
            matched = []
            record_keys = tuple(keys(rec))
            possible = set().union(*(index.get(k, set()) for k in record_keys))
            strong = set().union(*(index.get(k, set()) for k in record_keys if k[0] != "title"))
            excluded_ids = sorted(set().union(*(excluded_keys.get(k, set()) for k in record_keys)))
            for i in sorted(possible):
                if i in pending:
                    verdict, basis = "review", "pending_reference"
                elif excluded_ids:
                    verdict, basis = "review", "excluded_identifier"
                elif len(strong) > 1:
                    verdict, basis = "review", "incompatible_reference_ids"
                else:
                    verdict, basis = compare(refs[i], rec)
                matched.append(dict(ref=i, identity=verdict, basis=basis))
                events[i].append(dict(identity=verdict, basis=basis, record=rec,
                                      gate=gate, evidence=evidence))
            if gate == "retrieved":
                screening = "excluded_reference" if excluded_ids else "check_relevance"
                returned.append(dict(record=rec, matches=evidence, links=matched,
                                     excluded_links=excluded_ids,
                                     screening="inspect_links" if matched else screening))
        before = covered.copy()
        hits, unresolved = set(), set()
        for i in refs:
            items = events[i]
            confirmed = [e for e in items if e["identity"] == "verified"]
            if i in pending:
                cause = "pending_reference"
                if any(e["gate"] == "retrieved" for e in items):
                    unresolved.add(i)
            elif any(e["gate"] == "retrieved" for e in confirmed):
                cause = "hit"
                covered.add(i)
                hits.add(i)
            elif any(e["gate"] == "retrieved" for e in items):
                cause = "identity_review"
                unresolved.add(i)
            elif confirmed:
                cause = sorted({e["gate"] for e in confirmed})
            elif items:
                cause = "identity_review"
            elif status != "ok":
                cause = "incomplete_source"
            else:
                cause = "not_linked_in_snapshot"
            ledger[i].append(dict(query=q["id"], outcome=cause, observations=items))
            if any(e["identity"] == "review" for e in items):
                cautions.append([q["id"], "check_identity", i])
        by_source[q["source"]].update(hits)
        measurable = status == "ok" or bool(src.get("records"))
        observed = observed or measurable
        sample = "complete" if status == "ok" else ("partial" if measurable else "unavailable")
        steps.append(dict(query=q, source_status=status, candidates=returned,
                          measurement=sample,
                          query_coverage=len(hits)/len(refs) if refs and measurable else None,
                          marginal_gain=len(covered-before)/len(refs) if refs and measurable else None,
                          hits=sorted(hits), repeated_hits=sorted(hits & before),
                          unresolved_links=sorted(unresolved),
                          retrieved_rows=len(returned), new_hits=sorted(covered-before),
                          covered=sorted(covered), missed=sorted(refs.keys()-covered),
                          pending_returned=sorted(unresolved & pending.keys()),
                          confirmed_keys=sorted(stable[i] for i in covered),
                          conditional_coverage=len(covered)/n_resolved if observed and n_resolved else None,
                          identity_interval=([len(covered)/len(refs), (len(covered)+len(pending))/len(refs)]
                                             if observed and refs else None),
                          coverage=len(covered)/len(refs) if refs else None,
                          omission=(len(refs)-len(covered))/len(refs) if refs else None))
    base = set(steps[n-1]["covered"])
    has_baseline = any(step["measurement"] != "unavailable" for step in steps[:n])
    has_followup = any(step["measurement"] != "unavailable" for step in steps[n:])
    return dict(case_id=data["case_id"], question=data["question"], reference_version=data["reference_version"],
                reference_sha256=digest(data["references"]), replay_sha256=digest(data),
                reference_count=len(refs), aliases=aliases, excluded=excluded,
                pending_references=pending, pending_count=len(pending),
                resolved_count=n_resolved, pending_fraction=len(pending)/len(refs) if refs else None,
                reference_basis="One slot per DOI or non-DOI row after exclusions. Pending slots stay uncredited.",
                other_unconfirmed=sorted(refs.keys()-covered-pending.keys()),
                hits_by_source={key: sorted(values) for key, values in by_source.items()},
                observed_gain=((len(covered)-len(base))/len(refs)
                               if refs and has_baseline and has_followup else None),
                baseline_queries=n, baseline_hits=sorted(base),
                first_seen_after_baseline=sorted(covered-base),
                recovered=sorted(covered-base) if has_baseline else None,
                residual=sorted(refs.keys()-covered), queries=steps,
                matrix=[dict(reference=a, unit_key=stable[i], alias_evidence=inherited.get(i, {}), history=ledger[i])
                        for i, a in refs.items()],
                status="no_denominator" if not refs else ("partial" if cautions else "complete_local_replay"),
                uncertainty=cautions, scope="Observed retained records only; unverified links do not count.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    try:
        result = run(json.loads(args.manifest.read_text(encoding="utf-8-sig")))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2, ensure_ascii=False)
    except (ValueError, TypeError, KeyError, OSError, AttributeError) as error:
        p.exit(2, f"Replay failed: {error}\n")
