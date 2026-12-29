"""Round-4 adversarial edge-case tests for literature-watch."""
from __future__ import annotations

from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import diff_watch as dw  # noqa: E402


def test_r4_5_backfill_preprint_lineage_tz_cutoff_and_truncated_feed():
    baseline = {
        "records": [
            {"id": "B1", "doi": "10.48550/arxiv.2401.0001", "title": "Sparse Attention Study", "version_type": "preprint", "pub_date": "2024-01-10"},
            {"id": "B2", "doi": "10.1000/main.2", "title": "Baseline Paper", "status": "published", "pub_date": "2024-02-01"},
        ]
    }
    current = {
        "records": [
            # Journal upgrade with DIFFERENT DOI linked via preprint_doi
            {"id": "C1", "doi": "10.1038/s41586-025-0001", "preprint_doi": "10.48550/arxiv.2401.0001",
             "title": "Sparse Attention Study", "version_type": "journal", "pub_date": "2025-03-02"},
            # Retraction status flip
            {"id": "C2", "doi": "10.1000/main.2", "title": "Baseline Paper", "status": "retracted", "pub_date": "2024-02-01"},
            # Old paper first observed now (backfill!)
            {"id": "C3", "doi": "10.1000/old.backfill", "title": "Historical Study", "pub_date": "2023-05-15"},
            # Timezone crossing UTC midnight right on window_start
            {"id": "C4", "doi": "10.1000/tz.edge", "title": "Timezone Edge Study", "pub_date": "2025-03-01T23:30:00-05:00"},
        ],
        "source_statuses": [
            {"source": "crossref", "status": "ok", "reported_total": 120, "observed_rows": 20},
            {"source": "europepmc", "status": "timeout"},
        ],
    }
    rep = dw.diff_snapshots(baseline, current, window_start="2025-03-01", window_end="2025-03-31")
    assert rep["summary"]["preprint_to_published"] == 1
    assert rep["buckets"]["preprint_to_published"][0]["lineage_basis"] == "preprint_doi"
    assert rep["summary"]["retraction_or_erratum"] == 1
    assert rep["summary"]["first_observed_backfill"] == 1
    assert rep["summary"]["newly_published"] == 1
    assert len(rep["boundary_cutoff_alerts"]) == 1 and rep["boundary_cutoff_alerts"][0]["tz_day_shifted"] is True
    assert len(rep["source_gaps"]) == 2
    assert any(g.get("truncated_feed") for g in rep["source_gaps"])
