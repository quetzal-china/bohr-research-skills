"""Public pen records and separately marked input controls."""
from pathlib import Path
import json
import subprocess
import sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skill"))
from trail import search


@pytest.fixture()
def pens():
    return json.loads((ROOT/"examples/pens.json").read_text(encoding="utf8"))


def lookup(data, field, value):
    data["query"]=dict(field=field,number=value)
    return search(data)


@pytest.mark.parametrize("kind,target,expected",[
    ("application","US17915815",[0,1]),
    ("publication","US20230150294A1",[0]),
    ("publication","US 12,275,269 B2",[1]),
    ("publication","US 12,275,269 A1",[]),
    ("application","US 12,275,269 B2",[]),
    ("pct","ＰＣＴ／ＪＰ２０２１／０１２２４６",[0,1,2,3]),
    ("priority","JP2020-065330",[0,1,2]),
    ("priority","JP2021-076905",[4]),
    ("publication","WO 2022/190974 A1",[5]),
])
def test_number_roles(pens,kind,target,expected):
    report=lookup(pens,kind,target)
    assert report["number_hit_rows"]==expected


def test_number_does_not_select_title_lookalikes(pens):
    r=lookup(pens,"publication","US 2023/0150294 A1")
    assert r["selected_rows"]==[0,1,2]
    assert all(x["current_legal_status"]=="unknown" for x in r["patents"])
    assert any(e["rows"]==[1,3] and not e["direct_document_link"] for e in r["edges"])


def test_source_priority(pens):
    pens["records"][2]["authority"]="aggregator"
    assert lookup(pens,"application","US17915815")["selected_rows"]==[0,1]


def test_access_denied_hides_entire_row(pens):
    pens["records"][1].update(access="internal",title="NOT FOR INDEX")
    r=search(pens)
    assert r["skipped"]==[{"row":1,"reason":"access_not_confirmed"}]
    assert "NOT FOR INDEX" not in json.dumps(r)
    assert r["number_hit_rows"]==[]


def test_no_direct_link_from_priority_alone(pens):
    pens["records"][2].pop("pct")
    r=lookup(pens,"publication","US12275269B2")
    assert 2 not in r["selected_rows"]
    assert any(x["common_priorities"]==["JP2020065330"] and x["rows"]==[0,2]
               and not x["direct_document_link"] for x in r["edges"])


def test_conflicting_pct_prevents_strong_edge(pens):
    pens["records"][0]["pct"]="PCT/JP2021/012247"
    r=lookup(pens,"publication","US12275269B2")
    assert 0 not in r["selected_rows"]
    assert any(x["reason"]=="pct_conflict" for x in r["review"])


def test_claim_certificate_cross_attachment(pens):
    pens["records"][1]["corrections"]=pens["records"][4]["corrections"]
    r=search(pens)
    issued=next(x for x in r["patents"] if x["row"]==1)
    assert issued["corrected_claims"]==[]
    assert issued["correction_review"]==["verify_correction_target"]


@pytest.mark.parametrize("idx",[1,4])
def test_removed_correction_is_flagged(pens,idx):
    del pens["records"][idx]["corrections"]
    assert {"row":idx,"reason":"missing_certificate_annotation"} in search(pens)["review"]


def test_claims_and_abstract_are_separate(pens):
    r=search(pens)
    positions={doc["row"]:doc for doc in r["patents"]}
    assert positions[1]["corrected_claims"]==[]
    assert positions[4]["corrected_claims"]==[1,7]
    assert positions[4]["check_references"]==[2,3,4,5,6]
    assert {"rows":[0,1],"reason":"version_claim_count_differs","counts":[11,10]} in r["review"]
    assert positions[0]["corrected_claims"]==[]


def test_merged_claim_and_scope(pens):
    pens["records"][3]["claim_boundary"]="merged"
    r=search(pens)
    assert {"row":3,"reason":"verify_claim_boundaries_on_original"} in r["review"]
    assert [x["row"] for x in r["technical_literature"]]==[6,7]


def test_changed_topic_chinese_and_hyphen(pens):
    pens["records"][0]["title"]="版本对比与信号测量"
    pens["query"]={"patent_groups":[["信号"]]}
    assert search(pens)["selected_rows"]==[0]


def test_replay_and_output_exclusivity(tmp_path):
    target=tmp_path/"record.json"
    command=[sys.executable,ROOT/"skill/trail.py",ROOT/"examples/pens.json",target]
    subprocess.run(command,check=True)
    buf=target.read_bytes()
    assert len(json.loads(buf)["index_sha256"])==64
    assert subprocess.run(command,capture_output=True).returncode!=0
    assert target.read_bytes()==buf

