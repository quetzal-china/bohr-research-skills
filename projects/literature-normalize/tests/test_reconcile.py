"""Controlled edge cases are independent of the astronomical source comparison."""
import csv
from decimal import Decimal
from fractions import Fraction
import json
from pathlib import Path
import random
import subprocess
import sys

import pytest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill"))
from reconcile import load, reconcile, number


@pytest.fixture
def rules():
    return json.loads((ROOT/"skill/rules.json").read_text(encoding="utf8"))


def row(key="r", **values):
    content=dict(id=key,document="A",version="v1",entity="A1",condition="dry",observation="run1",
                 metric="speed",locator="source#table-2",value="10",unit="m/s")
    content.update(values)
    return content


def test_assay_ids(rules):
    case=load(ROOT/"skill/sample.csv","utf-8-sig")
    result=reconcile(case,rules)
    assert result["counts"]==dict(input=5,kept=2,repeat_extraction=1,review=2)
    assert result["data"][0]["members"]==["r1","r2"]
    assert result["data"][0]["exact"]==["10","9","12"]
    assert result["ledger"][0]["raw"]["estimate"]=="36"
    assert result["ledger"][0]["normalized"]["rule"]=="S2"


def test_scientific_notation_and_locales():
    assert number("−0,8E−3","comma")==Fraction("-0.0008")
    assert number("1.20e+03","dot")==1200


@pytest.mark.parametrize("value",["NaN","Infinity","1_00","0x4","1.23.4","1,000","1e5000","1 2"])
def test_unsupported_not_zeroed(value, rules):
    outcome=reconcile([row(value=value)],rules)
    assert outcome["review"] and not outcome["data"]


@pytest.mark.parametrize("field",["document","version","entity","condition","observation"])
def test_separate_context_even_at_same_value(field,rules):
    result=reconcile([row(),row("r2",**{field:"different"})],rules)
    assert len(result["data"])==2


def test_unknown_key_not_equal(rules):
    a=[row(condition="unknown"),row("b",condition="unknown")]
    assert reconcile(a,rules)["counts"]==dict(input=2,review=2)


def test_duplicate_identifier_even_when_context_differs(rules):
    out=reconcile([row(),row(condition="wet")],rules)
    assert len(out["review"])==2
    assert out["review"][0]["issues"]==["duplicate_id"]


def test_missing_unit_or_peer_never_merged(rules):
    out=reconcile([row(),row("bad",unit="mS")],rules)
    assert not out["data"]
    assert out["review"][0]["issues"]==["incomplete_peer"]
    assert out["review"][1]["issues"]==["unknown_unit"]


def test_alias_scope_collision_and_extras(rules):
    assert len(reconcile([row(),row("r2",entity="glass-A",leftover="x")],rules)["data"])==1
    other=reconcile([row(document="B"),row("r2",document="B",entity="glass-A",leftover="x")],rules)
    assert len(other["data"])==2 and other["unmapped"]=={"leftover":1}
    assert reconcile([row(estimate="9")],rules)["review"][0]["issues"]==["column_collision:value"]
    rules["metrics"]["second"]={"aliases":["v"],"target":"L","units":{"L":{"factor":"1","id":"V"}}}
    assert "ambiguous_or_unknown_metric" in reconcile([row(metric="v")],rules)["review"][0]["issues"]


def test_signed_errors_and_affine_interval(rules):
    rules["metrics"]["heat"]={"target":"K","units":{"C":{"id":"H","factor":"1","offset":"273.15"}}}
    r=row(metric="heat",unit="C",value="-10",minus="-3",plus="+5",uncertainty="CI95")
    out=reconcile([r],rules)["data"][0]
    assert [Decimal(out[k]) for k in ["value","low","high"]]==[Decimal(x) for x in ("263.15","260.15","268.15")]
    assert not reconcile([dict(r,minus="+3")],rules)["data"]


def test_without_center_and_inequality(rules):
    a=row(value="",low="9",high="11",uncertainty="range")
    out=reconcile([a],rules)
    assert out["data"][0]["exact"]==[None,"9","11"]
    assert out["data"][0]["value"]==""
    assert reconcile([row(operator="≤",unit="km/h",value="3.6")],rules)["data"][0]["operator"]=="<="
    assert not reconcile([dict(a,operator="≥")],rules)["data"]
    assert not reconcile([dict(a,high="5")],rules)["data"]


def test_same_value_distinct_uncertainty(rules):
    a=row(minus="-1",plus="1",uncertainty="SD")
    out=reconcile([a,dict(a,id="b",uncertainty="SEM")],rules)
    assert len(out["review"])==2 and not out["data"]


def test_rounding_is_not_identity(rules):
    a=row(value="1.0000004")
    out=reconcile([a,dict(a,id="b",value="1.0000003")],rules)
    assert len(out["review"])==2 and "equal_only_after_rounding" in out["review"][0]["issues"]
    assert not reconcile([row(value="1e-10")],rules)["data"]


def test_out_of_range_unknown_and_empty(rules):
    rules["metrics"]["speed"]["min"]="0"
    assert reconcile([row(value="-10")],rules)["review"][0]["issues"]==["outside_min"]
    assert reconcile([],rules)["status"]=="empty"
    assert reconcile([row(value="0")],rules)["data"][0]["exact"][0]=="0"


def test_malformed_table_fails_closed(tmp_path):
    p=tmp_path/"x.csv"
    p.write_text("id,value,value\n1,1,4\n",encoding="utf8")
    with pytest.raises(ValueError):
        load(p,"utf8")
    p.write_text("id,value\n1,1,4\n",encoding="utf8")
    with pytest.raises(ValueError):
        load(p,"utf8")


def test_real_data_and_renaming():
    rules=json.loads((ROOT/"examples/rules.json").read_text(encoding="utf8"))
    rows=load(ROOT/"examples/rows.json","utf8")
    gold=reconcile(rows,rules)
    assert len(gold["sets"])==6 and all(not r["same_tuple"] for r in gold["sets"])
    assert len(gold["data"])==17 and not gold["review"]
    assert gold["counts"]["repeat_extraction"]==11
    random.Random(913).shuffle(rows)
    assert reconcile(rows,rules)["data"]==gold["data"]
    for r in rows:
        r["dist"]=r.pop("value")
    rules["columns"]={"value":["dist"]}
    assert reconcile(rows,rules)["data"]==gold["data"]


def test_argument_parser_and_existing_output(tmp_path):
    src=ROOT/"skill/sample.csv"
    dest=tmp_path/"result"
    cmd=[sys.executable,ROOT/"skill/reconcile.py",src,ROOT/"skill/rules.json",dest]
    subprocess.run(cmd,check=True)
    assert len(list(csv.DictReader((dest/"data.csv").open(encoding="utf8"))))==2
    assert len(json.loads((dest/"ledger.json").read_text(encoding="utf8")))==5
    assert json.loads((dest/"summary.json").read_text(encoding="utf8"))["status"]=="partial"
    assert subprocess.run(cmd,capture_output=True).returncode!=0

