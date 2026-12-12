import json
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "skill" / "scripts"), str(ROOT / "examples"), str(ROOT / "tools")]
from darcy_case import packet
from independent_check import verify
from pack_check import check
from review import assemble, render


def test_source_review_and_relational_audit():
    case = packet()
    out = assemble(case)
    assert out["flow"]["retrieved_records"]["count"] == 9
    assert out["flow"]["duplicate_records"]["ids"] == ["R-FNO-AGAIN"]
    assert out["flow"]["alternate_version_records"]["ids"] == ["R-FNO-V1"]
    assert out["flow"]["full_pending_reports"]["ids"] == ["PILNO"]
    assert out["flow"]["included_reports"]["ids"] == ["FNO", "PDE", "UNO", "PINO", "DELFT"]
    assert verify(case, out) == {"flow_checks": 12, "groups_checked": 10,
                                 "rows_if_mistaken_for_studies": 22, "included_studies": 5}


def test_csv_like_id_inversion_is_independently_detected():
    case = packet()
    out = assemble(case)
    out["flow"]["alternate_version_records"]["ids"] = ["R-FNO-AGAIN"]
    with pytest.raises(ValueError, match="Independent flow check disagrees"):
        verify(case, out)


def test_pino_eligible_table_and_reporting_qualification():
    out = assemble(packet())
    assert out["evidence_matrix"]["PI-2X"]["intervention_value"] == 1.56
    assert out["evidence_matrix"]["PI-2X"]["comparator_value"] == 9.01
    assert out["reports"]["PINO"]["full_screen"]["decision"] == "include"
    assert any(change.get("previous") == "exclude" and change.get("current") == "include"
               for change in out["change_records"])


def test_pending_material_cannot_be_resolved_without_reading():
    case = packet()
    full = case["reports"][-1]["full_screen"]
    full.update(decision="include", rule_id="F1")
    with pytest.raises(ValueError, match="only verified full text"):
        assemble(case)


def test_pending_status_requires_honest_summary():
    case = packet()
    case["status"] = "completed"
    with pytest.raises(ValueError, match="honest partial"):
        assemble(case)


def test_version_is_not_a_duplicate():
    case = packet()
    case["records"][2]["duplicate_of"] = "R-FNO"
    with pytest.raises(ValueError, match="same version"):
        assemble(case)


def test_excluded_report_cannot_supply_extractions():
    case = packet()
    case["evidence"][0]["report_id"] = "REVIEW"
    with pytest.raises(ValueError, match="not from an included report"):
        assemble(case)


def test_heterogeneous_rows_cannot_be_filed_as_conflict():
    case = packet()
    case["summaries"].append({"id": "bad", "scope": "Darcy",
                              "finding": "Purported conflict", "kind": "conflict",
                              "evidence_ids": ["PDE-1", "DE-OOD-400-RES"]})
    with pytest.raises(ValueError, match="comparable groups and independent"):
        assemble(case)


def test_reprinted_result_does_not_count_as_new_original_study():
    case = packet()
    reused = {**case["evidence"][0], "id": "repeat", "report_id": "UNO", "record_id": "R-UNO",
              "origin_type": "reused", "original_locator": "FNO Table 4"}
    case["evidence"].append(reused)
    out = assemble(case)
    group = next(row for row in out["synthesis_groups"] if "repeat" in row["evidence_ids"])
    assert group["original_studies"] == ["S-FNO"]
    assert verify(case, out)["included_studies"] == 5


def test_missing_run_can_write_without_data():
    case = packet()
    case.update(status="missing_material", records=[], reports=[], quality=[], evidence=[])
    case["summaries"] = [case["summaries"][-2]]
    out = assemble(case)
    assert out["flow"]["full_reports_read"]["count"] == 0
    assert "missing_material" in render(out)


def test_cli_write(tmp_path):
    ledger = tmp_path / "ledger.json"
    ledger.write_text(json.dumps(packet()), encoding="utf-8")
    output = tmp_path / "output"
    subprocess.run([sys.executable, "-B", str(ROOT / "skill" / "scripts" / "review.py"),
                    str(ledger), "--out", str(output)], check=True)
    assert json.loads((output / "review.json").read_text(encoding="utf-8"))["case_id"] == packet()["case_id"]
    assert (output / "review.md").is_file()


def test_upload_capacity_and_encoding(tmp_path):
    assert check(ROOT / "skill")[0] == []
    (tmp_path / "invalid.txt").write_bytes(b"\xff")
    (tmp_path / "oversize.txt").write_bytes(b"." * 500_001)
    errors = check(tmp_path)[0]
    assert "invalid.txt is not UTF-8" in errors
    assert "oversize.txt is larger than 500 KB" in errors
