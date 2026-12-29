# Adversarial Edge-Case Playbook — Nanopub Ledger

Reference for 3-graph Nanopublication structural and provenance integrity traps. `scripts/validate_nanopub.py` and `scripts/audit_output.py` are **warn-first** (exit `0` on semantic/RDF warnings; exit `1` only on provable `output_contract` / strict-JSON errors).

| Trap | Adversarial Example | Required Handling | Helper Signal |
|---|---|---|---|
| Assertion / provenance graph mixing | `prov:wasDerivedFrom` or `locator` placed inside the `assertion` graph, or `dc:creator` inside `assertion` | Keep scientific claim triples strictly in `assertion`, source derivation/quotes in `provenance`, and generator metadata/timestamps in `pubinfo`. | `graph_mixing` |
| Missing `prov:wasDerivedFrom` | Provenance graph exists but has no `prov:wasDerivedFrom` / `source_id` pointer | Every assertion must link back to a versioned source identifier (DOI, document ID, page/table locator, and shortest verbatim quote). | `missing_was_derived_from` |
| Invalid ORCID checksum | `0000-0002-1825-0098` (wrong ISO-7064 Mod 11-2 check digit; valid is `0097`) | Validate check digit across **all** ORCID strings (including URLs and prose), never guess missing digits. | `invalid_orcids` |
| Non-dereferenceable IRIs | `http://example.org/np1`, `http://localhost/a`, `file:///tmp/x`, or relative URI | Use persistent dereferenceable namespaces (DOI, ORCID, `purl.org/np/...`, or documented URN) in final exports; label illustrative placeholders explicitly. | `non_dereferenceable_iris`, `invalid_uris` |
| Duplicate assertions | Two distinct IDs (`np-1`, `np-2`) emit the exact same `(subject, predicate, object)` | Merge identical assertions from the same source version OR keep separate with explicit context/condition/version differences. | `duplicate_semantic_assertions`, `duplicate_quads` |
| Broken TriG / N-Quads serialization | Missing trailing `.`, unclosed `<...>`, or dropped quads during re-emission | Run `trig_roundtrip_check()` to confirm line syntax, graph count, and exact quad-count conservation. | `trig_roundtrip_check().conserved` |
