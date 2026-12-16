from collections import Counter
from pathlib import Path
import json
import subprocess
import sys

import pytest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skill"))
sys.path.insert(0,str(ROOT/"examples"))
from layout import from_poppler, order, role_for, transcript
from demo import evaluate


def block(i,side,y,role="text",w=200):
    x={"L":60,"R":326,"F":60}[side]
    return dict(id=i,box=[x,y,x+w,y+70],weight=110,role=role)


def page():
    return [block(1,"L",100),block(2,"R",100),block(3,"L",190),block(4,"R",190)]


def test_interleaved():
    assert order(page(),600,800)["reading_order"]==[1,3,2,4]


def test_undisturbed():
    seq=page()
    out=order([seq[i] for i in (0,2,1,3)],600,800)
    assert out["moved"]==0 and out["method"]=="two_columns_native"


def test_margin_separate():
    blocks=page()+[block(5,"L",720,"folio")]
    out=order(blocks,600,800)
    assert out["margins"]==[5] and 5 not in out["reading_order"]


def test_centered_folio_and_nonfolio():
    assert role_for("2038",[285,770,310,785],12,False,600,800,12,1)=="folio"
    assert role_for("2038",[40,770,60,785],12,False,600,800,12,1)!="folio"
    assert role_for("Input",[60,18,99,26],7,False,600,800,12,1)=="text"


def test_ambiguous_dense_table():
    grid=[dict(id=i+10,weight=0,box=[x,50,x+30,60],role="text") for i,x in enumerate([70,220,340,455])]
    out=order(page()+grid,600,800)
    assert out["method"]=="native_uncertain" and "wide_table_candidate" in out["review"]
    assert out["moved"]==0


def test_overlapping_spanner():
    assert order(page()+[block("cap","F",130,"caption",440)],600,800)["method"]=="native_uncertain"


def test_horizontal_bands():
    data=page()+[block(5,"F",280,"caption",460)]
    for i,row in enumerate(page()):
        data.append(block(6+i,"RL"[i%2],400+90*(i//2)))
    assert order(data,600,800)["reading_order"]==[1,3,2,4,5,7,9,6,8]


def test_sparse_short_lines():
    rows=page()
    for row in rows:row["weight"]=3
    assert order(rows,600,800)["reading_order"]==[1,2,3,4]


def test_single_column():
    a=[block(1,"F",120,w=450),block(2,"F",240,w=420)]
    assert order(a,600,800)["method"]=="native"


def test_no_text():
    r=from_poppler(b'<doc><page width="612" height="792"></page></doc>')
    assert r["status"]=="partial" and "no_readable_body" in r["pages"][0]["review"]


def test_unicode_and_locator():
    raw='''<doc><page width="602" height="800"><flow>
    <block xMin="10" yMin="20" xMax="180" yMax="40">
    <line xMin="10" yMin="20" xMax="180" yMax="40">
    <word xMin="10" yMin="20" xMax="30" yMax="40">θ²</word>
    <word xMin="40" yMin="20" xMax="80" yMax="40">≤\x01</word>
    </line></block></flow></page></doc>'''.encode("utf8")
    r=from_poppler(raw)
    line=r["pages"][0]["blocks"][0]["lines"][0]
    assert line["text"]=="θ² ≤�" and line["words"][0]["bbox"]==[10,20,30,40]
    assert line["id"]=="p1.b0.l1"
    assert r["replaced_control_bytes"]==[[raw.index(b"\x01"),1]]
    assert "θ² ≤�" in list(transcript(r))


def test_invalid_dump():
    with pytest.raises(ValueError):
        from_poppler(b"<doc/>")


def test_overwrite_guard(tmp_path):
    src=tmp_path/"bad.pdf"
    src.write_text("sample")
    bad=tmp_path/"old.json"
    bad.write_text("existing")
    out=subprocess.run([sys.executable,ROOT/"skill/layout.py",src,bad],capture_output=True)
    assert out.returncode!=0 and bad.read_text()=="existing"


def test_retained_geometry():
    data=json.loads((ROOT/"examples/geometry.json").read_text(encoding="utf8"))
    for key,record in data.items():
        results,_=evaluate(record["pages"])
        assert results.get("losses",0)==0
        if key=="squad":
            assert results["raw"]==2 and results["reordered"]==0
        if key=="attention":
            assert results.get("pages_scored",0)==0


@pytest.mark.parametrize("name,role",[("Abstract","section"),("Table 1: Metrics","caption"),
                                    ("Figure 2. Left","caption"),("(15a)","equation_number_candidate")])
def test_role_hint(name,role):
    assert role_for(name,[23,125,54,142],10,False,600,800,11,2)==role



@pytest.mark.parametrize("field,expected",[
    ("no",None),
    ("yes (print:yes copy:yes change:no)",None),
    ("yes (print:yes copy:no change:yes)","restricted"),
    ("yes","restricted"),
    ("","unverified_permissions"),
])
def test_copy_permission(field,expected,monkeypatch,tmp_path):
    import layout
    info=subprocess.CompletedProcess(["pdfinfo"],0,("Encrypted: "+field).encode(),b"")
    assert layout.preflight(info)==expected
    if expected:
        monkeypatch.setattr(layout.shutil,"which",lambda x:x)
        def inspect(cmd, **kwargs):
            assert cmd[0]=="pdfinfo"
            return info
        monkeypatch.setattr(layout.subprocess,"run",inspect)
        assert layout.extract(tmp_path/"x.pdf")["status"]==expected
