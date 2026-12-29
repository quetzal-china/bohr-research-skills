"""Local one-domain archival snapshot, copy-out and non-destructive rehearsal."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import unicodedata


def path_key(name):
    if not isinstance(name, str):
        raise ValueError("missing path")
    parts = name.split("/")
    for part in parts:
        if (not part or part.endswith((" ", ".")) or re.search(r'[<>:"\\|?*\x00-\x1f]', part)
                or part.split(".")[0].upper() in {"AUX", "PRN", "CON", "NUL"}
                or re.match(r"(?i)^(LPT|COM)[0-9](\.|$)", part)):
            raise ValueError("nonportable or unsafe path")
    return unicodedata.normalize("NFC", name).casefold()


def regular(node, folder=False):
    st = node.lstat()
    if (getattr(st, "st_file_attributes", 0) & 1024 or
            not (stat.S_ISDIR if folder else stat.S_ISREG)(st.st_mode)):
        raise ValueError("link or special node")
    return st


def root(path, create=False):
    path = Path(path).absolute()
    if ".." in path.parts:
        raise ValueError("use an absolute root or a simple relative root")
    if create:
        for part in reversed([path, *path.parents]):
            if not part.exists():
                part.mkdir(mode=0o700)
            regular(part, True)
    else:
        for part in [path, *path.parents]:
            regular(part, True)
    return path


def child(folder, name, create=False):
    path_key(name)
    f = folder
    for part in name.split("/")[:-1]:
        f = f / part
        if create:
            f.mkdir(mode=0o700, exist_ok=True)
        regular(f, True)
    return folder / name


def digest(path, stream=None):
    st = regular(path)
    h = sha256()
    with path.open("rb") as inp:
        if not os.path.samestat(st, os.fstat(inp.fileno())):
            raise ValueError("file identity changed")
        for data in iter(lambda: inp.read(1024 * 1024), b""):
            h.update(data)
            if stream is not None:
                stream.write(data)
    end = regular(path)
    if not os.path.samestat(st, end) or (st.st_size, st.st_mtime_ns) != (end.st_size, end.st_mtime_ns):
        raise ValueError("source changed during read")
    return h.hexdigest()


def install(src, dest, expected):
    """Publish a fully written sibling without overwriting a competing file."""
    try:
        dest.lstat()
    except FileNotFoundError:
        pass
    else:
        return "intact" if digest(dest) == expected else "conflict"
    tmp = tempfile.NamedTemporaryFile(dir=dest.parent, delete=False)
    staged = Path(tmp.name)
    try:
        with tmp as out:
            if digest(src, out) != expected:
                raise ValueError("content changed")
            out.flush()
            os.fsync(out.fileno())
        if digest(staged) != expected:
            raise ValueError("copy mismatch")
        os.link(staged, dest)
    finally:
        staged.unlink(missing_ok=True)
    return "copied"


def disjoint(a, b):
    if a == b or a in b.parents or b in a.parents:
        raise ValueError("use separate trees")


def inventory(source):
    """Names and stat only, on a directory already authorized for enumeration."""
    src=root(source)
    stack=[src]
    files, directories, issues=[], [], []
    while stack:
        current=stack.pop()
        try:
            st=regular(current,True)
            names=sorted(current.iterdir(),key=lambda r:(r.name.casefold(),r.name))
            directories.append(dict(path=current.relative_to(src).as_posix(),
                                    mode=oct(stat.S_IMODE(st.st_mode)),entries=len(names)))
        except (OSError,ValueError) as ex:
            issues.append(dict(path=current.relative_to(src).as_posix(),reason=error(ex)))
            continue
        for path in names:
            rel=path.relative_to(src).as_posix()
            try:
                path_key(rel)
                st=path.lstat()
                if stat.S_ISDIR(st.st_mode):
                    regular(path,True)
                    stack.append(path)
                else:
                    regular(path)
                    files.append(dict(path=rel,allow=False,size=st.st_size,
                                      mode=oct(stat.S_IMODE(st.st_mode)),modified_ns=st.st_mtime_ns))
            except (OSError,ValueError) as ex:
                issues.append(dict(path=rel,reason=error(ex)))
    return dict(scope=None,files=files,directories=directories,inventory_issues=issues)


def summary(rows):
    counts = Counter(r["status"] for r in rows)
    return dict(status="partial" if not rows or set(counts)-{"archived", "copied", "intact", "verified"} else "completed",
                counts=dict(counts), rows=rows)


def error(ex):
    return type(ex).__name__ if isinstance(ex, OSError) else str(ex)


def capture(source, plan, vault):
    src = root(source)
    dest = Path(vault).absolute()
    disjoint(src, dest)
    if not plan.get("scope") or not isinstance(plan.get("files"), list):
        raise ValueError("provide scope and files")
    if dest.exists():
        raise FileExistsError("use a new archive")
    root(dest, True)
    rows, known, archived = [], {}, {}
    for pos, item in enumerate(plan["files"], 1):
        rec = {"entry": pos}
        rows.append(rec)
        if not isinstance(item, dict) or item.get("allow") is not True:
            rec["status"] = "not_authorized"
            continue
        try:
            name = item["path"]
            key = path_key(name)
            rec["path"] = name
            if key in known:
                raise ValueError("source path duplicates or aliases another path")
            known[key] = pos
            file = child(src, name)
            st = regular(file)
            rec.update(size=st.st_size, mode=oct(stat.S_IMODE(st.st_mode)), modified_ns=st.st_mtime_ns)
            sha = digest(file)
            if item.get("sha256") and item["sha256"] != sha:
                raise ValueError("source pin mismatch")
            object_path = child(dest, "objects/"+sha, True)
            if install(file, object_path, sha) == "conflict":
                raise ValueError("object mismatch")
            rec.update(status="archived", sha256=sha, same_bytes_as=archived.get(sha))
            archived.setdefault(sha, pos)
            fields = item.get("fields", {})
            rec["metadata"] = {k:v for k,v in fields.items() if isinstance(v, list) and len(v)==2
                               and all(isinstance(x, str) and x.strip() for x in v)} if isinstance(fields, dict) else {}
            if rec["metadata"] != fields:
                rec["metadata_review"] = True
            target = item.get("target", name)
            try:
                path_key(target)
                rec["target"] = target
            except ValueError:
                rec["invalid_target"] = True
        except (OSError, ValueError, KeyError) as ex:
            rec.update(status="failed", reason=error(ex))
    by_name = {r["path"]:r for r in rows if r["status"] == "archived"}
    for rec in by_name.values():
        link = plan["files"][rec["entry"]-1].get("predecessor")
        if link is None:
            continue
        if (isinstance(link, list) and len(link)==3 and all(isinstance(s,str) and s.strip() for s in link)
                and link[1] in {"publication","administrative"} and link[0] in by_name
                and by_name[link[0]]["entry"] < rec["entry"]):
            old=by_name[link[0]]
            rec["predecessor"]=dict(entry=old["entry"],kind=link[1],evidence=link[2],
                                    bytes_changed=old["sha256"]!=rec["sha256"])
        else:
            rec["lineage_review"]=True
    report=summary(rows)
    report.update(scope=plan["scope"], retention=plan.get("retention"), objects=len(archived),
                  inventory_issue_count=len(plan.get("inventory_issues",[])))
    if report["inventory_issue_count"]:
        report["status"]="partial"
    if any(set(row)&{"lineage_review","metadata_review","invalid_target"} for row in rows):
        report["status"]="partial"
    with (dest/"index.json").open("x", encoding="utf8") as file:
        json.dump(report,file,ensure_ascii=False,indent=2)
    return dict(status=report["status"], counts=report["counts"], objects=len(archived),
                pin=digest(dest/"index.json"))


def load(vault, pin):
    path=root(vault)/"index.json"
    if not pin or digest(path) != pin:
        raise ValueError("index pin mismatch")
    data=path.read_bytes()
    if sha256(data).hexdigest()!=pin:
        raise ValueError("index changed")
    return json.loads(data)


def replay(vault, pin, mode="verify", dest=None, query=""):
    data=load(vault, pin)
    vault=root(vault)
    if mode=="find":
        return [r for r in data["rows"] if r["status"]=="archived"
                and query.casefold() in json.dumps([r["path"],r["metadata"]],ensure_ascii=False).casefold()]
    if mode not in ("restore","project","verify"):
        raise ValueError("unknown mode")
    field="path" if mode=="restore" else "target"
    collisions=defaultdict(list)
    if mode!="verify":
        output=Path(dest).absolute()
        disjoint(vault, output)
        root(output, True)
        for r in data["rows"]:
            if r["status"]=="archived" and r.get(field):
                collisions[path_key(r[field])].append(r["entry"])
    results=[]
    for r in data["rows"]:
        audit={"entry":r["entry"],"status":r["status"]}
        results.append(audit)
        if r["status"]!="archived":
            continue
        try:
            sha=r["sha256"]
            if not re.fullmatch("[a-f0-9]{64}",sha):
                raise ValueError("invalid object name")
            obj=child(vault,"objects/"+sha)
            if digest(obj)!=sha:
                raise ValueError("object mismatch")
            if mode=="verify":
                audit["status"]="verified"
                continue
            name=r[field]
            audit.update(destination=name,sha256=sha)
            if len(collisions[path_key(name)])>1:
                audit["status"]="target_collision"
                continue
            target=child(output,name,True)
            audit["status"]=install(obj,target,sha)
        except (OSError,ValueError,KeyError) as ex:
            audit.update(status="failed",reason=error(ex))
    report=summary(results)
    if data["status"]=="partial":
        report["status"]="partial"
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    sub.add_parser("inventory").add_argument("source",type=Path)
    for mode in ("capture","restore","project","verify","find"):
        s=sub.add_parser(mode)
        s.add_argument("vault",type=Path)
        if mode=="capture":
            s.add_argument("source",type=Path)
            s.add_argument("plan",type=Path)
        else:
            s.add_argument("pin")
        if mode in {"restore","project"}:
            s.add_argument("dest",type=Path)
        if mode=="find":
            s.add_argument("query")
    args=p.parse_args()
    if args.mode=="inventory":
        result=inventory(args.source)
    elif args.mode=="capture":
        result=capture(args.source,json.loads(args.plan.read_text(encoding="utf-8-sig")),args.vault)
    else:
        result=replay(args.vault,args.pin,args.mode,getattr(args,"dest",None),getattr(args,"query",""))
    print(json.dumps(result,ensure_ascii=True,indent=2))


if __name__=="__main__":main()

