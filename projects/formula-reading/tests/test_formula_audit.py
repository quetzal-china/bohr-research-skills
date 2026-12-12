import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


audit = load("formula_audit", "skill/scripts/formula_audit.py")
demo = load("formula_demo", "examples/demo.py")


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "publisher.xml"
    path.write_text(demo.ARTICLE, encoding="utf-8")
    return path


def test_inventory_preserves_source_id_fraction_scripts_and_annotations(source):
    row, = audit.xml_formulas(source)
    assert row["source_id"] == "rate"
    assert row["label"] == "(1)"
    assert row["formula_path"] == "/article[1]/body[1]/disp-formula[1]/math[1]"
    semantics = row["mathml_tree"]["children"][0]
    expression, annotation = semantics["children"]
    fraction = expression["children"][-1]
    assert annotation["text"] == "q=x_0/t"
    assert fraction["tag"] == "mfrac"
    assert [child["tag"] for child in fraction["children"]] == ["msub", "mi"]


def test_cli_replays_substitution_and_reports_its_si_dimensions(source):
    result = demo.run(source, demo.REQUEST)["numeric_check"]
    assert (result["status"], result["computed_si"], result["computed_dimensions"]) == (
        "verified", "0.15", [0, 1, -1, 0, 0, 0, 0]
    )


@pytest.mark.parametrize(("unit", "reason"), [("m", "incompatible dimensions"), ("m/s", None)])
def test_detects_unit_and_scale_errors(source, unit, reason):
    row, = audit.xml_formulas(source)
    result = audit.check(row, {**demo.REQUEST, "expected": {**demo.REQUEST["expected"], "unit": unit}})
    assert result["status"] == "mismatch"
    assert result.get("reason") == reason


def test_requires_explicit_binding_and_source_locator(source):
    row, = audit.xml_formulas(source)
    missing = audit.check(row, {**demo.REQUEST, "bindings": {"x_{0}": demo.REQUEST["bindings"]["x_{0}"]}})
    no_source = {**demo.REQUEST["expected"], "source": ""}
    assert missing == {"status": "insufficient_evidence", "reason": "missing binding for 't'"}
    assert audit.check(row, {**demo.REQUEST, "expected": no_source})["status"] == "insufficient_evidence"


def test_domain_zero_division_and_zero_formula_evidence(source):
    row, = audit.xml_formulas(source)
    bindings = {**demo.REQUEST["bindings"], "t": {**demo.REQUEST["bindings"]["t"], "value": 0}}
    assert audit.check(row, {**demo.REQUEST, "bindings": bindings})["status"] == "invalid_check"
    source.write_text("<article><p>Partial source.</p></article>", encoding="utf-8")
    assert demo.run(source)["status"] == "insufficient_evidence"


def test_operator_precedence_and_signed_quantity(source):
    source.write_text("<math><mo>−</mo><mo>(</mo><mn>2</mn><mo>+</mo><mn>3</mn><mo>)</mo>"
                      "<mo>×</mo><msup><mn>2</mn><mn>2</mn></msup></math>", encoding="utf-8")
    request = {"formula_index": 1, "expected": {"value": -20, "source": "example check", "unit": "1"}}
    assert demo.run(source, request)["numeric_check"]["status"] == "verified"


def test_reports_unsupported_layout_without_collapsing_it(source):
    source.write_text("<math><mtable><mtr><mtd><mn>2</mn></mtd></mtr></mtable></math>", encoding="utf-8")
    request = {"formula_index": 1, "expected": {"value": 2, "source": "example", "unit": "1"}}
    report = demo.run(source, request)
    assert report["numeric_check"]["status"] == "insufficient_evidence"
    assert report["formulas"][0]["mathml_tree"]["children"][0]["tag"] == "mtable"


def test_cli_writes_structured_error_for_bad_xml(source, tmp_path):
    output = tmp_path / "audit.json"
    source.write_text("<article>", encoding="utf-8")
    assert audit.main([str(source), "--out", str(output)]) == 1
    assert json.loads(output.read_text(encoding="utf-8"))["status"] == "invalid_input"


def test_blocks_xml_entities(source, capsys):
    source.write_text('<!DOCTYPE math [<!ENTITY n "2">]><math>&n;</math>', encoding="utf-8")
    assert audit.main([str(source)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "insufficient_evidence"
