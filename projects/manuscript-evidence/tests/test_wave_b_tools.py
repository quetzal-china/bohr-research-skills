import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def _tiny_docx(path: Path) -> None:
    doc_xml = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>Mean 42.1 ppb, DOI 10.1000/xyz123, n = 10.</w:t></w:r></w:p>"
        "<w:ins><w:r><w:t>Revised</w:t></w:r></w:ins></w:body></w:document>"
    )
    com_xml = (
        '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:comment w:id="1"><w:p><w:r><w:t>Verify unit</w:t></w:r></w:p></w:comment></w:comments>'
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)
        zf.writestr("word/comments.xml", com_xml)


def test_inspect_inputs_reads_docx_comments_and_dois(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    _tiny_docx(inp / "draft.docx")
    (inp / "table.csv").write_text("group,val\nA,42.1\n", encoding="utf-8")
    (inp / "case.json").write_text(
        json.dumps({"case_id": "ms-demo", "output_contract": {"status": {"type": "string"}, "manuscript": {"type": "string"}}}),
        encoding="utf-8",
    )
    out = tmp_path / "inv.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert inv["summary"]["docx_count"] == 1
    assert "10.1000/xyz123" in inv["summary"]["unique_dois"]
    assert any("docx_review_markup" in w for w in inv["warnings"])


def test_crosscheck_claims_flags_unmatched_stats_and_internal_n(tmp_path):
    src = tmp_path / "sources"
    src.mkdir()
    (src / "data.md").write_text("Group A (n = 10): 42.1 ppb, p = 0.03, Fig. 1, DOI 10.1000/real.", encoding="utf-8")
    draft = tmp_path / "draft.md"
    draft.write_text(
        "Abstract: Group A (n = 10) reached 42.1 ppb (p = 0.03, Fig. 1).\n"
        "Results: Actually n = 12 reached 99.9 ppb (p = 0.001, Table 4, 10.9999/fake).\n",
        encoding="utf-8",
    )
    out = tmp_path / "cc.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "crosscheck_claims.py"), "--draft", str(draft), "--sources", str(src), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert "99.9ppb" in rep["unmatched_in_sources"]["numeric_units"]
    assert "p=0.001" in rep["unmatched_in_sources"]["p_values"]
    assert "10.9999/fake" in rep["unmatched_in_sources"]["dois"]
    assert rep["internal_multiple_sample_sizes"]["n"] == ["10", "12"]
    assert any(f["line"] == 2 for f in rep["draft_line_flags"])


def test_audit_output_warn_first_vs_placeholder_hard_fail(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "source.md").write_text("Observed 42.1 ppb in group A (10.1000/real-doi).", encoding="utf-8")
    case = tmp_path / "case.json"
    case.write_text(
        json.dumps({"case_id": "ms-01", "output_contract": {"status": {"type": "string"}, "summary": {"type": "string"}}}),
        encoding="utf-8",
    )
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"case_id": "ms-01", "status": "ok", "summary": "Grounded in source.md"}), encoding="utf-8")

    # Domain warning (DOI not in text) -> MUST exit 0 with warnings!
    warn_draft = tmp_path / "warn_draft.md"
    warn_draft.write_text("See 10.9999/other-ref.\n", encoding="utf-8")
    rw = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(good), "--materials", str(inp), "--draft", str(warn_draft)],
        capture_output=True,
        text=True,
    )
    assert rw.returncode == 0, rw.stdout
    assert any("DOI" in w for w in json.loads(rw.stdout)["warnings"])

    # Literal placeholder -> MUST exit 1!
    bad_draft = tmp_path / "bad_draft.md"
    bad_draft.write_text("Insert figure TBD.\n", encoding="utf-8")
    rb = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(good), "--materials", str(inp), "--draft", str(bad_draft)],
        capture_output=True,
        text=True,
    )
    assert rb.returncode == 1
    assert any("placeholder" in e for e in json.loads(rb.stdout)["errors"])
