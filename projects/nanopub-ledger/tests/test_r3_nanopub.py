"""Round-3 tests for 3-graph Nanopublication validation and URI/DOI/ORCID checksum checks."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import validate_nanopub as vn  # noqa: E402


def test_orcid_checksum_and_nquads_validation():
    assert vn.valid_orcid_checksum("0000-0002-1825-0097") is True
    assert vn.valid_orcid_checksum("https://orcid.org/0000-0001-5109-3700") is True
    assert vn.valid_orcid_checksum("0000-0002-1825-0098") is False

    nq_good = (
        "<https://purl.org/np/RA1> <http://www.nanopub.org/nschema#hasAssertion> <https://purl.org/np/RA1#assertion> <https://purl.org/np/RA1#head> .\n"
        "<https://purl.org/np/RA1#s> <https://purl.org/np/RA1#p> \"1.0\" <https://purl.org/np/RA1#assertion> .\n"
        "<https://purl.org/np/RA1#assertion> <http://www.w3.org/ns/prov#wasDerivedFrom> <https://doi.org/10.1000/abc> <https://purl.org/np/RA1#provenance> .\n"
        "<https://purl.org/np/RA1> <http://purl.org/pav/createdBy> <https://orcid.org/0000-0002-1825-0097> <https://purl.org/np/RA1#pubinfo> .\n"
    )
    ok = vn.validate_nquads_text(nq_good)
    assert ok["missing_named_graphs"] == [] and ok["invalid_orcids"] == [] and ok["warnings"] == []

    nq_bad = "<https://example.org/s> <https://example.org/p> \"1\" <https://example.org/np1#assertion> .\n# ORCID 0000-0002-1825-0098\n"
    bad = vn.validate_nquads_text(nq_bad)
    assert set(bad["missing_named_graphs"]) == {"head", "provenance", "pubinfo"}
    assert bad["invalid_orcids"] == ["0000-0002-1825-0098"]


def test_validate_nanopub_json_and_warn_first_audit(tmp_path: Path):
    payload = {
        "case_id": "np-01",
        "nanopublications": [
            {
                "id": "NP1",
                "assertion": {"subject": "ModelA", "predicate": "reduces", "object": "error"},
                "provenance": {"doi": "bad-doi", "quote": "ModelA reduced error"},
                "pubinfo": {"orcid": "0000-0002-1825-0098", "uri": "not-a-uri"},
                "premise_ids": ["NP999"],
                "condition": "in-domain",
            },
            {"id": "NP2", "assertion": {"subject": "X"}},
        ],
    }
    rep = vn.validate_nanopub_json(payload)
    assert rep["missing_graphs_count"] == 1
    assert rep["invalid_dois"] == ["bad-doi"]
    assert rep["invalid_orcids"] == ["0000-0002-1825-0098"]
    assert rep["invalid_uris"] == ["not-a-uri"]
    assert rep["dangling_premises"] == ["NP1->NP999"]

    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({"case_id": "np-01", "output_contract": ["case_id", "nanopublications"]}), encoding="utf-8")
    out_path = tmp_path / "result.json"
    out_path.write_text(json.dumps(payload), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / "audit_output.py"), "--case", str(case_path), "--output", str(out_path)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 0
    res = json.loads(proc.stdout)
    assert res["metrics"]["invalid_orcids"] == 1
    assert any("nanopub_graph:" in w for w in res["warnings"])
