import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_verify_stats_csv_and_bh_fdr(tmp_path):
    csv_f = tmp_path / "data.csv"
    csv_f.write_text(
        "group,value\nA,10\nA,11\nA,12\nA,11\nB,15\nB,16\nB,17\nB,16\nC,10\nC,12\nC,NA\n",
        encoding="utf-8",
    )
    out = tmp_path / "st.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "verify_stats.py"), str(csv_f), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["missing_or_invalid_rows"] == 1
    ab = next(x for x in rep["pairwise"] if x["pair"] == "A vs B")
    assert ab["diff_a_minus_b"] == -5.0
    assert ab["cohens_d"] < -5.0
    assert 0.0 <= ab["p_bh_fdr"] <= 1.0
