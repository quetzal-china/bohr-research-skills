"""Tests for v3 direct-input trend inspector and direct-output trend-arithmetic/contract auditor."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

SKILL = Path(__file__).resolve().parents[1] / "skill"
sys.path.insert(0, str(SKILL))
import audit_output as aud  # noqa: E402
import inspect_trend_inputs as insp  # noqa: E402


def test_inspect_trend_inputs_detects_years_gaps_multidate_and_dups(tmp_path: Path):
    mat = tmp_path / "materials"
    mat.mkdir()
    (mat / "corpus.csv").write_text(
        "id,title,year,online_year,doi\n"
        "P1,Alpha Study,2021,2020,10.1000/a.1\n"
        "P2,Beta Study,2023,,10.1000/b.2\n"
        "P3,Duplicate Alpha,2021,,10.1000/A.1\n"
        "P4,Missing Year Study,,,\n",
        encoding="utf-8",
    )

    rep = insp.inspect_trend_inputs(mat)
    s = rep["summary"]
    assert s["structured_records"] == 4
    assert s["year_span"] == [2021, 2023]
    assert s["missing_year_records"] == 1
    assert s["missing_intermediate_years"] == [2022]
    assert s["multi_date_convention_conflicts"] == 1
    assert s["duplicate_doi_clusters"] == 1
    assert s["latest_year_indexing_lag_flag"] is False

    # Indexing-lag check on 3+ consecutive years with >35% final-year drop
    mat2 = tmp_path / "lag_mat"
    mat2.mkdir()
    rows = ["id,title,year"] + [f"A{i},P,{y}" for y in (2022, 2023) for i in range(10)] + ["B1,P,2024", "B2,P,2024"]
    (mat2 / "lag.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    rep2 = insp.inspect_trend_inputs(mat2)
    assert rep2["summary"]["latest_year_indexing_lag_flag"] is True
    assert rep2["latest_year_lag_alert"]["latest_year"] == 2024


def test_audit_output_pass_and_arithmetic_fault_injection(tmp_path: Path):
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "ta-01",
        "output_contract": {
            "required_fields": ["case_id", "status", "slices", "gaps"],
            "fields": {
                "case_id": {"type": "string"},
                "status": {"type": "string", "enum": ["complete", "partial", "empty"]},
                "slices": {"type": "array"},
                "gaps": {"type": "array"},
            },
        },
    }), encoding="utf-8")

    good = tmp_path / "good.json"
    good.write_text(json.dumps({
        "case_id": "ta-01",
        "status": "complete",
        "slices": [
            {"year": 2024, "topic_count": 188, "total_count": 864, "share": 0.2176, "share_pct": 21.76, "previous_count": 0, "growth_rate": None},
        ],
        "gaps": [{"id": "G1", "sensitivity": "checked denominator & alias"}],
    }), encoding="utf-8")
    ok = aud.audit_output(case_path, good)
    assert ok["status"] == "PASS" and ok["warning_count"] == 0

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({
        "case_id": "ta-01",
        "status": "complete",
        "slices": [
            {"year": 2024, "topic_count": 50, "total_count": 40, "share": 1.25, "share_pct": 125.0,
             "previous_count": 0, "growth_rate": 50.0, "note": "TBD"},
        ],
    }), encoding="utf-8")
    res = aud.audit_output(case_path, bad)
    codes = {x["code"] for x in res["fix_items"]}
    warn_codes = {x["code"] for x in res["warnings"]}
    assert res["status"] == "FAIL"
    assert {"missing_contract_field", "literal_placeholder"} <= codes
    assert {"topic_exceeds_denominator", "share_out_of_range",
            "percentage_out_of_range", "zero_baseline_growth_rate"} <= warn_codes

    proc = subprocess.run(
        [sys.executable, "-B", str(SKILL / "audit_output.py"),
         "--case", str(case_path), "--output", str(bad)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 1
