import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_verify_graph_diagnostics_advisory_exit_0(tmp_path):
    doc = {
        "graph": {
            "nodes": [{"id": "a"}, {"id": "b"}, {"id": "iso"}],
            "edges": [
                {"id": "e1", "from": "a", "to": "b", "predicate": "supports", "polarity": "positive", "evidence": "p1"},
                {"id": "e2", "from": "a", "to": "b", "predicate": "supports", "polarity": "positive"},
                {"id": "e3", "from": "a", "to": "b", "predicate": "opposes", "polarity": "negative", "evidence": "p2"},
                {"id": "e4", "from": "b", "to": "a", "predicate": "feeds", "evidence": "p3"},
                {"id": "e5", "from": "a", "to": "ghost", "predicate": "x"},
            ],
        }
    }
    sp = tmp_path / "g.json"
    sp.write_text(json.dumps(doc), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "verify_graph.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["isolated_node_count"] == 1
    assert len(rep["dangling_endpoints"]) == 1
    assert len(rep["duplicate_triples"]) == 1
    assert len(rep["unflagged_conflicts"]) == 1
    assert rep["cycle_nodes"]
