import json
from pathlib import Path
import sys
import subprocess
import xml.etree.ElementTree as ET
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'skill'))
sys.path.insert(0,str(ROOT/'examples'))
from align import review,export,html,raised_digits,jats_text,load_jats
from demo import read,proof_trials


def source(text="An extract.",**fields):
    return {"document":"A","segments":[dict(id="a",locator="pp. 1–2",source=text,**fields)]}


def draft(translation="节选。"):
    return [dict(id="a",zh=translation)]


def codes(m,d):
    return [r["check"] for r in review(m,d)["segments"][0]["review"]]


def test_real_translation_pairs():
    m,d=read("source.json"),read("zh.json")
    assert review(m,d)==review(m,d[::-1])
    assert len(d)==6 and review(m,d)["status"]=="no_automatic_alert"
    c=proof_trials(m,d)
    assert sum(r["numeric_bag"] for r in c)==2
    assert [r["name"] for r in c if not r["flags"]]==["unsupported concept substitution","wrong comparison scope"]


@pytest.mark.parametrize("where",["source","draft"])
def test_no_silent_id_collision(where):
    m,d=source(),draft()
    if where=="source":
        m["segments"]*=2
    else:
        d*=2
    with pytest.raises(ValueError,match="duplicate"):
        review(m,d)


def test_not_all_does_not_mean_none():
    assert "scope_review" in codes(source("Not all agree."),draft("全都不同意。"))
    assert not codes(source("Not all agree."),draft("并非所有人都同意。"))


def test_unreadable_and_extra():
    report=review(source(""),[{"id":"b","zh":"无法回溯"}])
    assert report["unknown_ids"]==["b"]
    assert report["missing"]==["a"]
    assert report["unresolved"]==["a"]
    assert report["status"]=="review"


def test_scope_and_variant():
    m=source("A current density.")
    m["terms"]=[{"en":"current","zh":["电流","电流强度"],"ids":["a"]}]
    assert "term" in codes(m,draft("当前密度"))
    assert not codes(m,draft("电流密度"))
    m["segments"][0]["source"]="Recurrent"
    assert not codes(m,draft("循环"))
    m["terms"][0]["ids"]=["ghost"]
    with pytest.raises(ValueError):
        review(m,draft())


def test_same_bag_changed_attachment():
    m=source("A: H(δ) = 1, B: H(δ_{90}) = 0.9.",fixed=["H(δ) = 1","H(δ_{90}) = 0.9"])
    c=codes(m,draft("A：H(δ) = 0.9， B：H(δ_{90}) = 1。"))
    assert "number_unit" not in c
    assert c==["literal","literal"]


def test_invented_lock_invalid():
    with pytest.raises(ValueError,match="Unanchored"):
        review(source(fixed=["not_here"]),draft())


@pytest.mark.parametrize("a,b",[
    ("5.2 μm","5.2 mm"),("T = −4.9","T = +4.9"),
    ("[12, 13]","[13, 12]"),("3.1e-5","3.1e-6"),("12%","12"),
])
def test_alerts(a,b):
    assert codes(source(a),draft(b))


def test_layout_reconstruction():
    block={"lines":[{"spans":[dict(size=s,text=t,origin=(0,y)) for s,t,y in
                                [(10,"10",120),(7,"4",116),(10," δ",120),(7,"90",122)]]}]}
    assert raised_digits([block])==("10^{4} δ_{90}",[("4",-4),("90",2)])


def test_jats_superscripts_and_missing_math():
    raw='<p>10<sup>4</sup> <italic>δ</italic><sub>90</sub> <inline-formula id="E1">−<math>3</math></inline-formula></p>'
    value=jats_text(ET.fromstring(raw))
    assert value=="10^{4} δ_{90} [[inspect:E1]]"
    assert "inspect_original" in codes(source(value),draft(value))


def test_no_external_definitions(tmp_path):
    f=tmp_path/"in.xml"
    f.write_text('<!DOCTYPE p [<!ENTITY t "test">]><p>&t;</p>',encoding="utf8")
    with pytest.raises(ValueError,match="entity"):
        load_jats(f)


def test_resume_changed_source_and_origin(tmp_path):
    m=source()
    export(m,draft(),tmp_path/"a")
    read_draft=lambda name:json.loads((tmp_path/name/"resume.json").read_text(encoding="utf8"))
    newer=source("A revised extract.")
    d=read_draft("a")
    assert "source_changed" in codes(newer,d)
    export(newer,d,tmp_path/"b")
    assert "source_changed" in codes(newer,read_draft("b"))
    m["revision"]="v2"
    assert "origin_changed" in codes(m,d)
    with pytest.raises(FileExistsError):
        export(m,d,tmp_path/"a")


def test_html_escapes_user_input():
    report=review(source("</div><script>"),draft("<img>"))
    s=html(report)
    assert "<script" not in s and "<img" not in s
    assert "&lt;script&gt;" in s


def test_minimal_roundtrip(tmp_path):
    p=ROOT/"skill"
    out=tmp_path/"generated"
    subprocess.run([sys.executable,p/"align.py",p/"input.json",p/"draft.json",out],check=True)
    report=json.loads((out/"review.json").read_text(encoding="utf8"))
    assert report["total"]==2 and report["missing"]==["P2"] and report["unresolved"]==["P1","P2"]



def test_place_name_is_not_a_polarity_indicator():
    s=source("A site in Africa did not report trials.")
    assert not codes(s,draft("非洲的一个站点未报告试验。"))
    assert codes(s,draft("非洲的一个站点报告了试验。"))==["polarity_review"]


def test_same_numbers_different_bounds():
    s=source("The fraction was <10%.")
    assert codes(s,draft("比例为 >10%。"))==["bound_review"]
    assert not codes(s,draft("比例为 < 10%。"))


def test_preview_has_same_controls_as_live_code():
    from view import render
    assert render()==(ROOT/"examples/proof.html").read_text(encoding="utf8")


def test_legitimate_paraphrases_are_not_silently_rejected():
    report=review(read("source.json"),read("paraphrases.json"))
    assert report["unresolved"]==["Results.6.2","Discussion.2.1"]
    assert report["missing"]==[]
    assert all(v["zh"] for v in report["segments"])
    assert "仅显示需复核" in html(report)
