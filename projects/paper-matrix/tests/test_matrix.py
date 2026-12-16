from decimal import Decimal
import json
from pathlib import Path
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skill"))
from matrix import compare, write, cell, condition, validate_pairs


@pytest.fixture
def pair():
    return json.loads((ROOT/"skill/sample.json").read_text(encoding="utf8"))


def test_compatible_pair(pair):
    report=compare(pair)
    assert report["status"]=="checked"
    a,b=report["observations"]
    assert a["cells"]["value"]["paragraph_id"]=="A-p1"
    assert a["cells"]["value"]["source_document_id"]=="report-a"
    assert a["factor"]=="60" and b["factor"]=="1"
    p=report["comparisons"][0]
    assert p["status"]=="aligned"
    assert Decimal(p["arithmetic"]["left_minus_right"])==Decimal("0.4")
    assert p["arithmetic"]["unit"]=="h-1"


def test_budget_not_mixed_with_concentration():
    assert condition("1 g/L")==condition("1000 mg/L")
    assert condition("0.5 h")==condition("30 min")
    assert condition("5 ppm")!=condition("5 mg/L")
    assert condition("1 mM")!=condition("1 mg/L")
    assert condition("1 h")!=condition("1 h-1")


@pytest.mark.parametrize("raw,source",[
    ("0.1","10.1"),("2","2.01"),("0.1","−0.1"),("0.1","- 0.1"),("8","1,008"),("0.5","<0.5"),
    ("0.5","0.5 and 0.5"),("1","1e5"),("1","≥ 1"),("100","1 100")
])
def test_no_fragment_pass(pair,raw,source):
    doc=pair["documents"][0]
    doc["paragraphs"]["A-p1"]=source
    assert cell([raw,"A-p1"],doc,"value")["state"]!="located"


def test_unit_cannot_be_rewritten(pair):
    pair["observations"][0]["cells"]["units"].append("h-1")
    assert compare(pair)["observations"][0]["cells"]["units"]["state"]=="numeric_override"


def test_document_key_is_local(pair):
    pair["observations"][0]["cells"]["value"]=["0.8","B-p1"]
    output=compare(pair)
    assert output["observations"][0]["cells"]["value"]["state"]=="missing_paragraph"
    assert "arithmetic" not in output["comparisons"][0]


def test_unreported_values_survive(pair):
    for item in pair["observations"]:
        item["cells"]["light"]={"missing":"not_reported","detail":"Methods searched"}
    output=compare(pair)
    assert output["status"]=="partial"
    assert output["comparisons"][0]["status"]=="review"
    assert "arithmetic" not in output["comparisons"][0]


def test_publication_revisions_not_independent(pair):
    pair["documents"][1].update(study="s1",version="revised")
    p=compare(pair)["comparisons"][0]
    assert "same_study_or_revision" in p["reasons"] and "arithmetic" not in p


def test_different_dyes_never_cross(pair):
    pair["documents"][1]["paragraphs"]["B-p1"]+=" dye Y"
    pair["observations"][1]["cells"]["pollutant"]=["dye Y","B-p1"]
    p=compare(pair)["comparisons"][0]
    assert p["reasons"]==["different:pollutant"] and "arithmetic" not in p


def test_material_contrast_does_not_cross_studies(pair):
    pair["contrast_field"]="material"
    pair["documents"][1]["paragraphs"]["B-p1"]+=" Material R"
    pair["observations"][1]["cells"]["material"]=["Material R","B-p1"]
    p=compare(pair)["comparisons"][0]
    assert p["status"]=="separate" and "arithmetic" not in p


def test_extra_fields_do_not_disappear(pair):
    pair["observations"][0]["cells"]["split"]=["train","A-p1"]
    with pytest.raises(ValueError,match="Declare extra"):
        compare(pair)


def test_duplicate_document_id_and_row_id(pair):
    pair["documents"][1]["source_document_id"]="report-a"
    with pytest.raises(ValueError,match="unique"):
        compare(pair)
    pair["documents"][1]["source_document_id"]="report-b"
    pair["observations"][1]["id"]="A"
    with pytest.raises(ValueError,match="unique"):
        compare(pair)


def test_unreadable_paper_is_visible(pair):
    pair["observations"].pop()
    report=compare(pair)
    assert report["documents_without_rows"]==["report-b"]
    assert report["status"]=="partial"


def test_public_data_conflicts_and_condition_masks():
    packet=json.loads((ROOT/"examples/dye.json").read_text(encoding="utf8"))
    result=compare(packet)
    assert result["status"]=="partial"
    claims={r["id"]:r["status"] for r in result["claims"]}
    assert claims["order"]=="order_conflict" and claims["higher"]=="matches"
    assert claims["unit-5"]==claims["unit-9"]=="unit_conflict"
    key={(p["left"],p["right"]):p for p in result["comparisons"]}
    p=key["A.NT","A.NTM1"]
    assert p["status"]=="review"
    assert "arithmetic" not in p
    assert Decimal(p["audit_only"]["left_minus_right"])==Decimal("0.039")
    assert key["E.7","E.8"]["arithmetic"]=={"left_minus_right":"3.40","unit":"percentage points"}
    assert len(result["comparisons"])==91
    assert all("arithmetic" not in p for p in result["comparisons"] if p["scope"]=="between_documents")


def test_conflict_locks_only_affected_cross_pair(pair):
    pair["documents"][0]["paragraphs"]["note"]="A < B"
    pair["claims"]=[dict(id="claim",source_document_id="report-a",left="A",right="B",
                         relation="lt", evidence=["A < B","note"])]
    result=compare(pair)
    assert result["claims"][0]["status"]=="order_conflict"
    assert "arithmetic" not in result["comparisons"][0]


def test_replay_and_refuse_overwrite(tmp_path):
    src=ROOT/"examples/dye.json"
    target=tmp_path/"first"
    report=write(src,target)
    prior=(target/"comparison.json").read_bytes()
    with pytest.raises(FileExistsError):
        write(src,target)
    assert write(src,tmp_path/"second")==report
    assert (target/"comparison.json").read_bytes()==prior



def test_claim_order_invariance(pair):
    pair["documents"][0]["paragraphs"]["statement"]="A is larger. A is lower."
    pair["claims"]=[dict(id=k,source_document_id="report-a",left="A",right="B",relation=k,
                         evidence=[t,"statement"]) for k,t in [("lt","A is lower."),("gt","A is larger.")]]
    for _ in range(2):
        r=compare(pair)
        assert {item["id"]:item["status"] for item in r["claims"]}=={"lt":"order_conflict","gt":"matches"}
        pair["claims"].reverse()


def test_signed_differences_are_reversible(pair):
    x=compare(pair)["comparisons"][0]
    pair["observations"].reverse()
    y=compare(pair)["comparisons"][0]
    assert Decimal(x["arithmetic"]["left_minus_right"])==-Decimal(y["arithmetic"]["left_minus_right"])


def test_public_page_reproduces():
    sys.path.insert(0,str(ROOT/"examples"))
    from render import make
    assert make()==(ROOT/"examples/inspect.html").read_text(encoding="utf8")

@pytest.mark.parametrize("fault", ["omission","duplicate","rank","leak","promote","arithmetic","unit"])
def test_guard_catches_injected_summary(fault):
    report=compare(json.loads((ROOT/"examples/dye.json").read_text(encoding="utf8")))
    pairs=report["comparisons"]
    disputed=next(p for p in pairs if "audit_only" in p)
    separate=next(p for p in pairs if p["status"]=="separate")
    aligned=next(p for p in pairs if p["status"]=="aligned")
    if fault=="omission":
        pairs.pop()
    elif fault=="duplicate":
        pairs.append(pairs[0])
    elif fault=="rank":
        separate["mean"]="0.5"
    elif fault=="leak":
        disputed["arithmetic"]=disputed.pop("audit_only")
    elif fault=="promote":
        disputed["status"]="aligned"
    elif fault=="arithmetic":
        aligned["arithmetic"]["left_minus_right"]="0"
    elif fault=="unit":
        aligned["arithmetic"]["unit"]="min-1"
    with pytest.raises(ValueError):
        validate_pairs(report["observations"],pairs,report["conditions"],report["contrast_field"])


def test_output_denominators():
    r=compare(json.loads((ROOT/"examples/dye.json").read_text(encoding="utf8")))
    assert r["coverage"]==dict(rows=14,scaled=10,pairs=91,common_unit=47,audit_only=5,aligned=2,
                              review=7,separate=82,order_checks=2,order_conflicts=1,unit_conflicts=2)
    assert all(("arithmetic" in p)==(p["status"]=="aligned") for p in r["comparisons"])
