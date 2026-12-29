from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill"))
from review import anchor, review


@pytest.fixture
def case():
    return json.loads((ROOT / "skill/sample.json").read_text(encoding="utf8"))


def test_visible_limit_with_unknown(case):
    result = review(case)
    assert result["grade"] == "direct_limitation" and result["partial"]
    assert result["critical_limits"] == ["selection", "dispersion"]
    assert result["rows"][0]["reviews"][0]["anchors"][0]["normalized_span"] == [10, 35]


@pytest.mark.parametrize(("category", "value"), [("version", "2"), ("doc", "different"),
                                                   ("locator", "Missing page"), ("quote", "best of 4 runs")])
def test_missing_or_misbound_evidence(case, category, value):
    case["votes"][0]["anchors"][0][category] = value
    result = review(case)
    assert result["grade"] == "undetermined"
    assert result["rows"][0]["reviews"][0]["issues"]


def test_no_reason(case):
    case["votes"][0]["why"] = " "
    assert review(case)["rows"][0]["status"] == "unknown"


def test_missing_check(case):
    case["votes"].clear()
    result = review(case)
    assert result["grade"] == "undetermined"
    assert all(r["flags"] == ["not_reviewed"] for r in result["rows"])


def test_scope_and_ambiguity(case):
    doc = case["document"]
    claim = case["votes"][0]["anchors"][0]
    doc["units"]["Methods/2"] *= 2
    assert anchor(doc, claim)["issue"] == "ambiguous"


@pytest.mark.parametrize("text", ["71.12", "171.1", "−71.1", "− 71.1", "1,071.1", "1, 71.1"])
def test_signed_values_are_not_substrings(case, text):
    doc = case["document"]
    doc["units"]["Methods/2"] = text
    claim = dict(case["votes"][0]["anchors"][0], quote="71.1")
    assert anchor(doc, claim)["issue"] == "unlocated"


def test_disagreement_resolution_keeps_both_records(case):
    second = deepcopy(case["votes"][0])
    second.update(reviewer="check2", status="possible", why="illustrative dissent")
    case["votes"].append(second)
    blocked = review(case)
    assert blocked["rows"][0]["flags"] == ["disagreement"]
    assert blocked["grade"] == "undetermined"
    case["decisions"] = [dict(check="selection", select="demo", by="example", reason="selection explicit")]
    resolved = review(case)
    assert resolved["rows"][0]["flags"] == ["disagreement", "adjudicated"]
    assert resolved["rows"][0]["reviews"] == blocked["rows"][0]["reviews"]
    assert resolved["input_sha256"] != blocked["input_sha256"]
    assert resolved["grade"] == "direct_limitation"


def test_unknown_cannot_be_promoted_by_adjudication(case):
    case["votes"].append(dict(case["votes"][0], reviewer="check2", anchors=[]))
    case["decisions"] = [dict(check="selection", select="check2", by="example", reason="test")]
    assert review(case)["grade"] == "undetermined"


def test_repeated_vote_is_not_another_reader(case):
    case["votes"].append(case["votes"][0])
    with pytest.raises(ValueError):
        review(case)


def test_out_of_scope_does_not_imply_support(case):
    for v in case["votes"]:
        v.update(status="na", why="demonstration")
    assert review(case)["grade"] == "undetermined"


def test_optional_missing_and_conditional(case):
    case["votes"][0]["status"] = "possible"
    case["checks"][1]["critical"] = False
    assert review(case)["grade"] == "conditional"
    case["votes"][0]["status"] = "supported"
    result = review(case)
    assert result["grade"] == "supported_within_scope" and result["partial"]


def test_same_input_same_snapshot(case):
    assert review(case) == review(deepcopy(case))


def test_cli_no_overwrite(tmp_path):
    dst = tmp_path / "result.json"
    cmd = [sys.executable, ROOT/"skill/review.py", ROOT/"skill/sample.json", dst]
    subprocess.run(cmd, check=True)
    saved = dst.read_bytes()
    assert json.loads(saved)["grade"] == "direct_limitation"
    assert subprocess.run(cmd).returncode
    assert saved == dst.read_bytes()


def test_evidence_ablation():
    data = json.loads((ROOT/"examples/evidence.json").read_text(encoding="utf8"))
    expanded = [review(c) for c in data]
    for c in data:
        c["document"]["units"] = {k: v for k, v in c["document"]["units"].items() if k.startswith("p1/")}
    reduced = [review(c) for c in data]
    assert [r["protocol_sha256"] for r in expanded] == [r["protocol_sha256"] for r in reduced]
    assert sum(r["status"] == "unknown" for report in expanded for r in report["rows"]) == 3
    assert sum(r["status"] == "unknown" for report in reduced for r in report["rows"]) == 17

