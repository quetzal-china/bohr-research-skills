import json
import struct
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def _tiny_png(width: int = 8, height: int = 6) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def test_inspect_inputs_detects_image_svg_table_and_crosscheck(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "fig1.png").write_bytes(_tiny_png(12, 9))
    (inp / "plot.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><line x1="0" y1="0" x2="100" y2="0"/><text>10.0</text><text>mV</text></svg>',
        encoding="utf-8",
    )
    (inp / "data.csv").write_text("x,y,unit\n1,2.5,mV\n2,NA,mV\n", encoding="utf-8")
    (inp / "task.md").write_text("Analyze Fig. 1, Fig. 2, and Fig. 3. Reported 9.99 mV in prose.", encoding="utf-8")
    (inp / "case.json").write_text(
        json.dumps({"case_id": "fig-demo", "output_contract": {"status": {"type": "string"}, "data": {"type": "array"}}}),
        encoding="utf-8",
    )
    out = tmp_path / "inv.json"
    proc = subprocess.run([sys.executable, str(SCRIPTS / "inspect_inputs.py"), str(inp), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    inv = json.loads(out.read_text(encoding="utf-8"))
    assert inv["summary"]["image_count"] == 1
    assert inv["summary"]["svg_count"] == 1
    assert inv["summary"]["table_count"] == 1
    assert inv["case"]["case_id"] == "fig-demo"
    assert "9.99" in inv["cross_check"]["text_decimals_not_in_tables"]
    svg_entry = next(f for f in inv["files"] if f["path"] == "plot.svg")
    assert "10.0" in svg_entry["numeric_tick_candidates"]
    assert any("caption_exceeds_images" in w for w in inv["warnings"])


def test_audit_output_pass_and_fault_injection(tmp_path):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "fig1.png").write_bytes(_tiny_png())
    case = tmp_path / "case.json"
    case.write_text(
        json.dumps({
            "case_id": "fig-01",
            "output_contract": {
                "type": "object",
                "required": ["status", "data"],
                "properties": {
                    "status": {"type": "string", "enum": ["ok", "partial", "insufficient_evidence"]},
                    "data": {"type": "array"},
                },
            },
        }),
        encoding="utf-8",
    )
    good = tmp_path / "good.json"
    good.write_text(
        json.dumps({
            "case_id": "fig-01",
            "status": "partial",
            "data": [{"value": 1.2, "unit": "mV", "locator": "fig1.png pixel (10,20)"}],
            "uncertainty": "±0.1 mV pixel estimate",
        }),
        encoding="utf-8",
    )
    ok = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(good), "--materials", str(inp)], capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout

    # Contract errors -> exit 1
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"case_id": "wrong", "status": "done", "data": [{"note": "TODO fill"}]}), encoding="utf-8")
    r1 = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(bad)], capture_output=True, text=True)
    assert r1.returncode == 1
    assert len(json.loads(r1.stdout)["errors"]) >= 3

    nan_file = tmp_path / "nan.json"
    nan_file.write_text('{"case_id":"fig-01","status":"partial","data":[NaN]}', encoding="utf-8")
    r2 = subprocess.run([sys.executable, str(SCRIPTS / "audit_output.py"), "--case", str(case), "--output", str(nan_file)], capture_output=True, text=True)
    assert r2.returncode == 1
