"""Offline replay from extracted pixels. --raw repeats pixel extraction on pinned original PNGs."""
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import mean, median, fmean
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"skill"))
from read_plot import file_hash, read_panel, reconcile, value

FILES={"noaa":("mlo.png","mlo.csv"),"ch4":("ch4_trend_gl.png","ch4_mm_gl.csv"),
       "n2o":("n2o_trend_gl.png","n2o_mm_gl.csv")}


def plan_for(name):
    return json.loads((HERE/(name+".json")).read_text(encoding="utf8"))


def read_original(plan,path):
    from PIL import Image
    from PIL.ImageChops import darker
    report=read_panel(plan,path)
    with Image.open(path) as image:
        image=image.convert("RGB")
    tests={}
    for spec in plan["series"]:
        key=spec["id"]
        x0,y0,x1,y1=spec["roi"]
        mask=Image.new("L",image.size,color=255)
        for c,(lo,hi) in zip(image.split(),spec["rgb"]):
            mask=darker(mask,c.point([255 if lo<=j<=hi else 0 for j in range(256)]))
        result=[]
        for p in report["data"]:
            if p["series"]!=key:
                continue
            x,y=map(round,p["evidence"]["pixel"])
            # All comparators get exactly the same x and mask. Local variants also receive the core's y.
            column=[v for v in range(y0,y1) if mask.getpixel((x,v))]
            local=[v for u in range(max(x0,x-3),min(x1,x+4))
                   for v in range(max(y0,y-3),min(y1,y+4)) if mask.getpixel((u,v))]
            wide=[v for v in column if mask.getpixel((x-1,v)) and mask.getpixel((x+1,v))]
            result.append(dict(pixel=p["evidence"]["pixel"],box=p["evidence"]["core_box"],
                        area=p["evidence"]["core_area"],column_mean=mean(column),
                        column_median=median(column),raw_patch=mean(local),
                        wide_only=mean(wide),span=max(column)-min(column)+1))
        tests[key]=result
    return {"source_sha256":file_hash(path),"visible":tests,"exceptions":report["issues"]}


def read_table(plan,path):
    rows=[]
    with path.open(encoding="utf-8-sig",newline="") as stream:
        lines=stream.readlines()
    first=next(i for i,line in enumerate(lines) if line.startswith("year,month,"))
    start=plan["axes"]["time"]["ticks"][0][1]
    for line,row in enumerate(csv.DictReader(lines[first:]),first+2):
        if int(row["year"])<start:
            continue
        for series in plan["series"]:
            name=series["id"]
            unc=row.get("unc") or row[name+"_unc"]
            rows.append(dict(panel=plan["panel"],series=name,x=row.get("decimal date") or row["decimal"],
                       y=row[name],x_unit="year",y_unit=plan["axes"][series["axes"][1]]["unit"],
                       month=row["year"]+"-"+row["month"].zfill(2),
                       table_unc=unc if float(unc)>=0 else None,locator=f"{path.name}:L{line}:{name}"))
    return {"source_sha256":file_hash(path),"records":rows}


def stats(errors):
    return dict(mae=fmean(map(abs,errors)),rmse=math.sqrt(fmean(x*x for x in errors)),
                maximum=max(map(abs,errors)),bias=fmean(errors))


def evaluate(name,pixels,table):
    plan=plan_for(name)
    for spec in plan["series"]:
        spec["points"]=pixels["visible"][spec["id"]]
    report=read_panel(plan)
    assert not report["issues"]
    report.update(image_sha256=pixels["source_sha256"],issues=pixels["exceptions"])
    rows=table["records"]
    links=reconcile(report,rows)
    report["table"]=dict(**links,sha256=table["source_sha256"])
    report["metrics"]={}
    report["status"]="partial" if pixels["exceptions"] or links["unused"] or set(links["summary"])!={"inside"} else "read"
    for spec in plan["series"]:
        sid=spec["id"]
        axis=report["axes"][spec["axes"][1]]
        pairs=[r for r in links["rows"] if r["state"] in ("inside","discrepancy") and r["original"]["series"]==sid]
        width=[]
        errors={k:[] for k in ("core","column_mean","column_median","raw_patch","wide_only","displayed")}
        for pair in pairs:
            obs=spec["points"][pair["index"]-1]
            target=float(pair["original"]["y"])
            for method,err in errors.items():
                if method=="displayed":
                    estimate=pair["estimate"]["value"]
                else:
                    yp=obs["pixel"][1] if method=="core" else obs[method]
                    estimate=value(axis,yp)
                err.append(estimate-target)
            width.append(pair["estimate"]["hi"]-pair["estimate"]["lo"])
        n=sum(r["series"]==sid for r in rows)
        metrics={method:stats(values) for method,values in errors.items()}
        delta=[abs(a)-abs(b) for a,b in zip(errors["core"],errors["column_mean"])]
        metrics["comparison"]=dict(matched=len(pairs),expected=n,
            full_width_range=[min(width),max(width)],
            better_equal_worse=[sum(d< -1e-9 for d in delta),sum(abs(d)<=1e-9 for d in delta),sum(d>1e-9 for d in delta)])
        report["metrics"][sid]=metrics
        print(name,sid,len(pairs),"/",n,"MAE",*(f"{k}={metrics[k]['mae']:.5f}" for k in errors),axis["unit"])
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw",type=Path,help="Directory with original pinned files")
    parser.add_argument("--out",type=Path,help="New directory for linked reports")
    args=parser.parse_args()
    if args.out:
        args.out.mkdir(parents=True,exist_ok=False)
    captured=json.loads((HERE/"centres.json").read_text(encoding="utf8"))
    references=json.loads((HERE/"reference.json").read_text(encoding="utf8"))
    for name,(image,table) in FILES.items():
        pixels,truth=captured[name],references[name]
        if args.raw:
            plan=plan_for(name)
            for path,item in ((args.raw/image,pixels),(args.raw/table,truth)):
                if file_hash(path)!=item["source_sha256"]:
                    parser.error(f"Revision differs: {path.name}. Inspect geometry and source dates before updating.")
            if read_original(plan,args.raw/image)!=pixels:
                parser.error("Pixel measurements changed")
            if read_table(plan,args.raw/table)!=truth:
                parser.error("Reference rows changed")
        report=evaluate(name,pixels,truth)
        assert report["table"]["summary"]==({"inside":140} if name=="noaa" else {"inside":106,"unmatched":6})
        assert report["table"]["unused"]==[]
        if args.out:
            (args.out/(name+".json")).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print("Re-extracted from original charts and tables" if args.raw else "Replayed saved centres and reference rows")


if __name__=="__main__":
    main()

