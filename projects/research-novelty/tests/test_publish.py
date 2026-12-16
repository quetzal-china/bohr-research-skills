import importlib.util
import json
import sys
from pathlib import Path

import pytest


PROJECT = Path(__file__).resolve().parent.parent
SCRIPTS = PROJECT / "skill/scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("novelty_publish", SCRIPTS / "publish.py")
publish = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publish)


def test_build_maps_explicit_names_and_values():
    case = {"case_id": "case-a", "output_contract": {"properties": {"study": {}, "state": {}, "checks": {}}}}
    result = {"case_id": "case-a", "claims": [{"study": "target review"}], "status": "partial"}
    mapping = {"study": {"assessment": "/claims/0/study"}, "state": {"assessment": "/status"}, "checks": {"value": []}}
    assert publish.build(case, result, mapping) == {
        "case_id": "case-a", "study": "target review", "state": "partial", "checks": [],
    }


@pytest.mark.parametrize("mapping", ({}, {"state":{"assessment":"/status"}, "extra":{"value":0}}))
def test_build_fails_if_required_keys_missing_or_extra(mapping):
    with pytest.raises(ValueError, match="Exact mapped fields"):
        publish.build({"case_id":"A", "output_contract":["state"]}, {"case_id":"A", "status":"partial"}, mapping)


def test_build_rejects_wrong_case_id():
    with pytest.raises(ValueError, match="Case ID"):
        publish.build({"case_id":"A","output_contract":["state"]}, {"case_id":"B","status":"partial"}, {"state":{"assessment":"/status"}})


def test_build_rejects_bad_evidence_pointer():
    with pytest.raises(KeyError):
        publish.build({"case_id":"A","output_contract":["study"]}, {"case_id":"A","claims":[]}, {"study":{"assessment":"/missing"}})

@pytest.mark.parametrize(("data", "rule"), [
    (True, {"type": "integer"}),
    ("1", {"type": "number"}),
    ([{"n": "5"}], {"type": "array", "items": {"type": "object", "properties": {"n": {"type": "integer"}}}}),
    ({"other": 2}, {"type": "object", "required": ["n"]}),
])
def test_build_rejects_wrong_declared_types(data, rule):
    with pytest.raises(ValueError):
        publish.build({"case_id": "A", "output_contract": {"value": rule}},
                      {"case_id": "A"}, {"value": {"value": data}})


def test_build_accepts_nullable_number_and_boolean():
    case = {"case_id": "A", "output_contract": {
        "n": {"type": ["null", "number"]}, "s": {"type": "boolean"},
    }}
    assert publish.build(case, {"case_id": "A"}, {"n": {"value": None}, "s": {"value": False}}) == {
        "case_id": "A", "n": None, "s": False,
    }


def test_failed_cli_preserves_previous_result(tmp_path):
    import subprocess

    out = tmp_path / "output"
    out.mkdir()
    result = out / "result.json"
    result.write_text('{"previous":true}', encoding="utf-8")
    case = {"case_id": "demo", "output_contract": {"status": {"type": "string"}}}
    packet = {
        "case_id": "demo", "status": "missing_material", "question": "Research question",
        "protocol": {"scope": "demo", "include": "available", "exclude": "absent",
                     "stop": "no data", "search_log": []},
        "sources": [], "claims": [], "matrix": [], "feasibility": [], "recommendation": "Obtain material",
        "uncertainty": {"gaps": [{"statement": "No material", "refs": []}],
                        "conflicts": [], "biases": [], "unknowns": []},
    }
    for name, data in (("case", case), ("packet", packet), ("mapping", {"status": {"value": False}})):
        (tmp_path / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    run = subprocess.run([sys.executable, "-B", str(SCRIPTS / "publish.py"),
                          *(str(tmp_path / f"{n}.json") for n in ("case", "packet", "mapping")),
                          "--output", str(out)], capture_output=True, text=True)
    assert run.returncode == 1 and "wrong JSON type" in run.stderr
    assert result.read_text(encoding="utf-8") == '{"previous":true}'
    assert {file.name for file in out.iterdir()} == {"result.json"}
