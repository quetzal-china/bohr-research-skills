from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "skill" / "scripts" / "audit_output.py"
PLAYBOOK = ROOT / "skill" / "references" / "EDGE_CASE_PLAYBOOK.md"


def test_r5_2_playbook_present():
    text = PLAYBOOK.read_text(encoding="utf-8")
    for kw in ("Multi-Column", "Split Tables", "OCR-Sparse", "Equation", "Section Hierarchy"):
        assert kw in text


def test_r5_2_audit_warn_first_contract(tmp_path: Path):
    case = tmp_path / "case.json"
    out = tmp_path / "result.json"
    case.write_text(json.dumps({"case_id": "ds-r5", "output_contract": ["case_id"]}), encoding="utf-8")
    out.write_text(json.dumps({"case_id": "ds-r5"}), encoding="utf-8")
    r_ok = subprocess.run([sys.executable, str(AUDIT), "--case", str(case), "--output", str(out)], capture_output=True, text=True)
    assert r_ok.returncode == 0, r_ok.stdout + r_ok.stderr

    out.write_text(json.dumps({"case_id": "wrong"}), encoding="utf-8")
    r_bad = subprocess.run([sys.executable, str(AUDIT), "--case", str(case), "--output", str(out)], capture_output=True, text=True)
    assert r_bad.returncode == 1
