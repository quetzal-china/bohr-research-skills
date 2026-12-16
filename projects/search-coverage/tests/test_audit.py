import copy
import json
from pathlib import Path
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill/scripts"))
from audit import run


@pytest.fixture
def case():
    return json.loads((ROOT / "examples/collaboration.json").read_text(encoding="utf-8"))


def test_ledger(case):
    result = run(case)
    assert result == run(case)
    assert result["baseline_hits"] == ["R20", "R24"]
    assert result["recovered"] == ["R22", "R26"]
    assert result["residual"] == ["R21", "R23"]
    assert result["queries"][0]["retrieved_rows"] == 4
    assert result["matrix"][2]["history"][0]["outcome"] == ["term_absent_in_fields"]
    assert "title" in result["matrix"][3]["history"][0]["observations"][0]["basis"]
    for step in result["queries"]:
        assert step["coverage"] + step["omission"] == pytest.approx(1)


def test_duplicates(case):
    alias = dict(case["references"][0], id="other")
    alias["doi"] = "https://doi.org/" + alias["doi"].upper()
    case["references"].append(alias)
    case["sources"]["Crossref"]["records"] *= 2
    result = run(case)
    assert result["reference_count"] == 6 and len(result["aliases"]) == 1
    assert result["baseline_hits"] == ["R20", "R24"]
    alias["year"] = 1900
    with pytest.raises(ValueError):
        run(case)


def test_windows_and_repeat(case):
    case["queries"][0]["years"] = [2011, 2014]
    case["queries"][1] = dict(case["queries"][0], id="repeat")
    report = run(case)
    assert report["matrix"][0]["history"][0]["outcome"] == ["year_window"]
    assert report["recovered"] == []


@pytest.mark.parametrize("status", ["timeout", "denied", "missing"])
def test_unavailable(case, status):
    case["sources"]["Crossref"] = {"status": status}
    result = run(case)
    assert result["status"] == "partial"
    assert result["matrix"][0]["history"][0]["outcome"] == "incomplete_source"
    assert result["queries"][0]["coverage"] == 0
    assert len(result["residual"]) == 6


def test_empty_vs_missing(case):
    case["sources"]["Crossref"] = {"status": "ok"}
    with pytest.raises(ValueError):
        run(case)
    case["sources"]["Crossref"]["records"] = []
    assert run(case)["status"] == "complete_local_replay"
    case["references"] = []
    report = run(case)
    assert report["status"] == "no_denominator"
    assert report["queries"][1]["coverage"] is None


def test_cross_ids(case):
    case["references"][2]["pmid"] = "1234567"
    case["sources"]["Crossref"]["records"][1]["pmid"] = "1234567"
    assert "R20" not in run(case)["baseline_hits"]


def test_title_only(case):
    case["sources"]["Crossref"]["records"][1].pop("doi")
    assert "R20" not in run(case)["baseline_hits"]


def test_predeclared_exclusion(case):
    case["references"][0]["exclude_reason"] = "out of scope"
    case["references"][1]["retracted"] = True
    report = run(case)
    assert report["reference_count"] == 5
    assert len(report["excluded"]) == 3
    assert ["retracted_in_known_set", "R21"] in report["uncertainty"]


def test_other_source(case):
    case["sources"]["other"] = copy.deepcopy(case["sources"]["Crossref"])
    case["queries"].append(dict(case["queries"][0], id="Q3", source="other"))
    assert run(case)["queries"][2]["new_hits"] == []


def test_recorded_query_is_not_reinterpreted(case):
    case["queries"] = [{"id": "retained", "source": "Crossref", "mode": "retained",
                         "expression": "per-record DOI lookup"}]
    result = run(case)
    step = result["queries"][0]
    assert step["retrieved_rows"] == 10
    assert step["hits"] == ["R20", "R22", "R24", "R26"]
    assert step["unresolved_links"] == ["R21", "R23"]


def test_counterfactual(case):
    q = case["queries"][1]
    targeted = run(case)
    q["terms"] = ["scientific cooperation", "collaboration network"]
    alternate = run(case)
    assert targeted["reference_sha256"] == alternate["reference_sha256"]
    assert alternate["observed_gain"] == pytest.approx(1/6)
    assert targeted["observed_gain"] == pytest.approx(2/6)
    assert set(targeted["queries"][1]["hits"]) == {"R22", "R26"}

def test_returned_conflict_takes_precedence_over_filtered_copy(case):
    rows = case["sources"]["Crossref"]["records"]
    rows.append(dict(rows[3], title="Scientific collaboration", locator="test#variant"))
    step = run(case)["queries"][0]
    assert "R22" in step["unresolved_links"] and "R22" not in step["hits"]


def test_duplicate_doi_preserves_identifiers_and_locators_in_either_order(case):
    cr = case["references"][0]
    publisher = dict(cr, id="publisher-A", origin="publisher.xml#A", pmid="1234567")
    case["sources"]["Crossref"] = {"status": "ok", "records": [
        {"pmid": "1234567", "locator": "journal#1"}]}
    case["queries"] = [{"id": k, "source": "Crossref", "mode": "retained",
                        "expression": "journal retrieval"} for k in ("A", "B")]
    for rows in ([cr, publisher], [publisher, cr]):
        case["references"] = rows
        frozen = copy.deepcopy(case)
        result = run(case)
        assert case == frozen
        assert result["reference_count"] == 1
        assert result["queries"][0]["query_coverage"] == 1
        assert result["queries"][1]["repeated_hits"] == [rows[0]["id"]]
        assert result["queries"][1]["marginal_gain"] == 0
        assert result["matrix"][0]["reference"]["pmid"] == "1234567"
        if rows[0] is cr:
            assert result["matrix"][0]["alias_evidence"]["pmid"]["origin"] == "publisher.xml#A"


def test_two_disagreeing_aliases_cannot_silently_merge(case):
    primary = case["references"][0]
    case["references"] += [dict(primary, id=s, pmid=s) for s in ("1234567", "7654321")]
    with pytest.raises(ValueError, match="duplicate reference DOI"):
        run(case)


def test_failed_supplement_is_not_an_observed_zero(case):
    case["queries"][1]["source"] = "more"
    case["sources"]["more"] = {"status": "timeout", "records": None}
    report = run(case)
    step = report["queries"][1]
    assert step["measurement"] == "unavailable"
    assert step["marginal_gain"] is None and step["query_coverage"] is None
    assert report["observed_gain"] is None and report["recovered"] == []
    assert step["covered"] == report["baseline_hits"]
    case["sources"]["more"] = {"status": "ok", "records": []}
    report = run(case)
    assert report["queries"][1]["measurement"] == "complete"
    assert report["queries"][1]["query_coverage"] == 0
    assert report["observed_gain"] == 0


def test_no_supplement_has_no_measured_gain(case):
    case["baseline_queries"] = len(case["queries"])
    assert run(case)["observed_gain"] is None


def test_inherited_id_cannot_link_another_record(case):
    case["references"][1]["pmid"] = "1234567"
    case["references"].append(dict(case["references"][0], id="alias", pmid="1234567"))
    with pytest.raises(ValueError, match="duplicate reference pmid"):
        run(case)



def test_unavailable_baseline_does_not_turn_returns_into_recoveries(case):
    case["queries"][0]["source"] = "failed"
    case["sources"]["failed"] = {"status": "timeout"}
    report = run(case)
    assert report["recovered"] is None and report["observed_gain"] is None
    assert report["first_seen_after_baseline"] == ["R22", "R26"]
