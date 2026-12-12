import json
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "skill" / "scripts"), str(ROOT / "examples"), str(ROOT / "tools")]

from assemble import assess, markdown
from materials_case import packet
from pack_check import check


def test_real_demo_conclusions():
    result = assess(packet(), ROOT / "examples")
    c1, c2 = result["main_result"]["claims"]
    assert c1["decision"] == "prior_in_scope"
    assert c1["same_work_ids"] == ["10.1038/s41467-023-42992-y", "10.1038/s41524-023-01012-9"]
    assert c2["decision"] == "partially_overlaps"
    assert c2["same_work_ids"] == []
    assert {doc["canonical_work"] for doc in result["sources"] if doc["id"].startswith("DISC")} == {
        "10.1038/s42256-025-01055-1"}
    assert all(ref["checked_against_local_text"] for ref in result["evidence"].values())
    assert "移除一般性的跨版本评价" in markdown(result)


def test_different_studies_cannot_make_one_prior_art():
    case = packet()
    case["matrix"][0]["dimensions"]["object"] = {"relation": "unknown", "reason": "No proof", "refs": []}
    case["matrix"][1]["dimensions"]["evaluation"] = {"relation": "unknown", "reason": "No proof", "refs": []}
    result = assess(case, ROOT / "examples")
    assert result["main_result"]["claims"][0]["decision"] == "partially_overlaps"


def test_forged_excerpt_rejected():
    case = packet()
    case["sources"][0]["evidence"][0]["quote"] += " invented"
    with pytest.raises(ValueError, match="missing from local source"):
        assess(case, ROOT / "examples")


def test_citation_must_belong_to_work():
    case = packet()
    case["matrix"][0]["dimensions"]["object"]["refs"] = ["RED/E1"]
    with pytest.raises(ValueError, match="must cite evidence from that source"):
        assess(case, ROOT / "examples")


def test_inaccessible_source_cannot_support_decision():
    case = packet()
    case["sources"][0]["access"] = "metadata_only"
    with pytest.raises(ValueError, match="included before verification"):
        assess(case, ROOT / "examples")


def test_verified_feasibility_needs_evidence():
    case = packet()
    case["feasibility"][1]["state"] = "verified"
    with pytest.raises(ValueError, match="F2 needs evidence"):
        assess(case, ROOT / "examples")


def test_conflict_requires_independent_work():
    case = packet()
    case["uncertainty"]["conflicts"] = [{"statement": "Same basis", "refs": ["RED/E1", "RED/E2"]}]
    with pytest.raises(ValueError, match="two independent works"):
        assess(case, ROOT / "examples")


def test_missing_case_has_usable_output():
    case = packet()
    case.update(status="missing_material", sources=[], claims=[], matrix=[], feasibility=[], change_records=[])
    case["uncertainty"] = {"conflicts": [], "biases": [], "gaps": [],
                           "unknowns": [{"statement": "Missing inputs", "refs": []}]}
    result = assess(case)
    assert result["status"] == "missing_material"
    assert not result["sources"]


def test_cli_uses_packet_and_writes_outputs(tmp_path):
    file = tmp_path / "packet.json"
    file.write_text(json.dumps(packet()), encoding="utf-8")
    output = tmp_path / "outputs"
    proc = subprocess.run([sys.executable, "-B", str(ROOT / "skill" / "scripts" / "assemble.py"),
                           str(file), "--source-root", str(ROOT / "examples"), "--out", str(output)],
                          check=True, capture_output=True, text=True)
    assert not proc.stderr
    assert json.loads((output / "assessment.json").read_text(encoding="utf-8"))["case_id"] == packet()["case_id"]
    assert (output / "assessment.md").is_file()


def test_pack_checks_limits_and_encoding(tmp_path):
    assert check(ROOT / "skill")[0] == []
    (tmp_path / "bad.txt").write_bytes(b"\xff")
    (tmp_path / "big.txt").write_bytes(b"a" * 500_001)
    errors, files, _ = check(tmp_path)
    assert files == 2
    assert "bad.txt is not UTF-8" in errors
    assert "big.txt is larger than 500 KB" in errors
