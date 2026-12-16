import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill" / "scripts"))

from replay import normalize_doi, replay


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def run_manifest(tmp_path, queries):
    manifest = tmp_path / "manifest.json"
    write_json(manifest, {"case_id": "test-synthetic-logic", "queries": queries})
    return replay(manifest)


def test_public_example_three_source_replay():
    result = replay(ROOT / "examples" / "manifest.json")
    assert result["status"] == "complete"
    assert result["coverage"]["input_rows"] == 4
    assert result["coverage"]["unique_works"] == 2
    assert result["coverage"]["merged_rows"] == 2
    assert result["uncertainty"]["incomplete_query_ids"] == []
    work = next(work for work in result["works"] if len(work["sources"]) == 3)
    assert work["fields"]["doi"]["selected"]["source"] == "crossref"
    assert work["fields"]["title"]["selected"]["pointer"] == "/citation_title/0"
    assert work["fields"]["doi"]["selected"]["pointer"] == "/message/DOI"
    assert work["fields"]["year"]["selected"]["pointer"] == "/citation_date/0"
    assert work["fields"]["year"]["value"] == 2022
    assert work["fields"]["pmid"]["value"] == "35358227"
    assert work["fields"]["pmcid"]["selected"]["pointer"] == "/resultList/result/0/pmcid"
    assert result["coverage"]["per_source"]["europepmc"]["works_with_field"]["type"] == 1
    assert len(result["coverage"]["per_source"]["publisher"]["exclusive_works"]) == 1


def test_original_europepmc_bad_route_remains_partial():
    result = replay(ROOT / "examples" / "manifest-bad-route.json")
    assert result["status"] == "partial"
    assert result["coverage"]["input_rows"] == 3
    assert result["coverage"]["unique_works"] == 2
    assert result["uncertainty"]["incomplete_query_ids"] == ["europepmc-bad-route"]
    query = next(query for query in result["query_log"] if query["source"] == "europepmc")
    assert query["outcome"] == "unavailable"
    assert "/EuropePMC/" in query["request"]
    assert "404" in query["detail"]


def test_europepmc_field_locators(tmp_path):
    write_json(tmp_path / "data.json", {"resultList": {"result": [{
        "doi": "https://doi.org/10.1234/ABC", "pmid": "12", "pmcid": "pmc895",
        "pubYear": "2021", "title": "One work", "authorString": "Test C.",
        "journalInfo": {"journal": {"title": "A sample journal"}},
    }]}})
    result = run_manifest(tmp_path, [{"id": "q1", "source": "europepmc", "path": "data.json"}])
    assert result["status"] == "complete"
    fields = result["works"][0]["fields"]
    assert fields["doi"]["value"] == "10.1234/abc"
    assert fields["pmcid"]["value"] == "PMC895"
    assert fields["journal"]["selected"]["pointer"] == "/resultList/result/0/journalInfo/journal/title"


def test_shared_pmid_does_not_merge_distinct_dois(tmp_path):
    write_json(tmp_path / "records.json", {"records": [
        {"doi": "10.1234/a", "pmid": "19", "title": "Same formatted title"},
        {"doi": "10.1234/b", "pmid": "19", "title": "Same formatted title"},
    ]})
    result = run_manifest(tmp_path, [{"id": "q1", "source": "normalized", "path": "records.json"}])
    assert result["coverage"]["unique_works"] == 2
    assert result["status"] == "partial"
    assert [entry["action"] for entry in result["deduplication"]] == [
        "review_identifier_conflict", "review_title_only",
    ]


def test_mixed_and_missing_local_sources(tmp_path):
    write_json(tmp_path / "mixed.json", {"records": [
        {"title": "Observed row", "original_locator": {"path": "original.txt", "line": 4}},
        "bad record",
    ]})
    write_json(tmp_path / "empty.json", {"records": []})
    result = run_manifest(tmp_path, [
        {"id": "q1", "source": "normalized", "path": "mixed.json"},
        {"id": "q2", "source": "normalized", "path": "../outside.json"},
        {"id": "q3", "source": "normalized", "path": "empty.json"},
    ])
    assert result["query_log"][0]["invalid_record_pointers"] == ["/records/1"]
    assert [query["outcome"] for query in result["query_log"]] == [
        "partial_snapshot", "invalid_snapshot", "empty",
    ]
    assert result["works"][0]["fields"]["title"]["selected"]["original_locator"]["line"] == 4


def test_exact_doi_normalization():
    assert normalize_doi(" https://dx.doi.org/10.12345/TEST%3A2 ") == "10.12345/test:2"
    assert normalize_doi("described in 10.1234/abc") is None


def test_public_revision_pages_retain_original_field_locations():
    result = replay(ROOT / "examples" / "manifest-versions.json")
    assert result["status"] == "partial"
    assert result["coverage"]["unique_works"] == 2
    assert result["uncertainty"]["identity_review_count"] == 1
    event, = result["deduplication"]
    assert event["action"] == "review_revision"
    assert {p["arxiv_revision"] for p in event["partitions"]} == {"1412.6980v1", "1412.6980v9"}
    for work in result["works"]:
        fields = work["fields"]
        assert work["identifiers"]["doi"] == "10.48550/arxiv.1412.6980"
        assert work["work_id"].endswith("#arxiv:" + fields["url"]["value"].split("/")[-1])
        for name, field in fields.items():
            obs = field["selected"]
            data = json.loads((ROOT / "examples" / obs["snapshot_path"]).read_text(encoding="utf-8"))
            assert obs["pointer"] == "/records/0/" + name
            assert data["records"][0][name] == obs["raw"]
            assert obs["original_field_locator"]["url"] == fields["url"]["value"]
        assert fields["doi"]["selected"]["original_field_locator"]["selector"] == "a#arxiv-doi-link"


def test_same_revision_merges_but_unknown_does_not_bridge_revisions(tmp_path):
    ids = {"doi": "10.48550/arxiv.1412.6980", "pmid": "1", "pmcid": "PMC2"}
    records = [
        {**ids, "url": "https://arxiv.org/abs/1412.6980v1"},
        {**ids, "url": "https://arxiv.org/pdf/1412.6980v1.pdf?x=1"},
        {**ids, "url": "https://arxiv.org/html/1412.6980v9#x"},
        {**ids, "url": "https://arxiv.org/abs/1412.6980"},
    ]
    queries = [{"id": "revision", "source": "normalized", "path": "records.json"}]
    for order in [records, records[::-1]]:
        write_json(tmp_path / "records.json", {"records": order})
        result = run_manifest(tmp_path, queries)
        assert result["status"] == "partial"
        assert {w["work_id"]: len(w["row_ids"]) for w in result["works"]} == {
            "doi:10.48550/arxiv.1412.6980#arxiv:1412.6980v1": 2,
            "doi:10.48550/arxiv.1412.6980#arxiv:1412.6980v9": 1,
            "doi:10.48550/arxiv.1412.6980": 1,
        }


def test_real_conference_and_paginated_openalex():
    result = replay(ROOT / "examples" / "manifest-metrics.json")
    assert result["status"] == "partial"
    assert result["coverage"]["input_rows"] == 7
    assert result["coverage"]["unique_works"] == 4
    works = {w["work_id"]: w for w in result["works"]}
    bleu = works["doi:10.3115/1073083.1073135"]
    assert set(bleu["sources"]) == {"publisher", "crossref", "openalex"}
    assert "journal" not in bleu["fields"]
    assert bleu["fields"]["proceedings"]["selected"]["pointer"] == "/citation_conference_title/0"
    assert bleu["fields"]["pdf_url"]["selected"]["pointer"] == "/citation_pdf_url/0"
    assert {x["source"]: x["value"] for x in bleu["field_differences"]["year"]} == {
        "publisher": 2002, "crossref": 2001, "openalex": 2001,
    }
    assert bleu["fields"]["is_retracted"]["value"] is False
    assert works["openalex_id:W2123301721"]["row_ids"] == ["oa-meteor:1", "oa-page:1"]
    assert "unresolved:meteor:1" in works
    assert result["uncertainty"]["identity_review_count"] == 1
    assert result["uncertainty"]["incomplete_query_ids"] == ["oa-page"]
    q = next(q for q in result["query_log"] if q["id"] == "oa-page")
    assert q["page_scope"] == {"total_pointer": "/meta/count", "response_rows": 2, "reported_hits": 8363}
    for work in works.values():
        for field in work["fields"].values():
            for obs in field["observations"]:
                raw = json.loads((ROOT / "examples" / obs["snapshot_path"]).read_text(encoding="utf-8"))
                for key in obs["pointer"].strip("/").split("/"):
                    raw = raw[int(key)] if isinstance(raw, list) else raw[key]
                assert obs["raw"] == raw


def test_short_page_uses_reported_bound(tmp_path):
    write_json(tmp_path / "page.json", {"message": {"total-results": 3, "items": [{"title": ["A"]}]}})
    q = {"id": "q", "source": "crossref", "path": "page.json"}
    result = run_manifest(tmp_path, [q])
    assert result["status"] == "partial"
    assert result["query_log"][0]["page_scope"]["total_pointer"] == "/message/total-results"
    assert run_manifest(tmp_path, [dict(q, complete=True)])["status"] == "complete"
    write_json(tmp_path / "page.json", {"hitCount": 1, "resultList": {"result": []}})
    assert run_manifest(tmp_path, [dict(q, source="europepmc")])["status"] == "partial"


def test_openalex_key_cannot_join_conflicting_dois(tmp_path):
    write_json(tmp_path / "oa.json", {"results": [
        {"id": "https://openalex.org/W1234", "title": "A", "doi": "10.1234/a"},
        {"id": "W1234", "title": "B", "doi": "10.1234/b"},
    ]})
    result = run_manifest(tmp_path, [{"id": "s", "source": "openalex", "path": "oa.json"}])
    assert result["coverage"]["unique_works"] == 2
    assert result["deduplication"][0]["action"] == "review_identifier_conflict"


def test_journal_import_preserves_electronic_page_numbers_and_failed_source():
    from replay import compare_snapshots
    earlier = replay(ROOT / "examples" / "manifest-journals-first.json")
    latest = replay(ROOT / "examples" / "manifest-journals-full.json")
    delta = compare_snapshots(earlier, latest)
    assert latest["status"] == "partial"
    assert latest["coverage"]["input_rows"] == 8
    assert latest["coverage"]["unique_works"] == 3
    assert latest["uncertainty"]["incomplete_query_ids"] == ["error0143108"]
    assert delta["only_current"] == ["doi:10.1371/journal.pone.0297005"]
    assert delta["only_previous"] == []
    change, = delta["changed"]
    assert change["work_id"] == "doi:10.1371/journal.pone.0202712"
    assert change["changed_selected_fields"] == ["pmcid", "pmid"]
    assert change["current_sources"] == ["crossref", "europepmc", "publisher"]
    expected = {"0143108": ("10", "11"), "0202712": ("14", "3"), "0297005": ("19", "4")}
    for work in latest["works"]:
        key = work["identifiers"]["doi"].split(".")[-1]
        fields = work["fields"]
        assert (fields["volume"]["value"], fields["issue"]["value"]) == expected[key]
        assert fields["page_info"]["value"] == fields["first_page"]["value"] == "e" + key
        assert fields["type"]["value"] == "journal-article"
        assert fields["pdf_url"]["selected"]["pointer"] == "/citation_pdf_url/0"
        assert {o["source"] for o in fields["volume"]["observations"]} == set(work["sources"])
