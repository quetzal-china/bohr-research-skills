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
    result = run(case)
    assert result["status"] == "partial" and result["reference_count"] == 6
    assert result["baseline_hits"] == ["R24"] and result["recovered"] == ["R22", "R26"]
    assert not result["aliases"]
    group, = result["pending_references"].values()
    assert group["conflicting_fields"] == ["year"]
    assert len(group["members"]) == 2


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
    report = run(case)
    group, = report["pending_references"].values()
    assert len(group["members"]) == 3 and group["conflicting_fields"] == ["pmid"]
    assert not report["aliases"] and report["baseline_hits"] == ["R24"]
    assert report["reference_count"] == 6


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
    report = run(case)
    assert len(report["pending_references"]) == 2
    assert report["baseline_hits"] == ["R24"]
    assert report["reference_count"] == 6
    assert all(["pmid", "1234567"] in [list(x) for x in group["shared_ids"]]
               for group in report["pending_references"].values())



def test_unavailable_baseline_does_not_turn_returns_into_recoveries(case):
    case["queries"][0]["source"] = "failed"
    case["sources"]["failed"] = {"status": "timeout"}
    report = run(case)
    assert report["recovered"] is None and report["observed_gain"] is None
    assert report["first_seen_after_baseline"] == ["R22", "R26"]


def test_pending_record_preserves_each_source_and_cannot_be_credited(case):
    first = case["references"][0]
    alt = dict(first, id="other", title="Different title", pmid="47001", origin="other#item1")
    other = dict(first, id="third", origin="third#item")
    case["references"] += [alt, other]
    case["sources"]["Crossref"]["records"].append(
        {"pmid": "47001", "locator": "source#alternate-id", "title": "scientific collaboration", "year": 2014})
    report = run(case)
    assert report["status"] == "partial"
    group_id, = report["pending_references"]
    group = report["pending_references"][group_id]
    assert group["conflicting_fields"] == ["title"]
    assert {entry["origin"] for entry in group["members"]} == {first["origin"], alt["origin"], other["origin"]}
    assert group_id in report["residual"] and group_id not in report["other_unconfirmed"]
    assert report["queries"][0]["pending_returned"] == [group_id]
    assert report["queries"][0]["coverage"] == pytest.approx(1/6)
    assert report["queries"][1]["coverage"] == pytest.approx(3/6)
    for step in report["queries"]:
        assert group_id not in step["covered"]
    case["references"].reverse()
    assert run(case)["pending_references"] == report["pending_references"]


def test_conflicting_eligibility_is_not_silently_decided(case):
    item = case["references"][0]
    case["references"].append(dict(item, id="out", exclude_reason="outside date range"))
    for _ in range(2):
        report = run(case)
        assert report["reference_count"] == 6 and len(report["excluded"]) == 3
        assert report["baseline_hits"] == ["R24"]
        group, = report["pending_references"].values()
        assert group["conflicting_fields"] == ["eligibility"]
        case["references"].reverse()


def test_all_disputed_no_fabricated_hit(case):
    item = case["references"][0]
    case["references"] = [item, dict(item, id="bad", year=1900)]
    result = run(case)
    assert result["reference_count"] == 1 and result["status"] == "partial"
    assert len(result["pending_references"]) == 1
    assert not result["baseline_hits"] and not result["other_unconfirmed"]
    assert result["queries"][0]["coverage"] == 0


def test_all_excluded_has_no_denominator(case):
    item = case["references"][0]
    case["references"] = [dict(item, exclude_reason="ineligible"),
                          dict(item, id="copy", exclude_reason="ineligible")]
    result = run(case)
    assert not result["pending_references"] and len(result["excluded"]) == 2
    assert result["status"] == "no_denominator" and result["queries"][0]["coverage"] is None


def test_repeated_row_id_remains_an_input_error(case):
    case["references"].append(dict(case["references"][0]))
    with pytest.raises(ValueError, match="distinct id"):
        run(case)


def test_shared_identifier_component_is_held_once_per_doi(case):
    primary, middle, end = case["references"][:3]
    primary["pmid"] = middle["pmid"] = "123"
    middle["pmcid"] = end["pmcid"] = "PMC9"
    case["references"].append(dict(primary, id="alt", title="Contradictory title"))
    original = copy.deepcopy(case)
    result = run(case)
    assert case == original
    assert (result["reference_count"], result["resolved_count"], result["pending_count"]) == (6, 3, 3)
    assert len({group["component"] for group in result["pending_references"].values()}) == 1
    assert result["queries"][-1]["coverage"] == pytest.approx(2/6)
    assert result["queries"][-1]["conditional_coverage"] == pytest.approx(2/3)
    assert result["queries"][-1]["identity_interval"] == pytest.approx([2/6, 5/6])
    case["references"].reverse()
    assert run(case)["pending_references"] == result["pending_references"]


def test_mixed_excluded_id_cannot_reopen_a_record(case):
    reviewed = case["references"][0]
    excluded = next(a for a in case["references"] if a.get("exclude_reason"))
    excluded["pmid"] = "4000"
    case["sources"]["Crossref"]["records"] = [
        {"locator": "input#1", "pmid": "4000", "doi": reviewed["doi"]}]
    case["queries"] = [{"id": "trace", "mode": "retained",
                        "source": "Crossref", "expression": "recorded list"}]
    report = run(case)
    assert report["pending_count"] == 0
    assert report["baseline_hits"] == []
    assert report["queries"][0]["candidates"][0]["excluded_links"] == [excluded["id"]]
    assert report["queries"][0]["unresolved_links"] == [reviewed["id"]]


def test_null_conditional_coverage_when_no_resolved_unit(case):
    item = case["references"][0]
    case["references"] = [item, dict(item, id="bad", year=1900)]
    result = run(case)
    assert result["queries"][0]["conditional_coverage"] is None
    assert result["queries"][0]["identity_interval"] == [0, 1]
    case["sources"]["Crossref"] = {"status": "timeout"}
    assert run(case)["queries"][0]["identity_interval"] is None


def test_real_issue_no_preprocessing_or_credit_for_differences():
    data = json.loads((ROOT / "examples/issue.json").read_text(encoding="utf-8"))
    expected = run(data)
    assert expected["reference_count"] == 63 and expected["pending_count"] == 11
    assert expected["resolved_count"] == 52
    assert len(expected["excluded"]) == 2 and len(expected["aliases"]) == 52
    assert not expected["other_unconfirmed"]
    assert len(expected["queries"][3]["pending_returned"]) == 11
    assert len(expected["queries"][3]["hits"]) == 52
    assert expected["queries"][4]["hits"] == []
    assert expected["queries"][4]["coverage"] == pytest.approx(52/63)
    assert expected["queries"][4]["conditional_coverage"] == 1
    assert expected["observed_gain"] is None
    data["references"].reverse()
    data["queries"].reverse()
    actual = run(data)
    assert expected["pending_references"] == actual["pending_references"]
    assert actual["queries"][-1]["confirmed_keys"] == expected["queries"][-1]["confirmed_keys"]
