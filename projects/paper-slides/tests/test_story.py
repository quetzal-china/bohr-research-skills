"""Structural and numeric tests. Native rendering requires an actual Office runtime."""
import sys
from pathlib import Path
from xml.dom.minidom import parseString
import subprocess

import pytest

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE/"skill"))
sys.path.insert(0,str(HERE/"examples"))
from demo import facts,run
from story import compile_pages,load,save
from bind import D,P,slots,set_text,text,note_body,write_notes,children,links
from render import verify_text,inspect_export


@pytest.fixture
def baseline():
    return facts(load(HERE/"examples/bert.json")),load(HERE/"examples/outline.json")


def test_example():
    plan=run()
    assert plan["pages"][2]["table"][1]==["QNLI accuracy (%)","88.4","84.9"]
    assert plan["pages"][3]["table"][2]==["SQuAD F1","77.8","84.9"]
    assert all(p["sources"] for p in plan["pages"])


def test_same_value_row_swap(baseline):
    data,outline=baseline
    outline["slides"][2]["matrix"]["rows"]["QNLI accuracy (%)"][1]="d4"
    with pytest.raises(ValueError,match="wrong row"):
        compile_pages(data,outline)


@pytest.mark.parametrize("field",["version","source","metric","scope","unit"])
def test_no_mixed_subtraction(baseline,field):
    data,outline=baseline
    next(c for c in data if c["id"]=="a1")[field]="different"
    with pytest.raises(ValueError,match=field):
        compile_pages(data,outline)


def test_budget(baseline):
    data,outline=baseline
    outline["seconds"]-=1
    with pytest.raises(ValueError,match="Time budget"):
        compile_pages(data,outline)


def test_no_source_bypass(baseline):
    data,outline=baseline
    del outline["slides"][0]["refs"]
    with pytest.raises(ValueError,match="no evidence"):
        compile_pages(data,outline)


def test_unresolved_marker(baseline):
    data,outline=baseline
    outline["slides"][0]["fields"]["Subtitle"]="[[missing]]"
    with pytest.raises(ValueError,match="unknown fact"):
        compile_pages(data,outline)


def test_arithmetic_recomputed_after_edit(baseline):
    data,outline=baseline
    next(c for c in data if c["id"]=="b1")["value"]="85.1"
    plan=compile_pages(data,outline)
    assert "3.3" in plan["pages"][2]["fields"]["Title"]
    assert plan["pages"][2]["table"][1][2]=="85.1"
    assert "85.1" in plan["pages"][3]["notes"]


def test_inventory_uses_named_and_indexed_slots():
    d=parseString(f'<p:sld xmlns:p="{P}" xmlns:a="{D}"><p:sp><p:cNvPr name="Heading"/>'
                  '<p:ph idx="4"/><p:txBody><a:p><a:r><a:t>Old</a:t></a:r><a:r><a:t> extra</a:t>'
                  '</a:r></a:p></p:txBody></p:sp></p:sld>')
    s=slots(d)
    assert s["Heading"][0] is s["#4"][0]
    set_text(s["#4"][0],"Counts < 9 & 11")
    assert text(parseString(d.toxml()))=="Counts < 9 & 11"


def test_notes_preserve_cues_and_sources():
    d=parseString(f'<p:notes xmlns:p="{P}" xmlns:a="{D}"><p:sp><p:ph type="body"/>'
                  '<p:txBody><a:p/></p:txBody></p:sp></p:notes>')
    write_notes(note_body(d),{"notes":"Compare rows.","sources":["A","B"]})
    body=note_body(parseString(d.toxml()))
    assert [text(p) for p in children(body,"p",D)]==["Notes","Compare rows.","","","Sources","A","B"]
    assert len(children(body,"buChar",D))==3


def test_links():
    pack={"ppt/slides/_rels/slide6.xml.rels":b'<Relationships><Relationship Id="r1" Target="../notesSlides/notesSlide3.xml" Type="notesSlide"/></Relationships>'}
    assert links(pack,"ppt/slides/slide6.xml")["r1"]==("notesSlide","ppt/notesSlides/notesSlide3.xml")


def test_repeated_values_checked():
    box={"fields":{"Title":"Check"},"table":[["84.9","84.9"]],"number":1}
    assert verify_text(box,"Check 84.9 184.9")["missing_number_counts"]=={"84.9":1}
    assert not verify_text(box,"Check 84.9 84.9")["missing_number_counts"]


def test_changed_deck_rejects_stale_export(tmp_path):
    f=tmp_path/"case.pptx"
    f.write_bytes(b"changed")
    with pytest.raises(ValueError,match="changed"):
        inspect_export({"pptx_sha256":"old"},f,tmp_path/"out")


def test_cli_never_overwrites(tmp_path,baseline):
    data,outline=baseline
    f=tmp_path/"facts.json"
    save(f,data)
    out=tmp_path/"plan.json"
    cmd=[sys.executable,HERE/"skill/story.py",f,HERE/"examples/outline.json",out]
    subprocess.run(cmd,check=True)
    expected=out.read_bytes()
    assert subprocess.run(cmd).returncode!=0
    assert out.read_bytes()==expected



def test_consistent_but_outdated_document(baseline):
    data,outline=baseline
    for cell in data:
        cell["version"]="v1"
    with pytest.raises(ValueError,match="version"):
        compile_pages(data,outline)


def test_minimal_synthetic_case():
    plan=compile_pages(load(HERE/"skill/facts.json"),load(HERE/"skill/outline.json"))
    assert plan["pages"][0]["fields"]["Finding"]=="The observed gap was 2.5 ms."


def test_every_control():
    from controls import audit
    result=audit()
    assert result["single_cell_controls"]==result["axis_disagreements"]==380
    assert len(result["same_value_wrong_axis"])==4
