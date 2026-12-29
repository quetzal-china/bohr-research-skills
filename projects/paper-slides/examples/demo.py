"""Replay an annotated BERT table and optionally bind to a local five-slide skeleton."""
import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"skill"))
from story import compile_pages,load,save
from bind import process


def facts(data):
    out=[]
    tag=f"Table {data['table']}, p. {data['page']}"
    for code,row in zip("abcd",data["rows"],strict=True):
        for i,(value,metric,unit) in enumerate(zip(data["rows"][row],data["metrics"],data["unit"],strict=True)):
            out.append(dict(id=f"{code}{i}",source=data["source"],version=data["version"],
                            scope=data["scope"],row=row,metric=metric,unit=unit,
                            locator=f"{tag}, {row}, {metric}",value=value))
    out.append(dict(id="method",source=data["source"],version=data["version"],locator="p. 8, section 5.1",
                    scope=data["scope"],row="Design",metric="Method",unit="text",value=data["method"]))
    return out


def run(template=None,output=None):
    material=load(HERE/"bert.json")
    rows=facts(material)
    outline=load(HERE/"outline.json")
    plan=compile_pages(rows,outline)
    assert len(plan["pages"])==5 and plan["allocated_seconds"]==180
    assert [e["value"] for page in plan["pages"] for e in page["evidence"] if "formula" in e]==[
        "3.5","0.6","7.1","0.2","3.0"]
    # Controlled substitution. Swapping two equal readings preserves the visible matrix.
    counts=Counter(row["value"] for row in rows if row["id"]!="method")
    assert counts["84.9"]==2 and counts["82.1"]==2
    other=deepcopy(outline)
    other["slides"][2]["matrix"]["rows"]["QNLI accuracy (%)"][1]="d4"
    other["slides"][3]["matrix"]["rows"]["SQuAD F1"][1]="b1"
    try:
        compile_pages(rows,other)
    except ValueError as exc:
        assert "wrong row or metric" in str(exc)
    else:
        raise AssertionError("Wrong cell assignment escaped the comparison")
    print("20 cells, 5 pages, 180 seconds planned. Equal-value swap rejected.")
    for page in plan["pages"]:
        print(page["number"],page["fields"]["Title"])
    if output:
        output.mkdir(parents=True,exist_ok=False)
        save(output/"facts.json",rows)
        if template:
            plan=process(template,rows,outline,output/"talk.pptx")
            print("Editable pages",plan["editable_pages"],"unchanged template parts",plan["unchanged_template_parts"])
        save(output/"evidence.json",plan)
    return plan


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--template",type=Path)
    cli.add_argument("--out",type=Path)
    args=cli.parse_args()
    if args.template and not args.out:
        cli.error("Provide --out with --template")
    run(args.template,args.out)

