"""Run the packaged auditor against self-authored, offline example evidence."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

AUDIT = Path(__file__).resolve().parents[1] / "skill" / "scripts" / "formula_audit.py"
ARTICLE = """<article xmlns:m="http://www.w3.org/1998/Math/MathML"><body>
<p>Example source: a cart travels x₀ = 45 cm in t = 3 s at a constant speed.</p>
<disp-formula id="rate"><label>(1)</label><m:math><m:semantics><m:mrow>
<m:mi>q</m:mi><m:mo>=</m:mo><m:mfrac><m:msub><m:mi>x</m:mi><m:mn>0</m:mn></m:msub><m:mi>t</m:mi></m:mfrac>
</m:mrow><m:annotation encoding="application/x-tex">q=x_0/t</m:annotation></m:semantics></m:math></disp-formula>
<p>The recorded speed is 15 cm/s. Equation (1) requires t &gt; 0.</p>
</body></article>"""
REQUEST = {
    "formula_index": 1, "target": "q",
    "bindings": {
        "x_{0}": {"value": 45, "unit": "cm", "source": "demo.xml body paragraph 1"},
        "t": {"value": 3, "unit": "s", "source": "demo.xml body paragraph 1"},
    },
    "expected": {"value": 15, "unit": "cm/s", "source": "demo.xml body paragraph 2"},
}


def run(source, request=None):
    command = [sys.executable, str(AUDIT), str(source)]
    if request is not None:
        path = source.with_suffix(".json")
        path.write_text(json.dumps(request), encoding="utf-8")
        command.extend(["--request", str(path)])
    process = subprocess.run(command, check=True, capture_output=True, text=True, encoding="utf-8")
    return json.loads(process.stdout)


def main():
    checks = {}
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "demo.xml"
        source.write_text(ARTICLE, encoding="utf-8")
        original = run(source, REQUEST)
        checks["source"] = original["formulas"][0]["source_id"]
        checks["substitution"] = original["numeric_check"]
        checks["unit_error"] = run(source, {**REQUEST, "expected": {**REQUEST["expected"], "unit": "m"}})["numeric_check"]
        checks["magnitude_error"] = run(source, {**REQUEST, "expected": {**REQUEST["expected"], "unit": "m/s"}})["numeric_check"]
        zero_time = {**REQUEST["bindings"], "t": {**REQUEST["bindings"]["t"], "value": 0}}
        checks["excluded_boundary"] = run(source, {**REQUEST, "bindings": zero_time})["numeric_check"]
        source.write_text("<article><p>Mean reported; no equation supplied.</p></article>", encoding="utf-8")
        checks["missing_evidence"] = run(source)
    assert checks["source"] == "rate"
    assert checks["substitution"]["status"] == "verified"
    assert checks["unit_error"]["status"] == checks["magnitude_error"]["status"] == "mismatch"
    assert checks["excluded_boundary"]["status"] == "invalid_check"
    assert checks["missing_evidence"]["status"] == "insufficient_evidence"
    print(json.dumps(checks, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
