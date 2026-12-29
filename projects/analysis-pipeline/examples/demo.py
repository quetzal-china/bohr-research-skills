"""Offline five-stage analysis, recovery, perturbation, and independent SQL confirmation."""
import argparse
import csv
import json
import math
from pathlib import Path
import sqlite3
import sys
import tempfile
from xml.etree import ElementTree as ET


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skill"))
from workflow import run, STAGES, sha, shown


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def same(a, b, names=STAGES):
    for f in names:
        assert (a/f).read_bytes() == (b/f).read_bytes(), f


def sql_check(csv_path, db, cfg, stats):
    with csv_path.open(encoding="utf8", newline="") as f:
        table = list(csv.reader(f))
    con = sqlite3.connect(db)
    try:
        con.execute("""CREATE TABLE mixes(source_row INTEGER PRIMARY KEY,cement TEXT,slag TEXT,
                       flyash TEXT,water TEXT,plasticizer TEXT,coarse TEXT,fine TEXT,days TEXT,strength TEXT)""")
        con.executemany("INSERT INTO mixes VALUES(?,?,?,?,?,?,?,?,?,?)", table[1:])
        con.commit()
        # Fixed and independently expressed reference, one row per pair for this source.
        statement = """
            WITH means AS (
                SELECT cement,slag,flyash,water,plasticizer,coarse,fine,
                    avg(CASE WHEN days='56' THEN 1.0*strength END) AS x,
                    avg(CASE WHEN days='100' THEN 1.0*strength END) AS y
                FROM mixes WHERE days IN ('56','100')
                GROUP BY cement,slag,flyash,water,plasticizer,coarse,fine
            )
            SELECT count(x), count(y), count(y-x), sum(y>x),
                   avg(y)-avg(x), avg(y-x) FROM means
        """
        nx, ny, pairs, positive, separate, common = con.execute(statement).fetchone()
        assert [nx, ny] == stats["units"] == [84, 52]
        assert stats["n_common"] == stats["larger"] == positive == pairs == 52
        assert math.isclose(separate, stats["metrics"]["within_level"]["delta"], abs_tol=1e-10)
        assert math.isclose(common, stats["metrics"]["common_key"]["delta"], abs_tol=1e-10)
        row_means = con.execute("""SELECT avg(CASE WHEN days='100' THEN strength END)
                                   - avg(CASE WHEN days='56' THEN strength END) FROM mixes""").fetchone()[0]
        assert math.isclose(row_means, stats["metrics"]["record"]["delta"], abs_tol=1e-10)
    finally:
        con.close()
    db_plan = db.with_suffix(".json")
    db_plan.write_text(json.dumps(dict(cfg, format="sqlite", table="mixes", row_id="source_row")), encoding="utf8")
    run(db, db_plan, db.parent/"database")
    return statement


def demo(folder):
    csv_path, plan = HERE/"concrete.csv", HERE/"comparison.json"
    folder.mkdir(exist_ok=False, parents=True)
    interrupted, resumed, cold = (folder/v for v in ("interrupted","resumed","fresh"))
    assert run(csv_path, plan, interrupted, stop_after="stats.json")["status"] == "interrupted"
    warm = run(csv_path, plan, resumed, previous=interrupted)
    full = run(csv_path, plan, cold)
    same(resumed, cold)
    assert sum(v["action"]=="computed" for v in warm["stages"].values()) == 2
    assert sum(v["action"]=="computed" for v in full["stages"].values()) == 5
    stats = read(cold/"stats.json")
    print("Interrupted after aggregation; resumed 2 stages vs 5 from scratch. Five outputs byte-identical.")
    print("Input", stats["rows"], "retained", stats["used"], "matched keys", stats["n_common"])
    print("Contrasts in MPa", {k: round(v["delta"],5) for k,v in stats["metrics"].items()})
    chart = ET.parse(cold/"plot.svg")
    report = (cold/"report.md").read_text(encoding="utf8")
    assert sha((cold/"plot.svg").read_bytes()) in report
    for k, data in stats["metrics"].items():
        node = chart.find(f".//*[@id='{k}']")
        assert float(node[0].text) == data["delta"] and shown(data["delta"]) in report
    cfg = read(plan)
    query = sql_check(csv_path, folder/"input.sqlite", cfg, stats)
    same(folder/"database", cold, STAGES[1:])
    (folder/"reference.sql").write_text(query,encoding="utf8")
    print("Raw SQLite run matches CSV from clean through report. Independent grouped SQL agrees.")
    changed = folder/"changed.json"
    changed.write_text(json.dumps(dict(cfg, levels=["28","56"])), encoding="utf8")
    new = run(csv_path, changed, folder/"changed", previous=cold)
    run(csv_path, changed, folder/"changed-fresh")
    same(folder/"changed", folder/"changed-fresh")
    assert new["stages"]["raw.json"]["action"] == "reused"
    assert sum(v["action"]=="computed" for v in new["stages"].values()) == 4
    alternative = read(folder/"changed/stats.json")
    print("28 to 56 days: reimport avoided. Four downstream stages recomputed.",
          alternative["n_common"],"matched keys.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,help="fresh folder to retain the run")
    args = parser.parse_args()
    if args.out:
        demo(args.out)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            demo(Path(tmp)/"demo")

