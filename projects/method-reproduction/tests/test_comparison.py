import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "demo.py"
spec = importlib.util.spec_from_file_location("longley_demo", DEMO)
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


def reference(value="10", atol=".1", rtol=".01"):
    return {"x": {"value": value, "atol": atol, "rtol": rtol, "source": "example, table 2"}}


def test_tolerance_boundary_and_sign():
    assert demo.compare(reference(), {"x": "10.2"})["status"] == "match"
    assert demo.compare(reference(), {"x": "10.2001"})["status"] == "mismatch"
    miss = demo.compare(reference("-10"), {"x": "10"})["comparisons"]["x"]
    assert miss["status"] == "mismatch"
    assert float(miss["absolute_error"]) == 20


@pytest.mark.parametrize(("observed", "status"), [({}, "missing"), ({"x": None}, "missing"),
                                                 ({"x": True}, "invalid"), ({"x": "NaN"}, "invalid")])
def test_missing_and_invalid_are_partial(observed, status):
    result = demo.compare(reference(), observed)
    assert result["status"] == "partial"
    assert result["comparisons"]["x"]["status"] == status


def test_negative_tolerance_and_missing_locator_rejected():
    with pytest.raises(ValueError, match="nonnegative"):
        demo.compare(reference(atol="-1"), {"x": 10})
    with pytest.raises(ValueError, match="source"):
        demo.compare({"x": {**reference()["x"], "source": ""}}, {"x": 10})


def test_both_solvers_preserve_a_known_exact_fit():
    design = [[1.0, x] for x in (0., 1., 2., 3.)]
    response = [2 + 3 * row[1] for row in design]
    for fit in (demo.normal_equations, demo.householder_qr):
        coefficients = fit(design, response)
        assert coefficients == pytest.approx([2, 3], abs=1e-12)
        assert demo.metrics(design, response, coefficients)["r_squared"] == 1


def test_unpinned_source_is_rejected():
    with pytest.raises(ValueError, match="SHA-256"):
        demo.read_nist(b"substitute")


def test_cli_reports_scientific_miss_with_successful_execution(tmp_path):
    script = ROOT / "skill" / "scripts" / "compare_metrics.py"
    refs, data, output = (tmp_path / name for name in ("targets.json", "observed.json", "check.json"))
    refs.write_text(json.dumps(reference()), encoding="utf-8")
    data.write_text('{"x":12}', encoding="utf-8")
    subprocess.run([sys.executable, str(script), str(refs), str(data), "--out", str(output)], check=True)
    assert json.loads(output.read_text(encoding="utf-8"))["status"] == "mismatch"


@pytest.mark.skipif(not os.environ.get("NIST_LONGLEY_PATH"), reason="requires the NIST source download")
def test_longley_on_identical_data_exposes_normal_equation_coefficient_errors():
    run = demo.run(Path(os.environ["NIST_LONGLEY_PATH"]).read_bytes())
    normal = run["methods"]["normal_equations"]
    qr = run["methods"]["householder_qr"]
    assert normal["execution"] == qr["execution"] == "completed"
    assert normal["comparisons"]["r_squared"]["status"] == "match"
    assert normal["comparisons"]["B1"]["status"] == "mismatch"
    assert qr["status"] == "match" and len(qr["comparisons"]) == 10
