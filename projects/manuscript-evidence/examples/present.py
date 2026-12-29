"""Generate a self-contained reading copy from the two examples."""
from pathlib import Path
import json
from tempfile import TemporaryDirectory
import sys

from demo import build, HERE


def bundle(folder):
    db={}
    for name in ("weather","experiment"):
        db[name]=[]
        for version in ("v1","v2"):
            path=folder/(name+"-"+version)
            book=json.loads((path/"evidence.json").read_text(encoding="utf8"))
            db[name].append({"lines":(path/"draft.md").read_text(encoding="utf8").splitlines(),
                             "facts":book["facts"],"anchors":book["occurrences"],
                             "value":book.get("changed_value_keys",[]),"scope":book.get("changed_scope_keys",[])})
    return db


def main():
    html=(HERE/"layout.txt").read_text(encoding="utf8")
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)/"chapters"
        build(folder,json.loads((HERE/"statistics.json").read_text(encoding="utf8")))
        data=json.dumps(bundle(folder),ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
        with Path(sys.argv[1]).open("x",encoding="utf8",newline="\n") as out:
            out.write(html.replace("/*DATA*/{}",data))


if __name__=="__main__":
    main()

