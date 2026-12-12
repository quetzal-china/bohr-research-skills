"""Regression checks for evidence anchor readback and version handling."""
import hashlib
from pathlib import Path
import sys

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill" / "scripts"))
from resolve_anchors import audit


def ref(file, quote):
    return {"file": file, "quote": quote, "location": "Table 1"}


def test_resolves_whitespace_and_records_snapshot(tmp_path):
    raw = b"median\r\ntravel time 5 s"
    (tmp_path / "paper.txt").write_bytes(raw)
    (tmp_path / "source.txt").write_text("reported median travel time 5 s", encoding="utf-8")
    result, = audit([{
        "id": "T1", "claim": [ref("paper.txt", "median travel time 5 s")],
        "source": [ref("source.txt", "median travel time 5 s")],
    }], tmp_path)
    assert result["anchor_status"] == "resolved"
    assert result["anchors"][0]["snapshot_sha256"] == hashlib.sha256(raw).hexdigest()
    assert result["anchors"][1]["normalized_offsets"] == [9]


def test_repeat_and_stale_quote_are_distinct(tmp_path):
    (tmp_path / "paper.txt").write_text("5 s 5 s", encoding="utf-8")
    result, = audit([{
        "id": "T1", "claim": [ref("paper.txt", "5 s")],
        "source": [ref("paper.txt", "10 s")],
    }], tmp_path)
    assert result["anchor_status"] == "review"
    assert [item["state"] for item in result["anchors"]] == ["ambiguous", "absent"]


def test_unavailable_and_missing_source_can_coexist(tmp_path):
    result, = audit([{"id": "T1", "claim": [ref("missing.txt", "a")]}], tmp_path)
    assert result["missing_roles"] == ["source"]
    assert result["anchors"][0]["state"] == "unavailable"


def test_path_escape_is_not_read(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (tmp_path / "outside.txt").write_text("outside", encoding="utf-8")
    result, = audit([{"id": "T1", "source": [ref("../outside.txt", "outside")]}], root)
    assert result["anchors"][0]["state"] == "unavailable"


def test_duplicate_issue_ids_fail(tmp_path):
    with pytest.raises(ValueError, match="repeated"):
        audit([{"id": "T1"}, {"id": "T1"}], tmp_path)
