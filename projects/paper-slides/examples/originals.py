"""Locate Table 5 on both original BERT PDFs with Poppler, then compare every cell."""
import hashlib
from pathlib import Path
import json
import re
import subprocess
import sys

HERE=Path(__file__).resolve().parent


def extract(path,digest):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
        raise ValueError("Unexpected PDF revision")
    text=subprocess.run(["pdftotext","-layout","-enc","UTF-8",str(path),"-"],
                        capture_output=True,check=True,timeout=60).stdout.decode("utf8")
    found=[]
    for page,body in enumerate(text.split("\f"),1):
        lines=body.splitlines()
        for i,line in enumerate(lines):
            if not line.startswith("Table 5: Ablation over the pre-training tasks"):
                continue
            cells=[]
            indices=[]
            for j in range(max(0,i-15),i):
                match=re.match(r"^\s*(BERTBASE|No NSP|LTR & No NSP|\+ BiLSTM)\s+((?:\d+\.\d\s+){4}\d+\.\d)(?:\s|$)",lines[j])
                if match:
                    cells.append([match[1],*match[2].split()])
                    indices.append(j+1)
            section=" ".join(" ".join(lines[max(0,i-13):i]).split())
            if "MNLI-m QNLI MRPC SST-2 SQuAD" not in section or "(Acc) (Acc) (Acc) (Acc) (F1)" not in section:
                raise ValueError("Source columns changed")
            found.append({"page":page,"lines":indices,"cells":cells})
    if len(found)!=1:
        raise ValueError("Expected one caption with the selected task matrix")
    return found[0]


def check(directory):
    data=json.loads((HERE/"bert.json").read_text(encoding="utf8"))
    a=extract(directory/"v1.pdf",data["v1_sha256"])
    b=extract(directory/"v2.pdf",data["file_sha256"])
    assert (a["page"],b["page"])==(11,8)
    assert a["cells"]==b["cells"]
    assert [line[0] for line in b["cells"]]==["BERTBASE","No NSP","LTR & No NSP","+ BiLSTM"]
    assert [line[1:] for line in b["cells"]]==list(data["rows"].values())
    return a,b


if __name__=="__main__":
    print(json.dumps(check(Path(sys.argv[1])),indent=2))


