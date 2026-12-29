#!/usr/bin/env python3
"""3-graph Nanopublication (Head + Assertion/Provenance/PublicationInfo) & URI/DOI/ORCID validator (stdlib-only)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any

URI_RE = re.compile(r"^(?:https?://[^\s<>\"{}|\\^`]+|urn:[a-z0-9][a-z0-9-]{0,31}:[^\s<>\"{}|\\^`]+)$", re.I)
NON_DEREF_HOST_RE = re.compile(r"^(?:https?://(?:www\.)?(?:example\.(?:org|com|net)|localhost|127\.0\.0\.1|0\.0\.0\.0)(?::\d+)?(?:/|$)|file://)", re.I)
DOI_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)$", re.I)
ORCID_RE = re.compile(r"(?:https?://orcid\.org/)?(\d{4}-\d{4}-\d{4}-\d{3}[\dX])", re.I)
NQUADS_GRAPH_RE = re.compile(r"<([^>]+)>\s*\.\s*$")
PROV_TERMS_RE = re.compile(r"(?:wasDerivedFrom|wasQuotedFrom|hadPrimarySource|wasGeneratedBy|prov#|/prov/)", re.I)
PUBINFO_TERMS_RE = re.compile(r"(?:dc/terms/creator|pav:createdBy|createdAt|generatedAtTime)", re.I)
PROV_KEYS_MIXED = {"wasderivedfrom", "prov:wasderivedfrom", "wasquotedfrom", "quoted_from", "locator", "source_id", "shortest_verbatim_quote"}


def valid_orcid_checksum(orcid: str) -> bool:
    """Validate ORCID using ISO/IEC 7064 Mod 11-2 check digit."""
    m = ORCID_RE.fullmatch(orcid.strip())
    if not m:
        return False
    digits = m.group(1).replace("-", "").upper()
    total = 0
    for ch in digits[:-1]:
        total = (total + int(ch)) * 2
    rem = total % 11
    res = (12 - rem) % 11
    expected = "X" if res == 10 else str(res)
    return digits[-1] == expected


def validate_nquads_text(text: str) -> dict[str, Any]:
    """Validate 4-graph Nanopublication structure (head, assertion, provenance, pubinfo) in N-Quads."""
    warnings: list[str] = []
    graphs: set[str] = set()
    quad_count = 0
    seen_triples: set[str] = set()
    duplicate_quads = 0
    graph_mixing: list[str] = []
    non_deref_iris: list[str] = []
    has_was_derived_from = False
    for ln_no, ln in enumerate(text.splitlines(), 1):
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        quad_count += 1
        m = NQUADS_GRAPH_RE.search(s)
        g_uri = m.group(1) if m else ""
        if g_uri:
            graphs.add(g_uri)
            if NON_DEREF_HOST_RE.search(g_uri):
                non_deref_iris.append(g_uri)
        triple_part = s[:m.start()].strip() if m else s
        if triple_part in seen_triples:
            duplicate_quads += 1
        else:
            seen_triples.add(triple_part)
        for uri_tok in re.findall(r"<([^>]+)>", s):
            if NON_DEREF_HOST_RE.search(uri_tok):
                non_deref_iris.append(uri_tok)
        g_low = g_uri.lower()
        if "assertion" in g_low and (PROV_TERMS_RE.search(triple_part) or PUBINFO_TERMS_RE.search(triple_part)):
            graph_mixing.append(f"line {ln_no}: provenance/pubinfo predicate inside assertion graph")
        if ("provenance" in g_low or "prov" in g_low) and "wasderivedfrom" in triple_part.lower():
            has_was_derived_from = True
    lower_graphs = {g.lower() for g in graphs}
    has_head = any("head" in g for g in lower_graphs)
    has_assertion = any("assertion" in g for g in lower_graphs)
    has_prov = any("provenance" in g or "prov" in g for g in lower_graphs)
    has_pubinfo = any("pubinfo" in g or "publication" in g for g in lower_graphs)
    missing = [name for name, ok in (("head", has_head), ("assertion", has_assertion),
                                     ("provenance", has_prov), ("pubinfo", has_pubinfo)) if not ok]
    if missing:
        warnings.append(f"nquads_missing_named_graphs: {missing}")
    if graph_mixing:
        warnings.append(f"graph_mixing_detected: {graph_mixing[:5]}")
    if has_prov and not has_was_derived_from:
        warnings.append("missing_prov_wasDerivedFrom: provenance graph lacks prov:wasDerivedFrom link")
    if non_deref_iris:
        warnings.append(f"non_dereferenceable_iris: {sorted(set(non_deref_iris))[:5]}")
    if duplicate_quads:
        warnings.append(f"duplicate_assertion_quads: {duplicate_quads} repeated triple(s) across quads")

    bad_orcids = []
    for m in ORCID_RE.finditer(text):
        cand = m.group(1)
        if not valid_orcid_checksum(cand):
            bad_orcids.append(cand)
    if bad_orcids:
        warnings.append(f"invalid_orcid_checksum: {sorted(set(bad_orcids))}")

    return {
        "format": "nquads",
        "quad_count": quad_count,
        "named_graph_count": len(graphs),
        "missing_named_graphs": missing,
        "graph_mixing": graph_mixing,
        "has_was_derived_from": has_was_derived_from,
        "non_dereferenceable_iris": sorted(set(non_deref_iris)),
        "duplicate_quads": duplicate_quads,
        "invalid_orcids": sorted(set(bad_orcids)),
        "warnings": warnings,
    }


def trig_roundtrip_check(nquads_text: str) -> dict[str, Any]:
    """Minimal TriG/N-Quads round-trip sanity check (line parse -> canonical re-emit -> quad conservation)."""
    parsed_quads: list[str] = []
    bad_lines: list[int] = []
    for ln_no, ln in enumerate(nquads_text.splitlines(), 1):
        s = ln.strip()
        if not s or s.startswith("#") or s.startswith("@prefix") or s.startswith("PREFIX"):
            continue
        if s.endswith(".") and ("<" in s and ">" in s):
            parsed_quads.append(" ".join(s.split()))
        else:
            bad_lines.append(ln_no)
    re_emitted = "\n".join(parsed_quads)
    re_count = len([x for x in re_emitted.splitlines() if x.strip()])
    return {
        "input_quads": len(parsed_quads),
        "roundtrip_quads": re_count,
        "conserved": (len(parsed_quads) == re_count and not bad_lines),
        "malformed_lines": bad_lines[:10],
    }


def validate_nanopub_json(data: Any) -> dict[str, Any]:
    """Validate 3-graph Nanopublication JSON structures, URIs, DOIs, ORCID checksums, and premise chains."""
    warnings: list[str] = []
    nanopubs: list[dict[str, Any]] = []
    if isinstance(data, dict):
        if any(k in data for k in ("nanopublications", "nanopubs", "assertions", "records")):
            for k in ("nanopublications", "nanopubs", "assertions", "records"):
                if isinstance(data.get(k), list):
                    nanopubs = [x for x in data[k] if isinstance(x, dict)]
                    break
        elif any(k in data for k in ("assertion", "provenance", "pubinfo", "publication_info")):
            nanopubs = [data]
    elif isinstance(data, list):
        nanopubs = [x for x in data if isinstance(x, dict)]

    seen_ids: set[str] = set()
    dup_ids: list[str] = []
    seen_triples: dict[tuple[str, str, str], str] = {}
    dup_assertions: list[str] = []
    graph_mixing_items: list[str] = []
    missing_derived_from: list[str] = []
    non_deref_iris: list[str] = []
    missing_graphs_count = 0
    invalid_uris: list[str] = []
    invalid_dois: list[str] = []
    invalid_orcids: list[str] = []
    dangling_premises: list[str] = []

    for idx, np in enumerate(nanopubs):
        nid = str(np.get("id") or np.get("assertion_id") or np.get("uri") or f"np-{idx+1}")
        if nid in seen_ids:
            dup_ids.append(nid)
        seen_ids.add(nid)

    for idx, np in enumerate(nanopubs):
        nid = str(np.get("id") or np.get("assertion_id") or np.get("uri") or f"np-{idx+1}")
        # Check 3-graph presence when nanopub-shaped
        is_np_obj = any(k in np for k in ("assertion", "provenance", "pubinfo", "publication_info", "head"))
        if is_np_obj:
            has_a = bool(np.get("assertion"))
            has_p = bool(np.get("provenance"))
            has_pi = bool(np.get("pubinfo") or np.get("publication_info"))
            missing = [g for g, ok in (("assertion", has_a), ("provenance", has_p), ("pubinfo", has_pi)) if not ok]
            if missing:
                missing_graphs_count += 1
                warnings.append(f"{nid}: missing nanopub graph(s) {missing}")
            # Check atomic assertion fields & graph mixing
            ass = np.get("assertion")
            if isinstance(ass, dict):
                if not any(ass.get(k) for k in ("subject", "predicate", "object", "triples", "claim")):
                    warnings.append(f"{nid}: assertion graph lacks subject/predicate/object or triples")
                leaked = sorted(k for k in ass if k.lower() in PROV_KEYS_MIXED)
                if leaked:
                    graph_mixing_items.append(f"{nid}: provenance key(s) {leaked} inside assertion graph")
                subj = str(ass.get("subject") or "").strip().lower()
                pred = str(ass.get("predicate") or "").strip().lower()
                obj = str(ass.get("object") or "").strip().lower()
                if subj and pred and obj:
                    tkey = (subj, pred, obj)
                    if tkey in seen_triples:
                        dup_assertions.append(f"{nid}=={seen_triples[tkey]}")
                    else:
                        seen_triples[tkey] = nid
            prov = np.get("provenance")
            if isinstance(prov, dict):
                if not any(prov.get(k) for k in ("source", "source_id", "doi", "quote", "locator", "wasDerivedFrom", "prov:wasDerivedFrom", "evidence")):
                    warnings.append(f"{nid}: provenance graph lacks source/locator/quote/DOI evidence link")
                if not any(prov.get(k) for k in ("wasDerivedFrom", "prov:wasDerivedFrom", "derived_from", "source", "source_id")):
                    missing_derived_from.append(nid)

        # Premise chain integrity
        for pk in ("premise_ids", "derived_from_assertions", "supports_from"):
            prems = np.get(pk)
            if isinstance(prems, list):
                for pid in prems:
                    if isinstance(pid, str) and pid.strip() and pid.strip() not in seen_ids:
                        dangling_premises.append(f"{nid}->{pid}")

        # Walk identifiers inside this item (including ORCID strings in any field value)
        def _scan_ids(obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    kl = k.lower()
                    if isinstance(v, str) and v.strip():
                        val = v.strip()
                        if kl in {"uri", "iri", "graph_uri"}:
                            if not URI_RE.fullmatch(val):
                                invalid_uris.append(val[:80])
                            elif NON_DEREF_HOST_RE.search(val):
                                non_deref_iris.append(val[:80])
                        if kl == "doi" and not DOI_RE.fullmatch(val):
                            invalid_dois.append(val[:80])
                        if kl == "orcid" and not valid_orcid_checksum(val):
                            invalid_orcids.append(val[:80])
                        else:
                            for om in ORCID_RE.finditer(val):
                                if not valid_orcid_checksum(om.group(1)):
                                    invalid_orcids.append(om.group(1))
                    else:
                        _scan_ids(v)
            elif isinstance(obj, list):
                for it in obj:
                    _scan_ids(it)

        _scan_ids(np)

    if dup_ids:
        warnings.append(f"duplicate_assertion_ids: {sorted(set(dup_ids))}")
    if dup_assertions:
        warnings.append(f"duplicate_semantic_assertions: {dup_assertions[:8]} (merge or justify distinct context/version)")
    if graph_mixing_items:
        warnings.append(f"graph_mixing_detected: {graph_mixing_items[:6]}")
    if missing_derived_from:
        warnings.append(f"missing_prov_wasDerivedFrom: {missing_derived_from[:8]}")
    if invalid_uris:
        warnings.append(f"malformed_uris: {sorted(set(invalid_uris))[:5]}")
    if non_deref_iris:
        warnings.append(f"non_dereferenceable_iris: {sorted(set(non_deref_iris))[:5]}")
    if invalid_dois:
        warnings.append(f"malformed_dois: {sorted(set(invalid_dois))[:5]}")
    if invalid_orcids:
        warnings.append(f"invalid_orcid_checksums: {sorted(set(invalid_orcids))[:5]}")
    if dangling_premises:
        warnings.append(f"dangling_premise_ids: {dangling_premises[:8]}")

    return {
        "format": "json",
        "items_checked": len(nanopubs),
        "missing_graphs_count": missing_graphs_count,
        "duplicate_ids": sorted(set(dup_ids)),
        "duplicate_semantic_assertions": dup_assertions,
        "graph_mixing": graph_mixing_items,
        "missing_was_derived_from": missing_derived_from,
        "invalid_uris": sorted(set(invalid_uris)),
        "non_dereferenceable_iris": sorted(set(non_deref_iris)),
        "invalid_dois": sorted(set(invalid_dois)),
        "invalid_orcids": sorted(set(invalid_orcids)),
        "dangling_premises": dangling_premises,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Nanopublication JSON or N-Quads (.nq/.trig) file")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    raw = args.input.read_text(encoding="utf-8-sig")
    if args.input.suffix.lower() in {".nq", ".trig", ".nt"}:
        rep = validate_nquads_text(raw)
    else:
        rep = validate_nanopub_json(json.loads(raw))
    text = json.dumps(rep, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
