import json
import sys
from pathlib import Path
from zipfile import ZipFile
from copy import deepcopy
from xml.etree import ElementTree as ET

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skill"))
sys.path.insert(0,str(ROOT/"examples"))
from demo import run,prepare,proposal
from revise import scan,revise,digest,compare
from preview import export


@pytest.fixture
def setup(tmp_path):
    base=prepare(tmp_path)
    return base,proposal(base,1)


def apply(base,plan,out="out"):
    path=base.parent/"request.json"
    path.write_text(json.dumps(plan,ensure_ascii=False),encoding="utf8")
    return revise(base,path,base.parent/out)


def variant(base, mutate):
    destination=base.parent/"new.pptx"
    with ZipFile(base) as a,ZipFile(destination,"x") as b:
        for name in a.namelist():
            b.writestr(name,mutate(name,a.read(name)))
    return destination


def test_reordered_parts_and_two_rounds(tmp_path):
    run(tmp_path)
    idx=scan(tmp_path/"input.pptx")
    assert [p["slide"] for p in idx["pages"]]==["ppt/slides/slide2.xml","ppt/slides/slide1.xml"]
    assert (tmp_path/"r2/revision.json").is_file()


def test_preserve_run_style_on_both_sides(setup):
    base,plan=setup
    result=apply(base,plan)
    assert len(result["review_numbers"])==1
    with ZipFile(base) as a,ZipFile(base.parent/"out/revision.pptx") as b:
        member="ppt/slides/slide1.xml"
        old=ET.fromstring(a.read(member))
        new=ET.fromstring(b.read(member))
        assert len(old.findall(".//{*}r"))>=6
        assert [ET.tostring(x) for x in old.findall(".//{*}rPr")]==[ET.tostring(x) for x in new.findall(".//{*}rPr")]
        assert [s.text for s in old.findall(".//{*}t") if s.text!="0.70"]==[s.text for s in new.findall(".//{*}t") if s.text!="+0.70"]


def test_preserve_evidence_and_rollback(setup):
    base,plan=setup
    parent=digest(base.read_bytes())
    record=apply(base,plan)
    assert parent==digest(base.read_bytes())==record["parent"]
    assert all("sha256" in e for e in record["edits"][0]["evidence"])
    with pytest.raises(ValueError,match="Parent"):
        apply(base.parent/"out/revision.pptx",plan,"r2")


def test_hidden_requires_explicit_scope(setup):
    base,_=setup
    hidden=variant(base,lambda n,b:b.replace(b'<p:sld ',b'<p:sld show="0" ') if n.endswith("slide1.xml") else b)
    plan=proposal(hidden,1)
    assert scan(hidden)["pages"][1]["hidden"] and not scan(hidden)["pages"][0]["hidden"]
    with pytest.raises(ValueError,match="hidden"):
        apply(hidden,plan)
    plan["edits"][0]["allow_hidden"]=True
    assert apply(hidden,plan)["unchanged_parts"]==18


def test_wrong_shape_other_page_identical_number(setup):
    base,plan=setup
    plan["edits"][0]["target"]="1/slide/4/1/2"
    with pytest.raises(ValueError,match="context"):
        apply(base,plan)


@pytest.mark.parametrize("field,value",[
    ("old","0.7"),("reason",""),("new","0.70"),("new","x\ny"),
    ("target","0/slide/4/1/2"),("target","1/slide/90/1/1"),("evidence",[])
])
def test_invalid_edits(setup,field,value):
    base,plan=setup
    plan["edits"][0][field]=value
    with pytest.raises(ValueError):
        apply(base,plan)
    assert not (base.parent/"out/revision.pptx").exists()


def test_no_ambiguous_duplicate_edits(setup):
    base,plan=setup
    plan["edits"].append(deepcopy(plan["edits"][0]))
    with pytest.raises(ValueError,match="repeated"):
        apply(base,plan)


@pytest.mark.parametrize("field,value",[("quote","424.48"),("quote","999.00"),("line",0),
                                       ("file","../outside.txt"),("sha256","00"*32)])
def test_bad_source(setup,field,value):
    base,plan=setup
    plan["edits"][0]["evidence"][1][field]=value
    with pytest.raises(ValueError):
        apply(base,plan)


def test_text_escaping_and_multi_run_edits(setup):
    base,plan=setup
    clone=deepcopy(plan["edits"][0])
    clone.update(target="2/slide/4/1/1",old="Seasonally adjusted change  ",new="June & July <adjusted> ")
    plan["edits"].append(clone)
    report=apply(base,plan)
    assert len(report["changed_parts"])==1
    assert scan(base.parent/"out/revision.pptx")["pages"][1]["slots"][2]["context"]=="June & July <adjusted> +0.70 ppm"


def test_same_slide_footnote_drift_caught(setup):
    base,plan=setup
    apply(base,plan)
    modified=variant(base.parent/"out/revision.pptx",lambda n,b:b.replace(b"NOAA",b"XYZ") if n.endswith("slide1.xml") else b)
    with pytest.raises(ValueError,match="outside"):
        compare(base,modified,{"ppt/slides/slide1.xml":(plan["edits"],False)})


def test_export_fallback_does_not_touch_source(setup,monkeypatch):
    base,plan=setup
    monkeypatch.setattr("preview.shutil.which",lambda _:None)
    status=export(base,base.parent/"preview")
    assert status["status"]=="partial"
    assert not (base.parent/"preview/preview.pdf").exists()
    assert digest(base.read_bytes())==plan["parent_sha256"]


def test_existing_output_kept(setup):
    base,plan=setup
    path=base.parent/"out"
    path.mkdir()
    (path/"revision.pptx").write_bytes(b"prior")
    with pytest.raises(FileExistsError):
        apply(base,plan)
    assert (path/"revision.pptx").read_bytes()==b"prior"



def test_cli_reports_all_declared_changes(tmp_path):
    import subprocess
    base=prepare(tmp_path)
    plan=proposal(base,1)
    task=tmp_path/"first.json"
    task.write_text(json.dumps(plan),encoding="utf8")
    tool=[sys.executable,ROOT/"skill/revise.py"]
    summary=subprocess.check_output(tool+["scan",base])
    assert json.loads(summary)["parent_sha256"]==plan["parent_sha256"]
    subprocess.run(tool+["edit",base,task,tmp_path/"done"],check=True)
    assert scan(tmp_path/"done/revision.pptx")["pages"][1]["slots"][3]["old"]=="+0.70"


def test_outside_change_is_rejected(setup):
    base,plan=setup
    apply(base,plan)
    target=variant(base.parent/"out/revision.pptx",lambda name,data:data.replace(b"NOAA",b"XYZ") if name.endswith("slide2.xml") else data)
    with pytest.raises(ValueError,match="Unexpected part"):
        compare(base,target,{"ppt/slides/slide1.xml":(plan["edits"],False)})
