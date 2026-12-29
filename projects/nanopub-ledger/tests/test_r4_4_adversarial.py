"""Round-4 adversarial edge-case tests for nanopub-ledger/skill/scripts/validate_nanopub.py."""
from __future__ import annotations

from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import validate_nanopub as vn  # noqa: E402


def test_r4_json_graph_mixing_missing_derived_dup_and_bad_orcid() -> None:
    data = {
        "nanopublications": [
            {
                "id": "np-1",
                "uri": "http://example.org/np1",
                "assertion": {"subject": "DrugA", "predicate": "inhibits", "object": "TargetX", "locator": "p.3"},
                "provenance": {"note": "missing source pointer"},
                "pubinfo": {"creator": "https://orcid.org/0000-0002-1825-0098"},
            },
            {
                "id": "np-2",
                "uri": "https://purl.org/np/RA2",
                "assertion": {"subject": "druga", "predicate": "inhibits", "object": "targetx"},
                "provenance": {"wasDerivedFrom": "https://doi.org/10.1000/abc"},
                "pubinfo": {"creator": "https://orcid.org/0000-0002-1825-0097"},
            },
        ]
    }
    rep = vn.validate_nanopub_json(data)
    assert rep["graph_mixing"]
    assert "np-1" in rep["missing_was_derived_from"]
    assert rep["non_dereferenceable_iris"] == ["http://example.org/np1"]
    assert rep["duplicate_semantic_assertions"] == ["np-2==np-1"]
    assert "0000-0002-1825-0098" in rep["invalid_orcids"]
    assert "0000-0002-1825-0097" not in rep["invalid_orcids"]


def test_r4_nquads_mixing_duplicates_and_roundtrip() -> None:
    nq = (
        "<https://purl.org/np/R1#s> <http://www.w3.org/ns/prov#wasDerivedFrom> <https://doi.org/10.1000/a> <https://example.org/np/R1#assertion> .\n"
        "<https://purl.org/np/R1#s> <http://www.w3.org/ns/prov#wasDerivedFrom> <https://doi.org/10.1000/a> <https://example.org/np/R1#assertion> .\n"
        "<https://purl.org/np/R1#a> <http://example.org/p> <http://example.org/o> <https://purl.org/np/R1#provenance> .\n"
    )
    rep = vn.validate_nquads_text(nq)
    assert rep["graph_mixing"]
    assert rep["duplicate_quads"] == 1
    assert rep["has_was_derived_from"] is False
    assert rep["non_dereferenceable_iris"]
    rt = vn.trig_roundtrip_check(nq)
    assert rt["input_quads"] == 3 and rt["roundtrip_quads"] == 3 and rt["conserved"] is True
