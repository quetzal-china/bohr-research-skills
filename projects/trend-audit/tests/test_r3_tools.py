"""Round-3 tests for trend-audit scripts/trend_metrics.py."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skill" / "scripts" / "trend_metrics.py"


def test_trend_metrics_indexing_lag_burst_and_group_concentration(tmp_path: Path) -> None:
    csv_p = tmp_path / "corpus.csv"
    rows = ["year,topic,group"]
    # 2022 & 2023: 10 papers/year mostly Legacy
    for y in (2022, 2023):
        for i in range(9):
            rows.append(f"{y},Legacy,Lab{i}")
        rows.append(f"{y},Niche,LabA")
    # 2024: 10 papers, BurstMethod surges (4 papers, all from LabX -> concentrated!)
    for i in range(4):
        rows.append("2024,BurstMethod,LabX")
    for i in range(6):
        rows.append(f"2024,Legacy,Lab{i}")
    # 2025: only 2 papers -> >35% drop -> indexing lag truncation flag!
    rows.append("2025,BurstMethod,LabX")
    rows.append("2025,Legacy,Lab1")
    csv_p.write_text("\n".join(rows) + "\n", encoding="utf-8")

    r = subprocess.run([sys.executable, str(SCRIPT), "--input", str(csv_p)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rep = json.loads(r.stdout)
    assert rep["summary"]["indexing_lag_flag"] is True
    assert "BurstMethod" in rep["summary"]["burst_topics"]
    assert rep["summary"]["concentrated_topic_count"] >= 1
    burst_row = [t for t in rep["topic_metrics"] if t["topic"] == "BurstMethod"][0]
    assert burst_row["relative_growth"] is None  # zero baseline guard!
