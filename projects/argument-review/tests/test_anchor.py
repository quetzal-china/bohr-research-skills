from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill/scripts"))
sys.path.insert(0, str(ROOT / "examples"))
from anchor import audit, locate
from demo import demo


def test_documented_example_and_no_overwrite(tmp_path):
    text = (ROOT / "skill/GUIDE.md").read_text(encoding="utf-8")
    paper = text.split("```text\n")[1].split("```")[0]
    plan = text.split("```json\n")[1].split("```")[0]
    (tmp_path / "paper.txt").write_text(paper, encoding="utf-8")
    (tmp_path / "plan.json").write_text(plan, encoding="utf-8")
    cmd = [sys.executable, str(ROOT / "skill/scripts/anchor.py"), "plan.json", "located.json"]
    subprocess.run(cmd, cwd=tmp_path, check=True)
    out = tmp_path / "located.json"
    data = out.read_bytes()
    row = json.loads(data)["checks"][0]
    assert row["all_located"] and row["status"] == "issue"
    assert [a["lines"][0] for a in row["anchors"]] == [3, 1, 2]
    assert subprocess.run(cmd, cwd=tmp_path).returncode != 0
    assert out.read_bytes() == data


def test_offset_on_mixed_unicode_text():
    text = "图1\n\f证据表明变化为−3.0\n  mm。"
    hit = locate(text, "变化为−3.0 mm")
    i, j = hit["chars"]
    assert hit["segment"] == 2 and hit["lines"] == [2, 3]
    assert text[i:j] == hit["verbatim"] == "变化为−3.0\n  mm"


@pytest.mark.parametrize("text", ["16.5", "6.52", "-6.5", "−6.5", ".6.5"])
def test_partial_numeric_matches(text):
    assert locate(text, "6.5")["state"] == "no_match"


@pytest.mark.parametrize("text", ["− 6.5 mm", "-\t6.5 mm", "1,506.5 mm", "1\u202f506.5 mm"])
def test_detached_sign_and_digit_groups(text):
    fragment = "506.5 mm" if "506" in text else "6.5 mm"
    assert locate(text, fragment)["state"] == "no_match"
    assert locate(text, text)["state"] == "located"


def test_repeated_anchor_needs_context():
    text = "if confirmed\nnot confirmed"
    assert locate(text, "confirmed")["state"] == "ambiguous"
    assert locate(text, "confirmed", 2)["before"].endswith("not ")
    assert locate(text, "confirmed", 3)["state"] == "no_match"


def test_pin_and_missing_anchor(tmp_path):
    path = tmp_path / "a"
    path.write_bytes(b"claim")
    spec = {"case_id": "e", "scope": "partial",
            "sources": {"a": {"file": "a", "sha256": sha256(b"claim").hexdigest()},
                        "b": {"file": "missing"}},
            "checks": [{"id": "C", "status": "issue",
                        "anchors": [{"source": "a", "quote": "claim"},
                                    {"source": "b", "quote": "missing"}]}]}
    row = audit(spec, tmp_path)["checks"][0]
    assert row["proposed"] == "issue" and row["status"] == "pending"
    assert [x["state"] for x in row["anchors"]] == ["located", "unreadable"]
    path.write_bytes(b"revised claim")
    assert audit(spec, tmp_path)["sources"]["a"]["state"] == "source_changed"


def test_opera(tmp_path):
    report = demo(tmp_path)
    assert len(report["checks"]) == 6 and len(report["needs_review"]) == 2
