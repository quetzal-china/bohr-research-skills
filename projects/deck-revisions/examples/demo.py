"""Two controlled edits with actual NOAA values. Start with a generated, reordered fixture."""
import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE.parent/"skill"))
from fixture import original
from revise import scan,revise,digest


def values(csv_file):
    with csv_file.open(encoding="utf8",newline="") as f:
        records={int(r["month"]):r for r in csv.DictReader(f)}
    assert list(records)==[1,6,7] and all(r["year"]=="2024" for r in records.values())
    def change(key):
        return Decimal(records[7][key])-Decimal(records[6][key])
    return Decimal(records[1]["sdev"]),change("average"),change("deseasonalized")


def prepare(folder):
    folder.mkdir(parents=True,exist_ok=True)
    evidence=folder/"measurements.csv"
    with evidence.open("xb") as out:
        out.write((HERE/"measurements.csv").read_bytes())
    spread,raw,adjusted=values(evidence)
    assert (spread,raw,adjusted)==(Decimal("0.70"),Decimal("-1.36"),Decimal("0.70"))
    deck=folder/"input.pptx"
    original(deck,spread,raw,adjusted)
    return deck


def proposal(deck,number):
    index=scan(deck)
    source=(HERE/"measurements.csv").read_bytes()
    lines=source.decode("utf8").splitlines()
    evidence=[dict(file="measurements.csv",line=n,quote=lines[n-1],sha256=digest(source))
              for n in [1,3,4]]
    target="2/slide/4/1/2" if number==1 else "2/notes/7/2/1"
    slot=next(x for page in index["pages"] for x in page["slots"] if x["target"]==target)
    reason="Mark the direction of change" if number==1 else "Explain the two series in the speaker notes"
    after="+0.70" if number==1 else "July minus June gives 425.18 minus 424.48 ppm after adjustment. The raw difference is negative."
    return dict(parent_sha256=index["parent_sha256"],edits=[
        dict(target=target,old=slot["old"],context=slot["context"],new=after,reason=reason,evidence=evidence)])


def run(folder):
    base=prepare(folder)
    start=scan(base)
    # Literal substitution on the same native text runs. Both matches are recorded.
    baseline={slot["target"]:slot["old"].replace("0.70","+0.70")
              for pg in start["pages"] for slot in pg["slots"]
              if slot["old"].replace("0.70","+0.70")!=slot["old"]}
    assert set(baseline)=={"1/slide/4/1/2","2/slide/4/1/2"}
    current=base
    reports=[]
    for n in [1,2]:
        ops=proposal(current,n)
        plan=folder/f"round{n}.json"
        plan.write_text(json.dumps(ops,indent=2,ensure_ascii=False),encoding="utf8")
        dest=folder/f"r{n}"
        report=revise(current,plan,dest)
        reports.append(report)
        assert report["unchanged_parts"]==18 and len(report["changed_parts"])==1
        current=dest/"revision.pptx"
    assert start["parent_sha256"]==digest(base.read_bytes())
    assert reports[0]["revision"]==reports[1]["parent"]
    assert reports[0]["changed_parts"][0]["part"]=="ppt/slides/slide1.xml"
    assert reports[1]["changed_parts"][0]["part"]=="ppt/notesSlides/notesSlide1.xml"
    assert reports[0]["review_numbers"][0]["other_slots"]==["1/slide/4/1/2"]
    final=scan(current)
    assert start["pages"][0]==final["pages"][0]
    assert final["pages"][1]["slots"][3]["old"]=="+0.70"
    with ZipFile(folder/"r1/revision.pptx") as a, ZipFile(current) as b:
        for pg in start["pages"]:
            assert a.read(pg["slide"])==b.read(pg["slide"])
    output=dict(edited="2/slide/4/1/2",literal_targets=baseline,selected_targets=reports[0]["pages"][1]["changed"],
                raw_change_ppm="-1.36",adjusted_change_ppm="+0.70",january_daily_sd_ppm="0.70",
                unchanged_parts_each_round=[r["unchanged_parts"] for r in reports])
    (folder/"comparison.json").write_text(json.dumps(output,indent=2),encoding="utf8")
    print(json.dumps(output))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,help="New local run directory")
    args=parser.parse_args()
    if args.out:
        args.out.mkdir(parents=True)
        run(args.out)
    else:
        with TemporaryDirectory() as folder:
            run(Path(folder))

