"""Round-4 adversarial hardening tests for figure-evidence."""
from __future__ import annotations

from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import inspect_inputs as insp  # noqa: E402


def test_r4_dual_y_log_axis_unlabeled_errbar_and_ocr_swap(tmp_path: Path):
    (tmp_path / "caption.md").write_text(
        "Figure 1a (panel A) shows conductivity on the left y-axis (mS/cm) and resistance on the right y-axis (log10 scale).\n"
        "Reported value is 12.4 ± 0.8 (no error bar type given) and OCR suspect 1O.5.\n",
        encoding="utf-8",
    )
    (tmp_path / "plot.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200">'
        '<text>1</text><text>10</text><text>100</text><text>1000</text><text>Right axis (mV)</text></svg>',
        encoding="utf-8",
    )
    rep = insp.inspect_dir(tmp_path)
    joined = "\n".join(rep["warnings"])
    assert "dual_y_axis_detected" in joined
    assert "log_axis_detected" in joined
    assert "unlabeled_error_bar_type" in joined
    assert "ocr_digit_swap_suspects" in joined
    svg_entry = next(f for f in rep["files"] if f["path"] == "plot.svg")
    assert svg_entry["log_axis_cues"] is True and svg_entry["dual_y_cues"] is True
