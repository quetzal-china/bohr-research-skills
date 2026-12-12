from pathlib import Path
import json
import os
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill" / "scripts"))
from organize import organize, rollback


@pytest.fixture
def paths(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    return source, tmp_path / "out", tmp_path / "metadata.json"


def record(**fields):
    return {**fields, "evidence": {field: "workorder.csv#23" for field in fields}}


def test_shared_doi_keeps_distinct_versions(paths):
    source, output, metadata = paths
    (source / "preprint.txt").write_text("preprint", encoding="utf-8")
    (source / "Paper.txt").write_text("published", encoding="utf-8")
    (source / "supplement.txt").write_text("supplement", encoding="utf-8")
    metadata.write_text(json.dumps({
        "preprint.txt": record(doi="DOI:10.99999/FAKE-TEST", kind="preprint"),
        "Paper.txt": record(doi="https://doi.org/10.99999/fake-test", kind="paper", preferred=True),
        "supplement.txt": record(doi="10.99999/fake-test", kind="supplement"),
    }), encoding="utf-8")
    report = organize(source, output, metadata, apply=True)
    items = report["files"]
    assert report["counts"] == {"copied": 3}
    assert all(row["exact_duplicate_of"] is None for row in items)
    assert all(row["preferred_source"] == "Paper.txt" for row in items)
    assert all(row["relationships"][0]["basis"] == "doi:10.99999/fake-test" for row in items)


def test_name_collision_gets_separate_stable_paths(paths):
    source, output, metadata = paths
    for folder in ("a", "b"):
        (source / folder).mkdir()
        (source / folder / "报告.txt").write_text(folder, encoding="utf-8")
    plan = organize(source, output)
    apply = organize(source, output, apply=True)
    destinations = [row["destination_path"] for row in apply["files"]]
    assert destinations == [row["destination_path"] for row in plan["files"]]
    assert len(set(destinations)) == 2
    assert {row.get("error") for row in apply["files"]} == {None}
    assert {(output / path).read_text(encoding="utf-8") for path in destinations} == {"a", "b"}


def test_unproven_fields_and_pdf_signature_are_visible(paths):
    source, output, metadata = paths
    (source / "scan.pdf").write_bytes(b"corrupt file")
    metadata.write_text(json.dumps({"scan.pdf": {
        "year": 2024, "doi": "invalid", "evidence": {"doi": "record.txt#DOI"},
    }}), encoding="utf-8")
    row = organize(source, output, metadata)["files"][0]
    assert row["metadata"] == {}
    assert {"missing_evidence:year", "invalid_doi", "invalid_pdf_signature"} <= set(row["uncertainty"])
    assert "year" in row["missing"]


def test_recovery_preserves_modified_and_preexisting_outputs(paths):
    source, output, _ = paths
    (source / "changed.txt").write_text("source", encoding="utf-8")
    (source / "existing.txt").write_text("already present", encoding="utf-8")
    (source / "managed.txt").write_text("managed", encoding="utf-8")
    plan = organize(source, output)
    targets = {row["source_path"]: output / row["destination_path"] for row in plan["files"]}
    existing = targets["existing.txt"]
    existing.parent.mkdir(parents=True)
    existing.write_text("already present", encoding="utf-8")
    assert organize(source, output, apply=True)["counts"] == {"copied": 2, "already_present": 1}
    targets["changed.txt"].write_text("external edits", encoding="utf-8")
    states = {item["source_path"]: item["status"] for item in rollback(output)}
    assert states == {"changed.txt": "preserved_changed", "managed.txt": "removed"}
    assert existing.read_text(encoding="utf-8") == "already present"
    assert targets["changed.txt"].read_text(encoding="utf-8") == "external edits"
    assert not targets["managed.txt"].exists()
    assert len(list(source.iterdir())) == 3


def test_existing_conflicting_target_fails_without_clobber(paths):
    source, output, _ = paths
    (source / "clash.txt").write_text("source", encoding="utf-8")
    row = organize(source, output)["files"][0]
    target = output / row["destination_path"]
    target.parent.mkdir(parents=True)
    target.write_text("outside contents", encoding="utf-8")
    report = organize(source, output, apply=True)
    assert report["status"] == "partial"
    assert report["counts"] == {"copy_failed": 1}
    assert target.read_text(encoding="utf-8") == "outside contents"


def test_symlink_is_reported_and_not_copied(paths):
    source, output, _ = paths
    outside = source.parent / "elsewhere"
    outside.write_text("outside", encoding="utf-8")
    try:
        os.symlink(outside, source / "link")
    except OSError:
        pytest.skip("Platform does not allow symlink creation")
    result = organize(source, output, apply=True)
    assert result["counts"] == {"skipped_link": 1}
    assert not (output / "library").exists()


def test_output_cannot_contaminate_input(paths):
    source, _, _ = paths
    with pytest.raises(ValueError, match="disjoint"):
        organize(source, source / "output", apply=True)
