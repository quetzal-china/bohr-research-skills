import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "skill" / "scripts" / "audit_output.py"


def _run_audit(case_p: Path, out_p: Path, tex_dir: Path, log_p: Path | None = None) -> tuple[int, dict]:
    cmd = [sys.executable, str(AUDIT), "--case", str(case_p), "--output", str(out_p), "--tex-dir", str(tex_dir)]
    if log_p is not None:
        cmd.extend(["--log", str(log_p)])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode, json.loads(proc.stdout)


def test_r4_detects_bare_percent_unescaped_specials_package_conflicts_and_missing_graphics_warn_only(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "lx-r4", "output_contract": {"status": {"type": "string"}}}), encoding="utf-8")
    res = tmp_path / "result.json"
    res.write_text(json.dumps({"case_id": "lx-r4", "status": "ok"}), encoding="utf-8")

    tdir = tmp_path / "tex"
    (tdir / "figs").mkdir(parents=True)
    (tdir / "figs" / "ok_plot.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (tdir / "main.tex").write_text(
        "\\documentclass{article}\n"
        "\\usepackage[utf8]{inputenc}\n"
        "\\usepackage{xeCJK}\n"
        "\\usepackage[dvipsnames]{xcolor}\n"
        "\\usepackage[table]{xcolor}\n"
        "\\usepackage{cleveref}\n"
        "\\usepackage{hyperref}\n"
        "\\graphicspath{{figs/}}\n"
        "\\begin{document}\n"
        "Accuracy improved by 15.2% relative to baseline.\n"
        "Model metric_score & control_group were compared.\n"
        "\\includegraphics{ok_plot}\n"
        "\\includegraphics{figs/missing_fig}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    log_p = tmp_path / "main.log"
    log_p.write_text(
        "This is XeTeX, Version 3.14159265\n"
        "Underfull \\hbox (badness 10000) in paragraph at lines 10--12\n"
        "Output written on main.pdf (2 pages, 20480 bytes).\n",
        encoding="utf-8",
    )

    rc, rep = _run_audit(case, res, tdir, log_p)
    assert rc == 0, rep
    assert rep["metrics"]["special_char_warnings"] >= 3
    assert rep["metrics"]["package_conflict_warnings"] == 3
    assert rep["metrics"]["missing_graphics_assets"] == 1
    assert rep["metrics"]["severe_underfull_boxes"] == 1
    assert rep["metrics"]["output_written_detected"] is True
    assert any("bare_percent_hazard" in w for w in rep["warnings"])
    assert any("unescaped_special_chars" in w for w in rep["warnings"])
    assert any("package_conflict" in w for w in rep["warnings"])
    assert any("package_load_order" in w for w in rep["warnings"])
    assert any("package_option_clash" in w for w in rep["warnings"])
    assert any("missing_graphics_asset" in w and "missing_fig" in w for w in rep["warnings"])
    assert any("severe_underfull_boxes" in w for w in rep["warnings"])
