"""Round-4 adversarial edge-case tests for analysis-pipeline/skill/scripts/verify_pipeline.py."""
from __future__ import annotations

from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import verify_pipeline as vp  # noqa: E402


def test_r4_join_cardinality_and_adversarial_pipeline_warnings(tmp_path: Path) -> None:
    jc = vp.check_join_cardinality(["A", "B", "C"], ["A", "A", "B"])
    assert jc["cardinality"] == "1:N"
    assert jc["estimated_inner_rows"] == 3

    jc_mn = vp.check_join_cardinality(["A", "A", ""], ["A", "A"])
    assert jc_mn["cardinality"] == "M:N"
    assert jc_mn["left_null_keys"] == 1
    assert jc_mn["inflates_left"] is True

    manifest = {
        "steps": [
            {"id": "imp", "op": "impute", "n_in": 100, "n_out": 100, "n_dropped": 0},
            {"id": "flt", "op": "filter", "depends_on": ["imp"], "n_in": 100, "n_out": 80, "n_dropped": 20, "date_start": "2023-01-01", "date_end": "2023-01-31"},
            {"id": "jn", "op": "join", "depends_on": ["flt"], "n_in": 80, "n_out": 120, "sum_before": 100.0, "sum_after": 150.0},
            {"id": "grp", "op": "groupby", "depends_on": ["jn"], "null_keys": 3},
            {"id": "boot", "op": "bootstrap", "depends_on": ["grp"]},
        ]
    }
    rep = vp.verify_pipeline(manifest, base_dir=tmp_path)
    joined = "\n".join(rep["warnings"])
    assert "filter_order_risk" in joined
    assert "date_window_boundary_unspecified" in joined
    assert "unexplained_join_inflation" in joined
    assert "join_total_drift" in joined
    assert "groupby_nan_key_warning" in joined
    assert "missing_repro_seed" in joined
    assert "missing_intermediate_checksums" in joined
