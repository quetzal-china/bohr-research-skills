from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
from disputes import reconcile


def test_dissent_is_retained_after_new_source():
    original = json.loads((ROOT / "examples/evidence.json").read_text(encoding="utf8"))[-1]
    before, after, doc = reconcile(original)
    assert len(doc["units"]) == 8
    assert len(original["document"]["units"]) == 7
    assert before["rows"][2]["decision"] is None
    assert after["rows"][2]["reviews"][1]["status"] == "unknown"
    assert after["rows"][5]["flags"] == ["disagreement"]
    assert after["partial"]

