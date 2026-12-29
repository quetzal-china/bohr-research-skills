import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TREND_METRICS = ROOT / "skill" / "scripts" / "trend_metrics.py"
AUDIT = ROOT / "skill" / "audit_output.py"


def test_r4_trend_metrics_catches_lag_tiny_baseline_hhi_synonym_split_and_venue_shift(tmp_path):
    records = [
        {"year": 2021, "topic": "Large Language Model", "group": "LabA", "venue": "ACL"},
        {"year": 2021, "topic": "Graph Neural", "group": "LabB", "venue": "ACL"},
        {"year": 2021, "topic": "Graph Neural", "group": "LabC", "venue": "ACL"},
        {"year": 2021, "topic": "Graph Neural", "group": "LabD", "venue": "ACL"},
        {"year": 2022, "topic": "Graph Neural", "group": "LabB", "venue": "ACL"},
        {"year": 2022, "topic": "Graph Neural", "group": "LabC", "venue": "ACL"},
        {"year": 2022, "topic": "Graph Neural", "group": "LabD", "venue": "ACL"},
        {"year": 2022, "topic": "SparseMoE", "group": "LabX", "venue": "ACL"},
        {"year": 2023, "topic": "LLM", "group": "LabX", "venue": "NeurIPS"},
        {"year": 2023, "topic": "Large Language Model", "group": "LabX", "venue": "NeurIPS"},
        {"year": 2023, "topic": "Large Language Model", "group": "LabX", "venue": "NeurIPS"},
        {"year": 2023, "topic": "Large Language Model", "group": "LabX", "venue": "NeurIPS"},
        {"year": 2023, "topic": "Large Language Model", "group": "LabX", "venue": "NeurIPS"},
        {"year": 2023, "topic": "SparseMoE", "group": "LabX", "venue": "NeurIPS"},
        {"year": 2023, "topic": "SparseMoE", "group": "LabX", "venue": "NeurIPS"},
        {"year": 2023, "topic": "SparseMoE", "group": "LabX", "venue": "NeurIPS"},
        {"year": 2024, "topic": "LLM", "group": "LabY", "venue": "NeurIPS"},
    ]
    inp = tmp_path / "corpus.json"
    inp.write_text(json.dumps(records), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(TREND_METRICS), "--input", str(inp)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    rep = json.loads(proc.stdout)
    assert rep["summary"]["indexing_lag_flag"] is True
    assert "Large Language Model" in rep["summary"]["tiny_baseline_topics"]
    assert rep["summary"]["concentrated_topic_count"] >= 1
    assert rep["summary"]["synonym_split_count"] >= 1
    assert rep["summary"]["venue_scope_shift_count"] >= 1
    assert any("latest_year_indexing_lag" in w for w in rep["warnings"])
    assert any("tiny_baseline_growth_explosion" in w for w in rep["warnings"])
    assert any("single_group_concentration" in w for w in rep["warnings"])
    assert any("synonym_drift_split" in w for w in rep["warnings"])
    assert any("venue_scope_shift" in w for w in rep["warnings"])


def test_r4_audit_output_warn_only_for_missing_lag_and_hhi_caveats(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "ta-r4", "output_contract": {"status": "string"}}), encoding="utf-8")
    out = tmp_path / "result.json"
    out.write_text(
        json.dumps({
            "case_id": "ta-r4",
            "status": "ok",
            "slices": [
                {"year": 2022, "topic_count": 10, "total_count": 100},
                {"year": 2023, "topic_count": 12, "total_count": 110},
                {"year": 2024, "topic_count": 3, "total_count": 30},
            ],
            "note": "denominator sensitivity checked",
        }),
        encoding="utf-8",
    )
    proc = subprocess.run([sys.executable, str(AUDIT), "--case", str(case), "--output", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout
    rep = json.loads(proc.stdout)
    codes = {w["code"] for w in rep["warnings"]}
    assert "missing_indexing_lag_check" in codes
    assert "missing_concentration_or_venue_scope_check" in codes
