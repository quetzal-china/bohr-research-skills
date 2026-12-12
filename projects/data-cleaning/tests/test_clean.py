import csv
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1] / "skill"
sys.path.insert(0, str(SKILL))

from clean import clean, run


RULES = json.loads((SKILL / "example-rules.json").read_text(encoding="utf-8"))


def example(rows):
    header = "station,day,nitrate,unit\n"
    return clean((header + rows).encode(), RULES)


def test_example_replays_and_totals_match(tmp_path):
    source = SKILL / "example.csv"
    rules = SKILL / "example-rules.json"
    left = tmp_path / "left"
    right = tmp_path / "right"
    quality = run(source, rules, left)
    assert run(source, rules, right) == quality
    for name in ("clean.csv", "ledger.jsonl", "quality.json", "measurements.csv"):
        assert (left / name).read_bytes() == (right / name).read_bytes()
    assert quality["input_rows"] == 10
    assert quality["output_rows"] == 6
    assert quality["field_diagnostics"]["nitrate"] == {
        "censored": 1, "missing": 1, "outside_range": 1, "unknown_unit": 1, "not_detected": 1,
    }
    assert quality["output_blank_counts"]["nitrate"] == 3
    with pytest.raises(ValueError, match="fresh directory"):
        run(source, rules, left)


def test_censored_and_missing_values_never_alias():
    _, rows, ledger, report = example(
        "a,2026-01-01,<50,µg/L\n"
        "a,2026-01-01,<0.05,mg/L\n"
        "b,2026-01-01,<50,µg/L\n"
        "b,2026-01-01,ND,mg/L\n"
        "c,2026-01-01,<50,µg/L\n"
        "c,2026-01-01,<51,µg/L\n"
    )
    assert len(rows) == 1
    assert ledger[1]["disposition"] == "duplicate"
    assert ledger[0]["fields"]["nitrate"]["limit"] == "0.05"
    assert report["conflict_groups"] == 2


def test_decimal_and_zero_are_not_rounded_or_imputed():
    _, rows, _, _ = example(
        "a,2026-01-01,9007199254740993.1234567890123456789,µg/L\n"
        "b,2026-01-01,-0.000,mg/L\n"
        "c,2026-01-01,NM,mg/L\n"
    )
    assert [row["nitrate"] for row in rows] == ["9007199254740.9931234567890123456789", "0", ""]


def test_invalid_row_does_not_hide_known_key_conflict():
    _, rows, ledger, report = example(
        "a,2026-01-01,1,mg/L\n"
        "a,2026-01-01,1,unknown\n"
        ",2026-01-01,1,mg/L\n"
    )
    assert rows == []
    assert report["dispositions"] == {"key_conflict": 1, "invalid": 1, "missing_key": 1}
    assert ledger[0]["related_lines"] == [2, 3]


def test_multiline_offsets_and_non_ascii_headers():
    raw = '编号,备注\r\nA,"first\r\nsecond"\r\nB,third\r\n'.encode("utf-8-sig")
    columns, _, ledger, _ = clean(raw, {"keys": ["编号"], "fields": {}})
    assert columns == ["编号", "备注"]
    assert [(entry["line_end"], entry["raw"]["备注"]) for entry in ledger] == [(3, "first\r\nsecond"), (4, "third")]


@pytest.mark.parametrize("raw", [b"id,id\na,b\n", b"id\n", b"id,value\na\n", b"id\n\xff\n"])
def test_malformed_input_leaves_no_artifacts(raw, tmp_path):
    source = tmp_path / "bad.csv"
    rules = tmp_path / "rules.json"
    output = tmp_path / "result"
    source.write_bytes(raw)
    rules.write_text('{"keys": ["id"], "fields": {}}', encoding="utf-8")
    with pytest.raises((ValueError, csv.Error)):
        run(source, rules, output)
    assert not output.exists()


def test_datetimes_keep_local_semantics_and_normalize_offset():
    raw = b'id,local,offset\na,2026-05-01T11:00,2026-05-01T11:00+0800\n'
    config = {"keys": ["id"], "fields": {
        "local": {"type": "datetime", "format": "%Y-%m-%dT%H:%M"},
        "offset": {"type": "datetime", "format": "%Y-%m-%dT%H:%M%z"},
    }}
    _, rows, _, _ = clean(raw, config)
    assert rows[0]["local"] == "2026-05-01T11:00:00"
    assert rows[0]["offset"] == "2026-05-01T03:00:00+00:00"


def test_output_parses_as_csv_without_changing_passthrough_columns():
    raw = b'id,note\na,"words, words"\n'
    _, rows, _, _ = clean(raw, {"keys": ["id"], "fields": {}})
    assert rows == list(csv.DictReader(io.StringIO(raw.decode())))


def test_measurement_table_has_joinable_unambiguous_states(tmp_path):
    source = tmp_path / "meter.csv"
    source.write_text(
        'station,day,nitrate,unit,note\n'
        'a,2026-01-01,<50,µg/L,"first\ncontinued"\n'
        'a,2026-01-01,<0.05,mg/L,"first\ncontinued"\n'
        'b,2026-01-01,≤0.02,mg/L,second\n'
        'c,2026-01-01,>400,µg/L,third\n'
        'd,2026-01-01,0,mg/L,zero\n'
        'e,2026-01-01,NM,mg/L,no measurement\n'
        'f,2026-01-01,ND,mg/L,no detection\n'
        'g,2026-01-01,1,mg/L,conflict\n'
        'g,2026-01-01,2,mg/L,conflict\n'
        'h,2026-01-01,21,mg/L,outside\n',
        encoding="utf-8",
    )
    output = tmp_path / "result"
    subprocess.run(
        [sys.executable, "-B", str(SKILL / "clean.py"), str(source),
         str(SKILL / "example-rules.json"), str(output)],
        check=True,
        capture_output=True,
    )
    with (output / "clean.csv").open(encoding="utf-8", newline="") as handle:
        cleaned = list(csv.DictReader(handle))
    with (output / "measurements.csv").open(encoding="utf-8", newline="") as handle:
        measured = list(csv.DictReader(handle))
    assert len(cleaned) == len(measured) == 7
    joined = {
        cleaned[int(row["clean_row"]) - 1]["station"]: (
            row["source_line_end"], row["observation_type"], row["value"],
            row["operator"], row["limit"], row["unit"], row["flags"],
        )
        for row in measured
    }
    assert joined == {
        "a": ("3", "censored", "", "<", "0.05", "mg/L", "censored"),
        "b": ("6", "censored", "", "<=", "0.02", "mg/L", "censored"),
        "c": ("7", "censored", "", ">", "0.4", "mg/L", "censored"),
        "d": ("8", "measured", "0", "", "", "mg/L", ""),
        "e": ("9", "not_measured", "", "", "", "mg/L", "not_measured"),
        "f": ("10", "not_detected", "", "", "", "mg/L", "not_detected"),
        "h": ("13", "measured", "21", "", "", "mg/L", "outside_range"),
    }
