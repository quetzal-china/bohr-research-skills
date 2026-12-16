import csv
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from xml.etree import ElementTree as ET

import pytest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skill"))
from workflow import run, STAGES, sha


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def fixture(root, text="id,g,val\nA,L,2\nA,L,2\nA,H,5\nB,L,40\n", **extra):
    src = root/"table.csv"
    cfg = root/"plan.json"
    src.write_text(text, encoding="utf8",newline="")
    plan = dict(format="csv", key=["id"], axis="g", levels=["L","H"], value="val",unit="u")
    cfg.write_text(json.dumps({**plan, **extra}), encoding="utf8")
    return src,cfg


def check_same(first, second, files=STAGES):
    for key in files:
        assert (first/key).read_bytes() == (second/key).read_bytes()


def count(result):
    return sum(row["action"] == "computed" for row in result["stages"].values())


def test_contrast_with_repeat_and_unmatched(tmp_path):
    src,cfg = fixture(tmp_path)
    out = tmp_path/"run"
    assert run(src,cfg,out)["status"]=="completed"
    s=read(out/"stats.json")
    assert s["used"] == [3,1]
    assert s["metrics"]["record"]["delta"] == pytest.approx(5-44/3)
    assert s["metrics"]["within_level"]["delta"] == -16
    assert s["metrics"]["common_key"]["delta"] == 3
    assert s["pairs"][0]["left"]==[1,2]
    assert s["cells"][0]["distinct_values"]==1
    assert (out/"source.csv").read_bytes()==src.read_bytes()


@pytest.mark.parametrize("step",STAGES[:-1])
def test_resume_at_every_boundary(tmp_path,step):
    src,cfg=fixture(tmp_path)
    prev=tmp_path/"prev"
    assert run(src,cfg,prev,stop_after=step)["status"]=="interrupted"
    out=tmp_path/"new"
    r=run(src,cfg,out,previous=prev)
    assert count(r)==4-STAGES.index(step)
    run(src,cfg,tmp_path/"fresh")
    check_same(out,tmp_path/"fresh")


@pytest.mark.parametrize("step",STAGES)
def test_corruption_forces_rebuild_from_first_problem(tmp_path,step):
    src,cfg=fixture(tmp_path)
    prev=tmp_path/"prev"
    run(src,cfg,prev)
    (prev/step).write_bytes(b"damaged checkpoint")
    out=tmp_path/"new"
    r=run(src,cfg,out,previous=prev)
    assert count(r)==5-STAGES.index(step)
    run(src,cfg,tmp_path/"fresh")
    check_same(out,tmp_path/"fresh")
    assert (prev/step).read_bytes()==b"damaged checkpoint"


def test_data_perturbed_same_shape(tmp_path):
    src,cfg=fixture(tmp_path)
    run(src,cfg,tmp_path/"first")
    src.write_bytes(src.read_bytes().replace(b"A,H,5",b"A,H,9"))
    out=tmp_path/"new"
    assert count(run(src,cfg,out,previous=tmp_path/"first"))==5
    assert read(out/"stats.json")["metrics"]["common_key"]["delta"]==7


def test_reverse_levels(tmp_path):
    src,cfg=fixture(tmp_path)
    run(src,cfg,tmp_path/"first")
    src,cfg=fixture(tmp_path,levels=["H","L"])
    out=tmp_path/"new"
    assert count(run(src,cfg,out,previous=tmp_path/"first"))==4
    assert read(out/"stats.json")["metrics"]["common_key"]["delta"]==-3


def test_unit_spelling_only(tmp_path):
    src,cfg=fixture(tmp_path)
    run(src,cfg,tmp_path/"first")
    src,cfg=fixture(tmp_path,unit="units & marks")
    out=tmp_path/"new"
    assert count(run(src,cfg,out,previous=tmp_path/"first"))==2
    ET.parse(out/"plot.svg")
    assert "units & marks" in (out/"report.md").read_text(encoding="utf8")


def test_empty_and_no_imputation(tmp_path):
    src,cfg=fixture(tmp_path,"id,g,val\n")
    out=tmp_path/"run"
    assert run(src,cfg,out)["status"]=="partial"
    assert all(r["delta"] is None for r in read(out/"stats.json")["metrics"].values())
    assert "NA" in (out/"report.md").read_text(encoding="utf8")
    assert not ET.parse(out/"plot.svg").findall(".//{*}circle")


def test_no_common_keys(tmp_path):
    src,cfg=fixture(tmp_path,"id,g,val\nA,L,2\nB,H,8\n")
    out=tmp_path/"run"
    assert run(src,cfg,out)["status"]=="partial"
    m=read(out/"stats.json")["metrics"]
    assert m["record"]["delta"]==6 and m["common_key"]["delta"] is None


def test_missing_invalid_outside_and_zero(tmp_path):
    src,cfg=fixture(tmp_path,"id,g,val\nA,L,0\nA,H,0\nA,H,NA\n,,\nB,H,1_2\nB,L,NaN\nB,T,3\n")
    out=tmp_path/"run"
    assert run(src,cfg,out)["status"]=="partial"
    s=read(out/"stats.json")
    assert s["exclusions"]=={"missing":[3,4],"invalid_number":[5,6],"outside":[7]}
    assert s["metrics"]["common_key"]["delta"]==0
    assert s["same"]==1
    assert "nan" not in (out/"plot.svg").read_text().lower()


def test_quoted_csv_and_numeric_keys(tmp_path):
    src,cfg=fixture(tmp_path,'id,g,val,notes\n01,L,4,"hello\nthere"\n1.0,H,5,x\n',numeric_keys=["id"])
    out=tmp_path/"yes"
    run(src,cfg,out)
    assert read(out/"stats.json")["n_common"]==1
    cfg.write_text(json.dumps({**read(cfg),"numeric_keys":[]}),encoding="utf8")
    run(src,cfg,tmp_path/"no",previous=out)
    assert read(tmp_path/"no/stats.json")["n_common"]==0
    assert read(out/"raw.json")["rows"][0]["notes"]=="hello\nthere"


@pytest.mark.parametrize("text",["id,g\nA,L\n","id,g,g\nA,L,2\n","id,g,val\nA,L\n",""])
def test_malformed_inputs(tmp_path,text):
    src,cfg=fixture(tmp_path,text)
    out=tmp_path/"run"
    with pytest.raises(ValueError):
        run(src,cfg,out)
    assert read(out/"progress.json")["status"]=="failed"
    assert not (out/"report.md").exists()


def test_sqlite_bad_key_and_safe_identifiers(tmp_path):
    _,cfg=fixture(tmp_path,format="sqlite",table="m",row_id="idx")
    db=tmp_path/"sample.db"
    con=sqlite3.connect(db)
    con.executescript("CREATE TABLE m(idx,id,g,val);INSERT INTO m VALUES(1,'a','L',0),(1,'a','H',1);")
    con.close()
    original=sha(db.read_bytes())
    with pytest.raises(ValueError,match="unique"):
        run(db,cfg,tmp_path/"run")
    _,cfg=fixture(tmp_path,format="sqlite",table='m"; DROP TABLE m;--',row_id="idx")
    with pytest.raises(ValueError,match="physical"):
        run(db,cfg,tmp_path/"run2")
    assert sha(db.read_bytes())==original


def test_no_overwrite_and_code_copy(tmp_path):
    src,cfg=fixture(tmp_path)
    out=tmp_path/"run"
    run(src,cfg,out)
    with pytest.raises(FileExistsError):
        run(src,cfg,out)
    subprocess.run([sys.executable,out/"workflow.py",out/"source.csv",out/"plan.json",tmp_path/"copy"],check=True)
    check_same(out,tmp_path/"copy")


def test_uci_independent_sql_and_perturbation(tmp_path):
    subprocess.run([sys.executable,ROOT/"examples/demo.py","--out",tmp_path/"results"], check=True)
    r=read(tmp_path/"results/fresh/stats.json")
    assert r["rows"]==1030 and r["n_common"]==52
    assert round(r["metrics"]["common_key"]["delta"],5)==4.12545
    assert round(r["metrics"]["record"]["delta"],5)==-4.22128



def test_extreme_values_and_negative_share(tmp_path):
    src,cfg=fixture(tmp_path,"id,g,val\nA,L,2\nA,H,1\nB,L,0\nB,H,10000\nC,L,4\nC,H,4\n")
    out=tmp_path/"audit"
    run(src,cfg,out)
    s=read(out/"stats.json")
    assert s["spread"]=={"min":-1,"median":0,"max":10000,"negative_fraction":1/3}
    assert s["n_common"]==3 and s["smaller"]==s["larger"]==s["same"]==1


def test_tail_difference_not_merged(tmp_path):
    src,cfg=fixture(tmp_path,"id,g,val\n1.000000000000000001,L,2\n1.000000000000000002,H,5\n",numeric_keys=["id"])
    out=tmp_path/"audit"
    run(src,cfg,out)
    assert read(out/"stats.json")["n_common"]==0


def test_partial_manifest_recomputed(tmp_path):
    src,cfg=fixture(tmp_path)
    prev=tmp_path/"before"
    run(src,cfg,prev)
    (prev/"progress.json").write_bytes(b'{"stages":')
    out=tmp_path/"after"
    assert count(run(src,cfg,out,previous=prev))==5
    check_same(out,prev)


def test_separate_sql_null_and_text(tmp_path):
    _,cfg=fixture(tmp_path,format="sqlite",table="m",row_id="idx")
    db=tmp_path/"sample.db"
    con=sqlite3.connect(db)
    con.executescript("""CREATE TABLE m(idx,id,g,val);
        INSERT INTO m VALUES(1,'a','L',0),(2,'a','H',1),(3,'b','L',NULL),(4,'b','H','abc');""")
    con.close()
    out=tmp_path/"db"
    run(db,cfg,out)
    stats=read(out/"stats.json")
    assert stats["exclusions"]=={"missing":[3],"invalid_number":[4]}
    assert stats["metrics"]["common_key"]["delta"]==1
    assert stats["status"]=="partial"

