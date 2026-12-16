"""Independent pre-capture manifest and an offline integrity rehearsal."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import os
import shutil
import tempfile
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill"))
from vault import capture, replay

REFS = {"v1.pdf":"https://arxiv.org/pdf/1706.03762v1",
        "v7.pdf":"https://arxiv.org/pdf/1706.03762v7",
        "2021.xml":"https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/2021.acl.xml",
        "2025.xml":"https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/2025.acl.xml"}


def oracle(folder):
    """No use of vault or object index. Only the demo's staged readable tree."""
    return {p.relative_to(folder).as_posix():sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


def trial(work, originals=None):
    work.mkdir(exist_ok=False)
    src=work/"incoming"
    src.mkdir()
    files=[]
    labels=["draft","revision","collection-2021","collection-2025"]
    alias=None
    for i,(filename,url) in enumerate(REFS.items()):
        name=("download"+Path(filename).suffix) if originals else "card.txt"
        path=f"研究 #{i+1}/入库/{name}"
        dest=src/path
        dest.parent.mkdir(parents=True)
        if originals:
            shutil.copyfile(originals/filename,dest)
        else:
            dest.write_text(filename+"\n"+url+"\n",encoding="utf8")
        rec=dict(path=path,allow=True,target=f"managed/{labels[i]}/{name}",
                 fields={"origin":[url,"source register entry "+str(i+1)]})
        if i==0:
            alias=path
        if i==1:
            rec["predecessor"]=[alias,"publication","arXiv record 1706.03762, v1 precedes v7"]
        files.append(rec)
    # Construct the alias and the restricted control before freezing the independent reference.
    shutil.copyfile(src/alias,src/"alias.bin")
    files.append(dict(path="alias.bin",allow=True,target="administration/alias.bin",
                      predecessor=[alias,"administrative","local copy register item 5"]))
    expected=oracle(src)
    denied=src/"withheld.bin"
    shutil.copyfile(src/alias,denied)
    files.append(dict(path="withheld.bin",allow=False))
    plan=dict(scope="internal evaluation",retention="demo session",files=files)
    (work/"reference.json").write_text(json.dumps(expected,ensure_ascii=False,indent=2),encoding="utf8")
    (work/"plan.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf8")
    target=work/"snapshot"
    receipt=capture(src,plan,target)
    pin=receipt["pin"]
    archive=json.loads((target/"index.json").read_text(encoding="utf8"))
    assert receipt["status"]=="partial" and receipt["objects"]==len(set(expected.values()))==4
    assert archive["rows"][1]["predecessor"]["bytes_changed"]
    assert not archive["rows"][4]["predecessor"]["bytes_changed"]
    assert archive["rows"][5]=={"entry":6,"status":"not_authorized"}
    assert replay(target,pin)["counts"]=={"verified":5,"not_authorized":1}
    projected=work/"managed-tree"
    project=replay(target,pin,"project",projected)
    assert oracle(projected)=={r["target"]:expected[r["path"]] for r in files if r["allow"]}
    # Simulate an offline transfer into an independent destination with no reference to the intake.
    transferred=work/"transferred"
    shutil.copytree(target,transferred)
    restored=work/"restored"
    restored_log=replay(transferred,pin,"restore",restored)
    assert oracle(restored)==expected
    assert not (restored/denied.name).exists()
    second=replay(transferred,pin,"restore",restored)
    assert second["counts"]=={"intact":5,"not_authorized":1}
    changed=b"local collaborator edits"
    (restored/alias).write_bytes(changed)
    conflict=replay(transferred,pin,"restore",restored)
    assert conflict["rows"][0]["status"]=="conflict"
    assert (restored/alias).read_bytes()==changed
    assert oracle(restored)["alias.bin"]==expected[alias]
    # Damage one disposable archive object and confirm both affected paths are isolated.
    (transferred/"objects"/expected[alias]).write_bytes(b"controlled damage")
    salvage=replay(transferred,pin,"restore",work/"salvaged")
    assert salvage["counts"]=={"failed":2,"copied":3,"not_authorized":1}
    assert oracle(work/"salvaged")=={n:h for n,h in expected.items() if h!=expected[alias]}
    assert replay(target,pin)["counts"]["verified"]==5
    for label,entry in [("receipt",receipt),("project",project),("restore",restored_log),
                        ("repeat",second),("conflict",conflict),("damage",salvage)]:
        (work/(label+".json")).write_text(json.dumps(entry,ensure_ascii=False,indent=2),encoding="utf8")
    assert {k:v for k,v in oracle(src).items() if k in expected}==expected
    # Same bytes and policy. Compare storage of one snapshot payload, excluding indexes and work trees.
    unique_bytes=sum(p.stat().st_size for p in (target/"objects").iterdir())
    source_bytes=sum((src/n).stat().st_size for n in expected)
    assert source_bytes-unique_bytes==(src/alias).stat().st_size
    return dict(material="originals" if originals else "generated metadata cards",
                authorized_paths=5,unique_objects=4,source_bytes=source_bytes,object_bytes=unique_bytes,
                unarchived_by_policy=1,verified_restores=5,repeat_writes=0,
                edit_conflicts=1,blocked_after_corruption=2,other_files_recovered=3)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--originals",type=Path,help="Folder containing v1.pdf, v7.pdf, 2021.xml and 2025.xml")
    p.add_argument("--out",type=Path,help="New folder for the rehearsal and individual reports")
    args=p.parse_args()
    if args.out:
        print(json.dumps(trial(Path(os.path.abspath(args.out)),args.originals)))
    else:
        with tempfile.TemporaryDirectory() as folder:
            print(json.dumps(trial(Path(folder)/"example",args.originals)))


if __name__=="__main__":
    main()

