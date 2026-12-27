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


def test_audit_output_catches_fabricated_doi_and_placeholders(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "source.md").write_text("Observed 42.1 ppb in group A (10.1000/real-doi).", encoding="utf-8")
    case = tmp_path / "case.json"
    case.write_text(
        json.dumps({"case_id": "ms-01", "output_contract": {"status": {"type": "string"}, "summary": {"type": "string"}}}),
        encoding="utf-8",
    )
    draft = tmp_path / "draft.md"
    draft.write_text("Group A measured 42.1 ppb (10.1000/real-doi).\n", encoding="utf-8")
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"case_id": "ms-01", "status": "ok", "summary": "Grounded in source.md"}), encoding="utf-8")
    ok = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(good), "--materials", str(inp), "--draft", str(draft)],
        capture_output=True,
        text=True,
    )
    assert ok.returncode == 0, ok.stdout

    # Fault: fabricated DOI + placeholder
    bad_draft = tmp_path / "bad_draft.md"
    bad_draft.write_text("See 10.9999/fake-paper TBD.\n", encoding="utf-8")
    bad = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(good), "--materials", str(inp), "--draft", str(bad_draft)],
        capture_output=True,
        text=True,
    )
    assert bad.returncode == 1
    rep = json.loads(bad.stdout)
    assert any("DOI" in e for e in rep["errors"])
    assert any("placeholder" in e for e in rep["errors"])
