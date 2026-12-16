import json
from pathlib import Path
import subprocess
import sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skill"))
from read_plot import calibrate, interval, read_panel, reconcile, value


def config():
    return json.loads((ROOT/"skill/sample.json").read_text(encoding="utf8"))


def source(**kwargs):
    return dict(dict(panel="Example-a",series="A",x="10",y="1",x_unit="s",y_unit="mV",locator="T1-R1"),**kwargs)


def test_reversed_log_calibration():
    ax=calibrate(dict(ticks=[[100,1],[200,0.1],[0,10]],unit="mV"))
    assert ax["model"]=="log"
    assert value(ax,100)==pytest.approx(1)
    p=interval(ax,100,2)
    assert p["lo"]<1<p["hi"] and p["unit"]=="mV"
    with pytest.raises(ValueError):
        interval(ax,201,1)


def test_require_third_tick_or_explicit_scale():
    with pytest.raises(ValueError):
        calibrate({"ticks":[[1,5],[2,6]]})
    assert calibrate({"ticks":[[1,5],[2,6]],"scale":"linear"})["two_tick_only"]


@pytest.mark.parametrize("ticks",[
    [[0,10000],[50,10005],[100,10010]],
    [[0,-1],[10,-1],[40,5]],
    [[0,0],[20,2],[20,3]],
    [[0,0],[10,4],[20,2]],
    [[0,0],[10,5],[100,6]],
    [[0,0],[10,5],[20,float("inf")]],
])
def test_ambiguous_or_invalid(ticks):
    with pytest.raises(ValueError):
        calibrate(dict(ticks=ticks))


def test_a_broken_axis_need_not_erase_another_series():
    plan=config()
    plan["series"].append({"id":"B","axes":["time","missing"]})
    r=read_panel(plan)
    assert r["status"]=="partial" and len(r["data"])==1
    assert r["issues"][0]["series"]=="B"


def test_disagreement_visible():
    r=read_panel(config())
    assert reconcile(r,[source(y="10")])["summary"]=={"discrepancy":1}
    assert reconcile(r,[source(y_unit="V")])["summary"]=={"check_units":1}
    assert reconcile(r,[source(panel="Example-b")])["summary"]=={"unbound_source":1}
    assert reconcile(r,[source(y="")])["summary"]=={"invalid_or_missing":1}
    assert reconcile(r,[source(x="19")])["summary"]=={"unmatched":1}
    assert reconcile(r,[source(),source(y="9")])["summary"]=={"multiple_rows":2}


def test_no_matching_by_vertical_reading():
    p=config()
    p["series"][0]["points"].append({"pixel":[100,40]})
    t=reconcile(read_panel(p),[source()])
    assert t["summary"]=={"ambiguous":1}
    assert len(t["unused"])==2


def test_no_unknown_unit_matches():
    p=config()
    del p["axes"]["time"]["unit"]
    r=read_panel(p)
    assert r["status"]=="partial"
    assert reconcile(r,[source(x_unit=None)])["summary"]=={"check_units":1}


def test_image_mismatch(tmp_path):
    image=pytest.importorskip("PIL.Image")
    f=tmp_path/"input.png"
    image.new("RGB",(32,30)).save(f)
    with pytest.raises(ValueError):
        read_panel(config(),f)


def test_image_crop_and_marker(tmp_path):
    image=pytest.importorskip("PIL.Image")
    f=tmp_path/"input.png"
    raster=image.new("RGB",(201,201),"white")
    raster.paste("red",(98,98,103,103))
    raster.paste("red",(0,0,6,6))
    raster.save(f)
    p=config()
    spec=p["series"][0]
    del spec["points"]
    spec.update(roi=[0,0,201,201],rgb=[[200,255],[0,50],[0,50]],core_area=[3,20],max_span=5)
    r=read_panel(p,f)
    assert r["issues"][0]["why"]=="near_crop"
    assert len(r["data"])==1
    assert r["data"][0]["evidence"]["pixel"]==[100,100]


def test_cli(tmp_path):
    out=tmp_path/"result.json"
    cmd=[sys.executable,ROOT/"skill/read_plot.py",ROOT/"skill/sample.json",out,"--table",ROOT/"skill/table.csv"]
    subprocess.run(cmd,check=True)
    x=json.loads(out.read_text(encoding="utf8"))
    assert x["table"]["summary"]=={"inside":1}
    assert x["axes"]["voltage"]["model"]=="log"
    assert x["data"][0]["x"]["value"]==10
    assert x["data"][0]["y"]["value"]==1
    before=out.read_bytes()
    assert subprocess.run(cmd).returncode!=0 and out.read_bytes()==before


def test_frozen_real_readings():
    sys.path.insert(0,str(ROOT/"examples"))
    from demo import evaluate
    observed=json.loads((ROOT/"examples/centres.json").read_text(encoding="utf8"))
    truth=json.loads((ROOT/"examples/reference.json").read_text(encoding="utf8"))
    reports={k:evaluate(k,v,truth[k]) for k,v in observed.items()}
    assert sum(len(r["data"]) for r in reports.values())==352
    assert sum(len(r["table"]["rows"]) for r in reports.values())==364
    assert reports["noaa"]["status"]=="read"
    for k in ("n2o","ch4"):
        assert reports[k]["status"]=="partial"
        assert reports[k]["table"]["summary"]=={"inside":106,"unmatched":6}
    m=reports["noaa"]["metrics"]
    assert m["average"]["core"]["mae"]<m["average"]["column_mean"]["mae"]
    assert m["deseasonalized"]["core"]["mae"]>m["deseasonalized"]["column_mean"]["mae"]



def test_duplicate_series_label():
    plan=config()
    plan["series"]*=2
    with pytest.raises(ValueError):
        read_panel(plan)


def test_pixel_outside_frame():
    p=config()
    p["size"]=[20,20]
    r=read_panel(p)
    assert not r["data"] and r["issues"][0]["why"]=="Point outside image"
