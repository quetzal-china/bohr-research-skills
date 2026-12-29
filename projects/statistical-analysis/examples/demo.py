"""Replay the same published measurements from CSV and a temporary SQLite copy."""
import argparse
import csv
from pathlib import Path
import tempfile
import json
import sqlite3
import subprocess
import sys
from contextlib import closing

HERE=Path(__file__).resolve().parent
TOOL=HERE.parent/"skill"/"contrast.py"


def run(data, plan, output):
    subprocess.run([sys.executable, TOOL, data, plan, output],check=True)
    return json.loads(output.read_text(encoding="utf8"))


def demo(target):
    source=HERE/"warpbreaks.csv"
    plan=HERE/"plan.json"
    with source.open(encoding="utf-8", newline="") as stream:
        rows=list(csv.DictReader(stream))
    db=target/"copy.sqlite"
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE weaving (rownames INTEGER PRIMARY KEY, breaks INTEGER, wool TEXT, tension TEXT)")
        conn.executemany("INSERT INTO weaving VALUES (:rownames,:breaks,:wool,:tension)", rows)
        conn.commit()
    sqlite_plan=target/"sqlite.json"
    sqlite_plan.write_text(json.dumps(dict(json.loads(plan.read_text(encoding="utf8")),table="weaving")),encoding="utf8")
    raw=run(source,plan,target/"measurements.json")
    replay=run(db,sqlite_plan,target/"database.json")
    for field in ("counts","rows","summary","results","levene_median_p"):
        assert raw[field]==replay[field],field
    assert raw["counts"]=={"used":54}
    assert len(raw["summary"])==6 and all(c["n"]==9 for c in raw["summary"])
    assert raw["family_size"]==9
    print("CSV and read-only SQLite agree on 54 rows, 6 cells and 9 contrasts.")
    for result in raw["results"]:
        terms=" ".join(("+" if t["weight"]==1 else "-")+t["stratum"]+t["group"] for t in result["terms"])
        low,high=result["simultaneous_ci"]
        print(f"{terms:<18} estimate={result['estimate']:7.3f}  df={result['df']:6.2f}  "
              f"p={result['p']:.5f}  adjusted={result['p_adjusted']:.5f}  family CI [{low:.3f}, {high:.3f}]")
    nominal=sum(c["p"]<raw["alpha"] for c in raw["results"])
    adjusted=sum(c["reject_adjusted"] for c in raw["results"])
    print(f"Two-sided decisions at 0.05, marginal {nominal}/9, Bonferroni {adjusted}/9.")
    print("Differences are breaks per loom. Count data, n=9 per cell. Conditional approximation, not evidence of equality.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        demo(args.out)
    else:
        with tempfile.TemporaryDirectory() as folder:
            demo(Path(folder))

