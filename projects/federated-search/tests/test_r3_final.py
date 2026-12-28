"""Round-3 final tests for cross-DB query-equivalence, 6-link provenance trace, and systematic field gaps."""
from __future__ import annotations

import json
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_federated_provenance as afp  # noqa: E402
import audit_output as aud  # noqa: E402


def test_query_equivalence_provenance_and_systematic_field_gaps():
    replay_like = {
        "case_id": "fed-final-01",
        "status": "complete",
        "query_log": [
            {"id": "q1", "source": "crossref", "request": "TITLE:transformer AND PUB_YEAR:2020", "outcome": "read"},
            {"id": "q2", "source": "europepmc", "request": "TITLE:transformer AND PUB_YEAR:2020", "outcome": "read"},
            {"id": "q3", "source": "openalex", "request": "search=transformer&filter=publication_year:2023", "outcome": "read"},
        ],
        "deduplication": [{"action": "merge", "matching_field": "doi", "rows": ["q1:1", "q2:1"]}],
        "works": [
            {
                "work_id": "doi:10.1000/shared",
                "sources": ["crossref", "europepmc"],
                "fields": {
                    "doi": {"value": "10.1000/shared", "observations": [
                        {"source": "crossref", "query_id": "q1", "snapshot_path": "cr.json", "pointer": "/message/items/0/DOI"},
                        {"source": "europepmc", "query_id": "q2", "snapshot_path": "ep.json", "pointer": "/resultList/result/0/doi"},
                    ]},
                    "pmid": {"value": "12345678", "observations": [
                        {"source": "europepmc", "query_id": "q2", "snapshot_path": "ep.json", "pointer": "/resultList/result/0/pmid"},
                    ]},
                },
            },
            {
                "work_id": "doi:10.1000/oa-only",
                "sources": ["openalex"],
                "fields": {
                    "doi": {"value": "10.1000/oa-only", "observations": [
                        {"source": "openalex", "query_id": "q3", "snapshot_path": "oa.json", "pointer": "/results/0/doi"},
                    ]},
                },
            },
            {
                "work_id": "unresolved:missing-trace",
                "sources": ["crossref"],
                "fields": {"title": {"value": "No pointer", "observations": [{"source": "crossref"}]}},
            },
        ],
    }

    rep = afp.audit_provenance_and_gaps(replay_like)
    qe = rep["query_equivalence"]
    assert len(qe["syntax_alerts"]) == 1
    assert len(qe["unadapted_copy_paste"]) == 1
    assert qe["year_scope_asymmetry"] is True

    pt = rep["provenance_trace"]
    assert pt["total_works"] == 3 and pt["traced_works"] == 2
    assert pt["untraced_work_ids"] == ["unresolved:missing-trace"]

    sc = rep["source_coverage"]
    assert sc["exclusive_works_by_source"]["openalex"] == ["doi:10.1000/oa-only"]
    assert sc["pairwise_overlap"]["crossref&europepmc"] == 1
    # Crossref is missing pmid in 100% of its works -> systematic field gap
    cr_gap_fields = {g["field"] for g in sc["systematic_field_gaps"]["crossref"]}
    assert "pmid" in cr_gap_fields


def test_audit_output_includes_provenance_summary_and_rejects_placeholder(tmp_path: Path):
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({"case_id": "fed-final-02", "output_contract": ["case_id", "status", "works"]}), encoding="utf-8")

    ok_out = tmp_path / "ok.json"
    ok_out.write_text(json.dumps({
        "case_id": "fed-final-02",
        "status": "complete",
        "query_log": [{"id": "q1", "source": "crossref", "request": "query.title=attention", "outcome": "read"}],
        "works": [{"work_id": "doi:10.1000/a", "sources": ["crossref"], "original_locator": "cr.json#/0"}],
    }), encoding="utf-8")
    res = aud.audit_output(case_path, ok_out)
    assert res["status"] == "PASS"
    assert res["provenance_summary"]["trace_completeness_rate"] == 1.0

    bad_out = tmp_path / "bad.json"
    bad_out.write_text(json.dumps({
        "case_id": "fed-final-02",
        "status": "complete",
        "works": [{"work_id": "TODO fill later"}],
    }), encoding="utf-8")
    bad = aud.audit_output(case_path, bad_out)
    assert bad["status"] == "FAIL"
    assert any(f["code"] == "literal_placeholder" for f in bad["fix_items"])
