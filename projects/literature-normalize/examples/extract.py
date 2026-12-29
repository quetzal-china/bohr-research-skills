"""Re-extract only distances and their signed published offsets from public sources."""
import argparse
import csv
from hashlib import sha256
from html import unescape
import io
import json
from pathlib import Path
import re
from urllib.request import urlopen

PAPERS={
    "1602.03837v1":"GW150914","1606.04855v1":"GW151226",
    "1706.01812v1":"GW170104","1711.05578v1":"GW170608",
    "1709.09660v1":"GW170814","1710.05832v1":"GW170817"
}
BASE="https://gwosc.org/eventapi/{}/GWTC-1-confident/"
HERE=Path(__file__).resolve().parent


def document(path, name, url):
    if path:
        return (path/name).read_bytes()
    with urlopen(url,timeout=40) as response:
        return response.read()


def extract(directory):
    rows=[]
    hashes={}
    def read(name,url):
        raw=document(directory,name,url)
        hashes[url]=sha256(raw).hexdigest()
        return raw.decode("utf-8-sig")

    for identifier,event in PAPERS.items():
        url="https://arxiv.org/abs/"+identifier
        text=read(identifier+".html",url)
        title=unescape(re.search(r"(?s)<title>(.*?)</title>",text)[1])
        abstract=unescape(re.search(r'(?s)<blockquote class="abstract[^>]*>(.*?)</blockquote>',text)[1])
        assert identifier in title
        if event=="GW150914":
            assert "September 14, 2015 at 09:50:45 UTC" in abstract
        else:
            assert event in title
        matches=list(re.finditer(r"\$(\d+)((?:[_^]\{[+-]\d+\}){2})(?:\$\s*Mpc|~\\mathrm\{Mpc\}\$)",abstract))
        assert len(matches)==1
        m=matches[0]
        down=re.search(r"_\{(-\d+)\}",m[2])[1]
        up=re.search(r"\^\{(\+\d+)\}",m[2])[1]
        rows.append(dict(id="paper-"+event,document="arXiv:"+identifier.split("v")[0],version="v1",
                         entity=event,metric="luminosity distance",condition="discovery-paper",
                         observation="abstract-estimate",uncertainty="reported offsets",
                         locator=url+"#abstract",value=m[1],minus=down,plus=up,unit="Mpc",
                         source_token=m[0]))

    doc="10.7935/82H3-HH23"
    name="luminosity_distance"
    js=json.loads(read("gwosc",BASE.format("json")),parse_float=str,parse_int=str)["events"]
    csv_rows=list(csv.DictReader(io.StringIO(read("gwcsv",BASE.format("csv")))))
    assert set(js)=={c["id"] for c in csv_rows}
    for kind,records in (("csv",csv_rows),("json",js.values())):
        for pos,row in enumerate(records,2):
            event=row["commonName"]
            key=event+"-v"+row["version"]
            assert row["reference"].lower().endswith(doc.lower())
            assert js[key]["GPS"]==row["GPS"] and js[key]["catalog.shortName"]==row["catalog.shortName"]
            locator=BASE.format(kind)+(f"#row={pos}" if kind=="csv" else "#/events/"+key)
            rows.append(dict(id=kind+"-"+key,document=doc,version="v"+row["version"],entity=event,
                             metric=name,condition=row["catalog.shortName"],observation=key,
                             uncertainty="reported offsets",locator=locator,
                             value=row[name],minus=row[name+"_lower"],plus=row[name+"_upper"],
                             unit=js[key][name+"_unit"],unit_locator=BASE.format("json")+"#/events/"+key+"/"+name+"_unit"))
    return {"hashes":hashes,"rows":rows}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory",type=Path,help="Cached original files, otherwise download")
    parser.add_argument("--write",type=Path,help="New directory in which to save extracted observations")
    args=parser.parse_args()
    packet=extract(args.directory)
    if args.write:
        args.write.mkdir(parents=True,exist_ok=False)
        for name,value in packet.items():
            with (args.write/(name+".json")).open("x",encoding="utf8") as f:
                json.dump(value,f,indent=2,ensure_ascii=False)
                f.write("\n")
    else:
        expected=json.loads((HERE/"rows.json").read_text(encoding="utf8"))
        assert {r["id"]:r for r in expected}=={r["id"]:r for r in packet["rows"]}
        h=json.loads((HERE/"hashes.json").read_text(encoding="utf8"))
        print("28 linked observations matched. Original captures with changed bytes:",
              sum(x!=h.get(k) for k,x in packet["hashes"].items()))

