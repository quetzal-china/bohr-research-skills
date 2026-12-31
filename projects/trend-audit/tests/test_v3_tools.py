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


def test_trend_inspector_brief_permission_venue_and_timeline_out_flag(tmp_path: Path, monkeypatch):
    case_dir = tmp_path / "ta_case"
    mat = case_dir / "materials"
    mat.mkdir(parents=True)
    (case_dir / "case.json").write_text(json.dumps({
        "case_id": "ta-brief-01",
        "output_contract": {"properties": {"case_id": {"type": "string"}, "note": {"type": ["string", "null"]}}, "required": ["case_id"]},
    }), encoding="utf-8")
    (mat / "records.csv").write_text(
        'id,title,year,venue,group\n'
        'P1,"Line1\nLine2",2022,ACL,LabA\n'
        'P2,Beta,2023,NeurIPS,LabA\n',
        encoding="utf-8",
    )
    (mat / "locked.txt").write_text("no access", encoding="utf-8")

    orig_read = Path.read_bytes

    def _guard(self: Path) -> bytes:
        if self.name == "locked.txt":
            raise PermissionError("denied")
        return orig_read(self)

    monkeypatch.setattr(Path, "read_bytes", _guard)
    rep = insp.inspect_trend_inputs(mat)
    assert rep["summary"]["structured_records"] == 2
    assert rep["top_venues"]["ACL"] == 1
    assert rep["top_groups"]["LabA"] == 2
    assert any(a["path"] == "locked.txt" and a["reason"] == "permission_denied" for a in rep["unreadable_alerts"])
    brief = insp.format_brief(rep)
    assert "ta-brief-01" in brief and "TOP_VENUES" in brief

    # Verify timeline.py accepts --out as documented in SKILL.md
    tl_out = tmp_path / "tl_out.json"
    proc = subprocess.run(
        [sys.executable, "-B", str(SKILL / "timeline.py"),
         str(SKILL / "sample.csv"), str(SKILL / "terms.json"), "--out", str(tl_out)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stderr
    assert tl_out.is_file()


def test_trend_auditor_union_types_quote_exemption_tiny_baseline_and_empty_signals(tmp_path: Path):
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({
        "case_id": "ta-edge",
        "output_contract": {
            "properties": {"case_id": {"type": "string"}, "optional_note": {"type": ["string", "null"]}},
            "required": ["case_id"],
        },
    }), encoding="utf-8")
    out = tmp_path / "res.json"
    out.write_text(json.dumps({
        "case_id": "ta-edge",
        "optional_note": None,
        "slices": [
            {"year": 2022, "topic_count": 1, "total_count": 50, "previous_count": 1, "growth_rate": 4.0},
            {"year": 2023, "topic_count": 5, "total_count": 60},
            {"year": 2024, "topic_count": 2, "total_count": 20, "quote": "Section XXX describes baseline"},
        ],
        "sensitivity": [],
        "lag_check": "",
        "venue_concentration": {},
    }), encoding="utf-8")
    res = aud.audit_output(case_path, out)
    assert res["status"] == "PASS", res
    wcodes = {w["code"] for w in res["warnings"]}
    assert {
        "tiny_baseline_pct_explosion",
        "possible_placeholder_in_quote",
        "missing_sensitivity_mention",
        "missing_indexing_lag_check",
        "missing_concentration_or_venue_scope_check",
    } <= wcodes

