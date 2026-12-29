import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_inspect_inputs_detects_cjk_refs_and_dup_labels(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "main.tex").write_text(
        r"\documentclass{article}\usepackage{xeCJK}\begin{document}\label{a}\label{a}\ref{missing}\cite{no_key}\end{document}",
        encoding="utf-8",
    )
    (inp / "refs.bib").write_text("@article{real_key, title={Real}}\n", encoding="utf-8")
    out = tmp_path / "inv.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert inv["summary"]["recommended_engine"] == "xelatex"
    assert any("duplicate_labels" in w for w in inv["warnings"])
    assert any("undefined_refs" in w for w in inv["warnings"])
    assert any("missing_bib_keys" in w for w in inv["warnings"])


def test_audit_output_checks_tex_log_and_comments(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "lx-1", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(json.dumps({"case_id": "lx-1", "status": "ok"}), encoding="utf-8")

    good_dir = tmp_path / "good_tex"
    good_dir.mkdir()
    (good_dir / "main.tex").write_text(
        "% TODO ignored in comment\n\\label{eq:1}\\ref{eq:1}\\cite{k1}\n",
        encoding="utf-8",
    )
    (good_dir / "refs.bib").write_text("@article{k1, title={Ok}}\n", encoding="utf-8")
    good_log = tmp_path / "good.log"
    good_log.write_text("Output written on main.pdf (1 page, 12345 bytes).\n", encoding="utf-8")
    ok = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--tex-dir", str(good_dir), "--log", str(good_log)],
        capture_output=True,
        text=True,
    )
    assert ok.returncode == 0, ok.stdout

    bad_dir = tmp_path / "bad_tex"
    bad_dir.mkdir()
    (bad_dir / "main.tex").write_text("\\ref{ghost} \\cite{fake} TODO\n", encoding="utf-8")
    (bad_dir / "refs.bib").write_text("@article{k1, title={Ok}}\n", encoding="utf-8")
    bad_log = tmp_path / "bad.log"
    bad_log.write_text(
        "! Undefined control sequence.\nLaTeX Warning: Reference `ghost' on page 1 undefined\n"
        "Overfull \\hbox (12.3pt too wide)\nLaTeX Warning: Rerun to get cross-references right.\n",
        encoding="utf-8",
    )
    r = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--tex-dir", str(bad_dir), "--log", str(bad_log)],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 1
    rep = json.loads(r.stdout)
    assert any("undefined \\ref" in e for e in rep["errors"])
    assert any("undefined \\cite" in e for e in rep["errors"])
    assert any("fatal LaTeX log" in e for e in rep["errors"])
    assert any("overfull_boxes" in w for w in rep["warnings"])
    assert any("log_requests_rerun" in w for w in rep["warnings"])


def test_r3_math_env_balance_and_cjk_engine_mismatch(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "lx-r3", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(json.dumps({"case_id": "lx-r3", "status": "ok"}), encoding="utf-8")
    tdir = tmp_path / "tex"
    tdir.mkdir()
    (tdir / "main.tex").write_text(
        "\\documentclass{article}\n\\usepackage{xeCJK}\n\\begin{document}\n"
        "中文内容 $x + y\n\\begin{equation}\nE=mc^2\n\\end{align}\n\\end{document}\n",
        encoding="utf-8",
    )
    log_p = tmp_path / "main.log"
    log_p.write_text("This is pdfTeX, Version 3.14159265\nOutput written on main.pdf (1 page).\n", encoding="utf-8")

    r = subprocess.run(
        [sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(res), "--tex-dir", str(tdir), "--log", str(log_p)],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert rep["metrics"]["recommended_engine"] == "xelatex"
    assert rep["metrics"]["used_engine"] == "pdflatex"
    assert rep["metrics"]["math_env_issues"] >= 2
    assert any("engine_mismatch" in w for w in rep["warnings"])
    assert any("mismatched environment" in w for w in rep["warnings"])
    assert any("unescaped $" in w for w in rep["warnings"])
