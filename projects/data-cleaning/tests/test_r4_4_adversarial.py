"""Round-4 adversarial edge-case tests for data-cleaning/skill/scripts/diff_clean.py."""
from __future__ import annotations

import json
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import diff_clean as dc  # noqa: E402


def test_r4_mixed_locale_sentinel_excel_units_and_whitespace_keys(tmp_path: Path) -> None:
    raw = tmp_path / "raw.csv"
    raw.write_text(
        "id,sample_date,conc,note\n"
        'S1,2023-01-01,"1.234,5",ok\n'
        "S1 ,44927,-999,bad\n"
        "s2,2023-01-03,12.5 mg/L,unit\n"
        "S2,2023-01-04,NA,miss\n"
        "S3,2023-01-05,0,zero\n",
        encoding="utf-8",
    )
    clean = tmp_path / "clean.csv"
    clean.write_text(
        "id,sample_date,conc,note\n"
        "S1,2023-01-01,1234.5,ok\n"
        "S2,2023-01-03,12.5,unit\n"
        "S3,2023-01-05,0,zero\n",
        encoding="utf-8",
    )
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text(
        "\n".join(json.dumps(x) for x in [
            {"disposition": "kept"},
            {"disposition": "quarantined"},
            {"disposition": "kept"},
            {"disposition": "excluded"},
            {"disposition": "kept"},
        ]) + "\n",
        encoding="utf-8",
    )

    rep = dc.diff_clean(raw, clean, key_cols=["id"], ledger_path=ledger)
    pk = rep["raw"]["primary_key"]
    assert pk["whitespace_key_collisions"] == 1
    assert pk["case_key_collisions"] == 1
    assert rep["raw"]["column_profiles"]["sample_date"]["excel_serial_dates"]["samples"][0]["iso_1900_epoch"] == "2023-01-01"
    assert rep["raw"]["column_profiles"]["sample_date"]["mixed_date_formats"] is True
    assert rep["raw"]["column_profiles"]["conc"]["sentinel_suspects"] == {"-999": 1}
    assert rep["raw"]["column_profiles"]["conc"]["mixed_decimal_conventions"]["eu_comma_decimal"] == 1
    assert rep["raw"]["column_profiles"]["conc"]["embedded_units"] == {"mg/L": 1}
    rec = rep["reconciliation"]["row_conservation_ledger"]
    assert rec["raw_rows"] == 5 and rec["clean_rows"] == 3 and rec["sum_dispositions"] == 5 and rec["balanced"] is True
    assert any("excel serial" in a.lower() for a in rep["alerts"])
    assert any("sentinel" in a.lower() for a in rep["alerts"])
    assert any("whitespace" in a.lower() for a in rep["alerts"])
