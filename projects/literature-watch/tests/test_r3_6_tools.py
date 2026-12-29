import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skill" / "scripts"


def test_diff_watch_separates_new_backfill_upgrade_and_retraction(tmp_path):
    spec = {
        "window_start": "2026-06-01",
        "baseline": {"records": [{"id": "pre1", "doi": "10.1000/u1", "version_type": "preprint", "status": "active"}]},
        "current": {
            "records": [
                {"id": "pub1", "doi": "10.1000/u1", "version_type": "published", "status": "active"},
                {"id": "new1", "doi": "10.1000/new", "pub_date": "2026-07-01"},
                {"id": "old1", "doi": "10.1000/old", "pub_date": "2024-01-01"},
                {"id": "ret1", "doi": "10.1000/ret", "status": "retracted"},
            ],
            "source_statuses": [{"source": "crossref", "status": "timeout"}],
        },
    }
    sp = tmp_path / "dw.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "out.json"
    p = subprocess.run([sys.executable, str(SCRIPTS / "diff_watch.py"), str(sp), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["summary"]["preprint_to_published"] == 1
    assert rep["summary"]["newly_published"] == 1
    assert rep["summary"]["first_observed_backfill"] == 1
    assert rep["summary"]["retraction_or_erratum"] == 1
    assert len(rep["source_gaps"]) == 1
