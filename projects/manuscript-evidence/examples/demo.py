"""Create two pairs of editable chapters and trace a real change of analysis scope."""
from pathlib import Path
import argparse
import csv
import json
import sys
import tempfile

from recompute import sufficient, summarize, TABLES

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skill"))
from bind import render

R = "https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/"
S = "https://api.crossref.org/works/10.1214/aos/1176343997"
LEDGER = ["key", "value", "source", "locator", "basis", "requires"]


def experiment(data, count):
    summary = summarize(data["morley"][:count])
    rows = []
    doc = R+"morley.html"
    table = TABLES+"morley.tab"
    base = f"Expt 1..{count}, Run 1..20, sha256 {data['hashes']['morley']}"
    def add(key, value, loc, unit="", requires="", source=table):
        rows.append((key, value, source, loc, unit, requires))
    add("experiment.title", "连续测速记录的分析单位与区间估计", "title", source="Editorial choice")
    add("historical", "Michelson 于 1879 年进行", "Description", source=doc)
    add("offset", "299000 km/s", "Description, Speed encoding", source=doc)
    add("run_size", 20, "Description, runs per experiment", source=doc)
    add("range", f"1–{count}",base,"selected experimental groups")
    add("level", "95%", "central Student t interval", source="examples/recompute.py, critical95")
    add("table_id", 1, "first table", source="Editorial choice")
    add("data_ref", "[1]", "source label", source=doc)
    add("data_link", doc, "Description and Format", source=doc)
    add("historical_table", 6, "Source, Stigler 1977, Table 6", source=doc)
    add("bibliography", "Stigler SM (1977). Do Robust Estimators Work with Real Data? "
        "*The Annals of Statistics*, 5(6), 1055–1098. [DOI](https://doi.org/10.1214/aos/1176343997).",
        "message author, title, container-title, published, volume, issue, page, DOI", source=S)
    add("condition", "各实验均值独立同分布且近似正态", "analysis assumption", source="examples/recompute.py, summarize")
    add("run_condition", "各次读数独立同分布且近似正态", "sensitivity assumption", source="examples/recompute.py, summarize")
    add("method", "按实验均值和按读数分别复算", "summarize", source="examples/recompute.py")
    for key, field, formula in (
            ("group_count","groups","distinct Expt"), ("run_count","runs","count rows"),
            ("group_df","df","groups minus one"), ("run_df","run_df","runs minus one")):
        add(key,summary[field],base,formula)
    add("mean", f"{summary['mean']:.1f} km/s",base,"equal weight per experiment, add 299000")
    for key, prefix, required in (("cluster_ci","","condition"),("run_ci","run_","run_condition")):
        lo, hi = summary[prefix+"lower"], summary[prefix+"upper"]
        add(key,f"[{lo:.1f}, {hi:.1f}] km/s",base,
            f"examples/recompute.py summarize, t interval, df={summary[prefix+'df']}",required)
    for key, field in [("min_r","min_lag"),("max_r","max_lag")]:
        add(key, f"{summary[field]:.3f}",base,"extreme within-group lag-1 Pearson r, paired runs 1–19 / 2–20")
    return rows


def weather(data, complete):
    doc = R+"airquality.html"
    source = TABLES+"airquality.tab"
    col = "complete" if complete else "observed"
    scope = "六列均有记录" if complete else "臭氧有记录"
    rows = data["airquality"]
    sample = sum(r[col] for r in rows)
    total = sum(r["complete_total" if complete else "total"] for r in rows)
    days = sum(r["days"] for r in rows)
    loc = f'Month 5..9, Ozone, sha256 {data["hashes"]["airquality"]}'
    return [
        ("window","1973 年 5 月至 9 月",doc,"Description","",""),
        ("hours","13 时至 15 时",doc,"Details, Ozone","",""),
        ("units","ppb",doc,"Details, Ozone","",""),
        ("reference",doc,doc,"Format and Details","",""),
        ("days",days,source,loc,"count all days",""),
        ("population",scope,source,loc,col,""),
        ("n",sample,source,loc,col,""),
        ("missing",days-sample,source,loc,col,""),
        ("mean",f"{total/sample:.1f} ppb",source,loc,f"{scope}, {total}/{sample}", "n"),
        ("june",rows[1][col],source,"Month 6, Ozone",col,""),
        ("tab",1,"Editorial choice","first table","","")
    ]


def build(folder, data):
    folder.mkdir(parents=True,exist_ok=False)
    for kind, earlier, later in (("experiment",experiment(data,4),experiment(data,5)),
                                 ("weather",weather(data,True),weather(data,False))):
        previous = None
        for label, rows in (("v1",earlier),("v2",later)):
            ledger = folder/f"{kind}-{label}.csv"
            with ledger.open("x",encoding="utf8",newline="") as handle:
                writer=csv.writer(handle,lineterminator="\n")
                writer.writerow(LEDGER)
                writer.writerows(rows)
            target=folder/f"{kind}-{label}"
            report=render(HERE/(kind+".md"), ledger, target, previous)
            assert not report["unused"] and not report["review"]
            previous=target
        f=report["facts"]
        if kind=="experiment":
            assert f["mean"]["value"]=="299852.4 km/s" and f["cluster_ci"]["value"]=="[299809.7, 299895.1] km/s"
            assert f["run_ci"]["value"]=="[299836.7, 299868.1] km/s"
        else:
            assert f["mean"]["value"]=="42.1 ppb" and f["n"]["value"]=="116"
            assert "mean" not in report["changed_value_keys"] and "mean" in report["changed_scope_keys"]
        print(kind, "anchors",len(report["occurrences"]), "value changes",len(report["changed_value_keys"]),
              "scope changes",len(report["changed_scope_keys"]))
    print("Both ozone means round to 42.1 ppb. Denominators 111 and 116. Check the scope of the mean.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group()
    source.add_argument("--raw",type=Path,help="Directory of morley.tab and airquality.tab")
    source.add_argument("--live",action="store_true",help="Read the two public tables over HTTPS")
    parser.add_argument("--out",type=Path,help="New folder for retaining artifacts")
    args=parser.parse_args()
    data=json.loads((HERE/"statistics.json").read_text(encoding="utf8"))
    if args.raw or args.live:
        observed=sufficient(args.raw)
        if observed != data:
            raise ValueError("Input bytes or sufficient statistics changed. Inspect before release.")
        print("Checked 253 input rows against two source hashes and sufficient statistics")
    if args.out:
        build(args.out,data)
    else:
        with tempfile.TemporaryDirectory() as folder:
            build(Path(folder)/"work",data)


if __name__ == "__main__":
    main()
