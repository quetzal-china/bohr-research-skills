import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "skill" / "scripts" / "evidence_matrix.py"
AUDIT = ROOT / "skill" / "audit_output.py"


def test_r4_evidence_matrix_catches_circular_citations_unreconciled_conflict_and_missing_next_step(tmp_path):
    payload = {
        "evidence": [
            {"id": "E1", "family": "F1", "quality": "high", "source_type": "primary"},
            {"id": "E2", "family": "F2", "quality": "low", "source_type": "secondary", "cites_primary": "E1"},
            {"id": "E3", "family": "F3", "quality": "medium", "source_type": "primary"},
        ],
        "claims": [
            {
                "id": "C1",
                "claim": "Intervention improves yield",
                "supporting_evidence": ["E1", "E2"],
                "contradicting_evidence": ["E3"],
                "unresolved_gaps": ["No multi-center replication yet"],
            }
        ],
    }
    inp = tmp_path / "ledger.json"
    inp.write_text(json.dumps(payload), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(MATRIX), "--input", str(inp)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    rep = json.loads(proc.stdout)
    assert rep["summary"]["circular_double_count_claims"] == 1
    assert rep["summary"]["unreconciled_conflict_claims"] == 1
    assert rep["summary"]["gaps_without_next_step_claims"] == 1
    assert any("circular_or_secondary_double_count" in w for w in rep["warnings"])
    assert any("unreconciled_conflict" in w for w in rep["warnings"])
    assert any("gap_without_falsifiable_next_step" in w for w in rep["warnings"])


def test_r4_audit_output_warns_missing_gap_next_step_and_passes_exit_zero(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ri-r4", "output_contract": {"status": "string"}}), encoding="utf-8")
    out = tmp_path / "result.json"
    out.write_text(
        json.dumps({
            "case_id": "ri-r4",
            "status": "ok",
            "evidence_matrix": [{"id": "E1"}],
            "claims": [{"id": "C1", "evidence_ids": ["E1"], "counter": "checked", "family_sensitivity": "checked", "unresolved_gaps": ["Missing RCT"]}],
        }),
        encoding="utf-8",
    )
    proc = subprocess.run([sys.executable, str(AUDIT), "--case", str(case), "--output", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout
    rep = json.loads(proc.stdout)
    assert any(w["code"] == "missing_gap_and_next_step_separation" for w in rep["warnings"])
