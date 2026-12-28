import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "skill" / "scripts" / "audit_output.py"


def test_r4_catches_dropped_neg_sign_decimal_truncation_acronym_drop_and_hedging_overclaim(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "tr-r4", "output_contract": {"status": {"type": "string"}, "segments": {"type": "array"}}}), encoding="utf-8")
    out = tmp_path / "out.json"
    out.write_text(
        json.dumps({
            "case_id": "tr-r4",
            "status": "ok",
            "glossary": [{"en": "CRISPR", "zh": "CRISPR"}],
            "review_queue": [],
            "segments": [{
                "id": "s1",
                "source": "CRISPR editing achieved ΔG = −12.5 kJ/mol with RMSE = 0.042, which may suggest a protective effect.",
                "zh": "基因编辑实现了 ΔG = 12.5 kJ/mol，误差为 0.04，证明存在保护作用。",
                "locator": "p.3",
            }],
        }),
        encoding="utf-8",
    )
    r = subprocess.run([sys.executable, str(AUDIT), "--case", str(case), "--output", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert rep["metrics"]["dropped_negative_signs"] == 1
    assert rep["metrics"]["decimal_precision_drifts"] == 1
    assert rep["metrics"]["dropped_acronyms"] >= 2
    assert rep["metrics"]["hedging_overclaims"] == 1
    assert any("dropped_negative_sign" in w for w in rep["warnings"])
    assert any("decimal_precision_drift" in w for w in rep["warnings"])
    assert any("dropped_acronym" in w for w in rep["warnings"])
    assert any("hedging_overclaim" in w for w in rep["warnings"])


def test_r4_clean_segment_has_zero_adversarial_warnings(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({"case_id": "tr-r4-clean", "output_contract": {"status": {"type": "string"}, "segments": {"type": "array"}}}), encoding="utf-8")
    out = tmp_path / "out.json"
    out.write_text(
        json.dumps({
            "case_id": "tr-r4-clean",
            "status": "ok",
            "glossary": [{"en": "CRISPR", "zh": "CRISPR"}],
            "review_queue": [],
            "segments": [{
                "id": "s1",
                "source": "CRISPR editing achieved ΔG = −12.5 kJ/mol with RMSE = 0.042, which may suggest a protective effect.",
                "zh": "CRISPR 编辑实现了 ΔG = -12.5 kJ/mol，RMSE = 0.042，可能提示存在保护作用。",
                "locator": "p.3",
            }],
        }),
        encoding="utf-8",
    )
    r = subprocess.run([sys.executable, str(AUDIT), "--case", str(case), "--output", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    rep = json.loads(r.stdout)
    assert rep["metrics"]["dropped_negative_signs"] == 0
    assert rep["metrics"]["decimal_precision_drifts"] == 0
    assert rep["metrics"]["dropped_acronyms"] == 0
    assert rep["metrics"]["hedging_overclaims"] == 0
    assert rep["warnings"] == []
