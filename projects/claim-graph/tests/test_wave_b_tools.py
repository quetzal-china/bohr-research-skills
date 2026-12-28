import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def _write_corpus(inp: Path) -> None:
    inp.mkdir(exist_ok=True)
    corpus = {
        "doi": "10.1000/paper1-only",
        "sources": [
            {"source_id": "p1", "doi": "10.1000/paper1-only", "paragraphs": [{"paragraph_id": "p1", "text": "Method A improves score by 5%."}]},
            {"source_id": "p2", "doi": "10.1000/paper2-only", "paragraphs": [{"paragraph_id": "p1", "text": "Method A fails on dataset X."}]},
        ],
    }
    (inp / "material.json").write_text(json.dumps(corpus), encoding="utf-8")
    (inp / "secondary-publisher.xml").write_text("<article><inline-formula><math><msub><mi>x</mi><mn>0</mn></msub></math></inline-formula></article>", encoding="utf-8")


def test_inspect_inputs_flags_shared_pids_root_meta_and_xml(tmp_path):
    inp = tmp_path / "input"
    _write_corpus(inp)
    (inp / "case.json").write_text(json.dumps({"case_id": "kg-demo", "output_contract": ["status", "graph", "queries"]}), encoding="utf-8")
    out = tmp_path / "inv.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert inv["summary"]["source_ids"] == ["p1", "p2"]
    assert inv["summary"]["shared_paragraph_id_count"] == 1
    assert any("overlapping_paragraph_ids" in w for w in inv["warnings"])
    assert any("primary" in w.lower() for w in inv["warnings"])
    assert any("XML contains inline/display formulas" in w for w in inv["warnings"])


def test_audit_output_warn_first_vs_contract_hard_fail(tmp_path):
    inp = tmp_path / "input"
    _write_corpus(inp)
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "kg-01", "output_contract": {"status": {"type": "string"}, "graph": {"type": "object"}, "queries": {"type": "array"}}}), encoding="utf-8")

    # Graph advisory issues (dangling alt node ID, paraphrased quote, <3 queries) -> MUST exit 0 with warnings!
    warn_case = tmp_path / "warn.json"
    warn_case.write_text(
        json.dumps({
            "case_id": "kg-01",
            "status": "ok",
            "graph": {
                "nodes": [{"id": "p1.A"}],
                "edges": [
                    {"id": "e1", "from": "p1.A", "to": "ext.node", "evidence": {"source_id": "p2", "paragraph_id": "p1", "quote": "improves score by 5%"}},
                ],
            },
            "queries": [{"q": "Q1"}],
        }),
        encoding="utf-8",
    )
    r_warn = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(warn_case), "--materials", str(inp)], capture_output=True, text=True)
    assert r_warn.returncode == 0, r_warn.stdout
    rep_w = json.loads(r_warn.stdout)
    assert any("not in primary node ID set" in w for w in rep_w["warnings"])
    assert any("quote differs" in w for w in rep_w["warnings"])
    assert any("fewer_than_3_queries" in w for w in rep_w["warnings"])

    # Provable contract failure -> MUST exit 1!
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "wrong", "status": "TODO", "graph": {}}), encoding="utf-8")
    r_bad = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert r_bad.returncode == 1
    assert len(json.loads(r_bad.stdout)["errors"]) >= 3
