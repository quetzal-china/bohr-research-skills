import csv
import json
from pathlib import Path
import subprocess
import sys
from hashlib import sha256

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT/"skill"
sys.path.insert(0,str(SKILL))
sys.path.insert(0,str(ROOT/"examples"))
from bind import compose, read_facts, render
from recompute import critical95, summarize


def test_minimal_example(tmp_path):
    data=render(SKILL/"sample.md",SKILL/"facts.csv",tmp_path/"out")
    text=(tmp_path/"out/draft.md").read_text(encoding="utf8")
    assert text=="在恒温条件下，5 次读数的均值为 3.2 V。\n"
    assert data["review"]==[] and not data["unused"]
    for x in data["occurrences"]:
        assert text[x["start"]:x["end"]]==data["facts"][x["key"]]["value"]


def test_scope_drop_preserves_digits_but_warns():
    ledger=read_facts(SKILL/"facts.csv")
    text,links,review=compose("{{@scope}}{{n}}次，{{mean}}。",ledger)
    assert "5" in text and "3.2 V" in text
    assert links[0]["start"]==links[0]["end"]==0
    assert review==[{"line":1,"kind":"inspect_scope","key":"mean","missing":["scope"]}]


def test_unknown_key_rejected():
    with pytest.raises(ValueError,match="Unknown key"):
        compose("{{phantom}}",{})


@pytest.mark.parametrize("bad",["a,1,x,\n","a,1,,t\n","a,1,x,t\na,2,x,t\n",
                                "a,{{b}},x,t\n","a,\"line\nwrap\",x,t\n","wrong id,1,x,t\n"])
def test_malformed_fact(tmp_path,bad):
    p=tmp_path/"f.csv"
    p.write_text("key,value,source,locator\n"+bad,encoding="utf8")
    with pytest.raises(ValueError):
        read_facts(p)


def test_find_unused_and_lone_digits(tmp_path):
    template=tmp_path/"t.md"
    template.write_text("图 5 {{scope}}",encoding="utf8")
    result=render(template,SKILL/"facts.csv",tmp_path/"new")
    assert result["review"][0]["kind"]=="inspect_unbound_numbers"
    assert result["unused"]==["mean","n"]


def test_markdown_reference_survives_and_offsets_are_character_based():
    ledger=read_facts(SKILL/"facts.csv")
    text,links,_=compose("⚡𠮷 {{scope}} {{n}} {{mean}} {{mean}}",ledger)
    assert len(links)==4
    assert links[0]["start"]==3
    assert text[links[-1]["start"]:links[-1]["end"]]=="3.2 V"


def test_refuses_modified_prior_and_overwrite(tmp_path):
    src=SKILL/"sample.md"
    facts=SKILL/"facts.csv"
    target=tmp_path/"v1"
    render(src,facts,target)
    with pytest.raises(FileExistsError):
        render(src,facts,target)
    (target/"draft.md").write_text("author edited",encoding="utf8")
    with pytest.raises(ValueError,match="Previous draft"):
        render(src,facts,tmp_path/"v2",target)
    assert not (tmp_path/"v2").exists()


def test_equal_render_and_changed_provenance(tmp_path):
    template=SKILL/"sample.md"
    before=tmp_path/"before"
    after=tmp_path/"after"
    original=SKILL/"facts.csv"
    copy=tmp_path/"facts.csv"
    copy.write_text(original.read_text(encoding="utf8").replace("示意均值","按天均值"),encoding="utf8")
    prior=render(template,original,before)
    newer=render(template,copy,after,before)
    assert newer["draft_sha256"]==prior["draft_sha256"]
    assert not (after/"changes.diff").read_bytes()
    assert newer["changed_scope_keys"]==["mean"] and newer["changed_value_keys"]==[]


def test_cli_is_reproducible(tmp_path):
    for version in ("a","b"):
        subprocess.run([sys.executable,SKILL/"bind.py",SKILL/"sample.md",SKILL/"facts.csv",
                        tmp_path/version],check=True)
    for filename in ("draft.md","evidence.json"):
        assert (tmp_path/"a"/filename).read_bytes()==(tmp_path/"b"/filename).read_bytes()


@pytest.mark.parametrize("df,reference",[(3,3.1824463053),(4,2.7764451052),(79,1.9904502102),(99,1.9842169516)])
def test_student_quantile(df,reference):
    assert abs(critical95(df)-reference)<1e-9


def test_full_drafts(tmp_path):
    out=tmp_path/"output"
    subprocess.run([sys.executable,ROOT/"examples/demo.py","--out",out],check=True)
    for folder in ("weather-v1","weather-v2","experiment-v1","experiment-v2"):
        path=out/folder
        evidence=json.loads((path/"evidence.json").read_text(encoding="utf8"))
        draft=(path/"draft.md").read_bytes()
        lines=draft.decode("utf8").splitlines()
        assert evidence["draft_sha256"]==sha256(draft).hexdigest()
        assert "{{" not in draft.decode("utf8") and not evidence["review"]
        for x in evidence["occurrences"]:
            value=evidence["facts"][x["key"]]["value"]
            assert lines[x["line"]-1][x["start"]:x["end"]]==(value if x["use"]=="literal" else "")
    experiment=(out/"experiment-v2/draft.md").read_text(encoding="utf8")
    assert experiment.count("299852.4 km/s")==4
    assert experiment.count("[299809.7, 299895.1] km/s")==2
    assert experiment.count("299836.7")==1
    assert all(w in experiment for w in ["10.1214/aos/1176343997","复核","独立同分布","共同的系统误差"])
    old=(out/"weather-v1/draft.md").read_text(encoding="utf8")
    new=(out/"weather-v2/draft.md").read_text(encoding="utf8")
    assert "111" in old and "116" in new and all(t.count("42.1 ppb")==2 for t in (old,new))
    e=json.loads((out/"weather-v2/evidence.json").read_bytes())
    assert sorted(e["changed_value_keys"])==["missing","n","population"]
    assert "mean" in e["changed_scope_keys"]
    assert [x["key"] for x in e["changes"] if x["fields"]==["basis"]]==["june","mean"]


def test_aggregate():
    groups=json.loads((ROOT/"examples/statistics.json").read_text(encoding="utf8"))["morley"]
    summary=summarize(groups)
    assert summary["df"]==4 and summary["run_df"]==99
    assert abs(summary["upper"]-299895.07830545)<1e-7
    assert abs(summary["run_lower"]-299836.72259317)<1e-7
