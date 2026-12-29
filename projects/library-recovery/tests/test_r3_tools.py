"""Round-3 tests for library-recovery scripts/verify_recovery.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skill" / "scripts" / "verify_recovery.py"


def test_verify_recovery_conservation_collisions_and_rollback(tmp_path: Path) -> None:
    src = tmp_path / "src"
    out = tmp_path / "out"
    src.mkdir()
    out.mkdir()
    (src / "a.txt").write_text("alpha", encoding="utf-8")
    (src / "b.txt").write_text("beta", encoding="utf-8")
    (src / "empty.txt").write_text("", encoding="utf-8")
    (out / "recovered_a.txt").write_text("alpha", encoding="utf-8")

    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({
        "actions": [
            {"before": "a.txt", "after": "recovered_a.txt", "sha256": "ok", "rollback": "restore a.txt"},
            {"before": "b.txt", "after": "recovered_a.txt"},  # collision + missing rollback!
        ]
    }), encoding="utf-8")

    r = subprocess.run([sys.executable, str(SCRIPT), "--source", str(src), "--delivered", str(out), "--plan", str(plan)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rep = json.loads(r.stdout)
    assert rep["summary"]["preserved_by_sha256"] == 1
    assert rep["summary"]["target_collisions"] == 1
    assert rep["summary"]["empty_or_unreadable_count"] == 1
    assert any("target_path_collisions" in w for w in rep["warnings"])
    assert any("unrecovered_source_files" in w for w in rep["warnings"])
