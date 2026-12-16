"""Run a short bilingual translation and a controlled proofing benchmark offline."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"skill"))
from align import export,review


def read(file):
    return json.loads((HERE/file).read_text(encoding="utf8"))


def proof_trials(m,drafts):
    # Deliberate controls. They are not field failure rates or model-generated first drafts.
    controls=[
        (1,"10^{4}","104","flattened exponent"),
        (1,"大于","不小于","weakened strict inequality"),
        (2,"并非都相互独立","都不相互独立","quantifier shift"),
        (2,"[32, 33]","[33, 32]","citation order"),
        (3,"不具有统计显著性","具有统计显著性","lost negation"),
        (4,"或许有人会提出","研究已经证明","stronger assertion"),
        (5,"有效直径","平均直径","term drift"),
        (5,"H(δ_{90}) = 0.9","H(δ_{90}) = 0.09","formula decimal"),
        (5,"H(δ) = 1","H(δ) ≤ 1","formula operator"),
        (5,"最小跳数","最大跳数","minimum to maximum"),
        (2,"真值","样本值","unsupported concept substitution"),
        (4,"各科学数据库之间","同一数据库内部","wrong comparison scope"),
    ]
    results=[]
    for n,old,new,label in controls:
        trial=deepcopy(drafts)
        original=trial[n]["zh"]
        assert original.count(old)==1
        trial[n]["zh"]=original.replace(old,new)
        flags=review(m,trial)["segments"][n]["review"]
        counts=lambda t:Counter(re.findall(r"\d+(?:\.\d+)?",t))
        numbers=counts(m["segments"][n]["source"])!=counts(trial[n]["zh"])
        results.append(dict(name=label,segment=trial[n]["id"],replaced=old,replacement=new,
                            numeric_bag=numbers,flags=flags))
    return results


def run(dest):
    source,draft=read("source.json"),read("zh.json")
    part=export(source,draft[:3],dest/"part")
    assert part["missing"]==[r["id"] for r in draft[3:]]
    resumed=json.loads((dest/"part/resume.json").read_text(encoding="utf8"))
    for i in range(3,len(draft)):
        resumed[i].update(draft[i])
    final=export(source,resumed,dest/"proof")
    assert final["status"]=="no_automatic_alert" and final["total"]==6
    assert review(source,draft[::-1])==final
    trial=proof_trials(source,draft)
    (dest/"controls.json").write_text(json.dumps(trial,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print("Original bilingual pairs",final["total"],"missing after resume",len(final["missing"]))
    print("Constructed edits",len(trial),"number multiset",sum(t["numeric_bag"] for t in trial),
          "segment alerts",sum(bool(t["flags"]) for t in trial))
    print("Missed controls",[t["name"] for t in trial if not t["flags"]])
    variants=review(source,read("paraphrases.json"))
    print("Author-assessed paraphrases flagged",variants["unresolved"])
    return trial


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,help="Fresh directory for keeping all generated evidence")
    a=p.parse_args()
    if a.out:
        a.out.mkdir(parents=True,exist_ok=False)
        run(a.out)
    else:
        with TemporaryDirectory() as d:
            run(Path(d))

