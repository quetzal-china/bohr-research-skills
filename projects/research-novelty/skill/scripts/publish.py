"""Publish a checked assessment under the original case's declared field names."""
import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from assemble import assess, markdown, require


def field_names(contract):
    if isinstance(contract, dict):
        contract = contract.get("properties", contract)
        require(isinstance(contract, dict), "output_contract properties must be an object")
        contract = list(contract)
    require(isinstance(contract, list) and bool(contract), "Explicit output_contract required")
    require(all(isinstance(name, str) and name.strip() for name in contract),
            "Use the case's exact named output fields")
    require(len(set(contract)) == len(contract), "Duplicate output field names")
    return set(contract) | {"case_id"}


def locate(result, pointer):
    require(isinstance(pointer, str) and pointer.startswith("/"), "Use a JSON pointer beginning with /")
    value = result
    for component in pointer[1:].split("/"):
        key = component.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) and key.isdecimal() else value[key]
    return value


JSON_TYPES = {
    "array": list, "boolean": bool, "integer": int, "null": type(None),
    "number": (int, float), "object": dict, "string": str,
}


def check_type(value, rule, path):
    if not isinstance(rule, dict):
        return
    expected = rule.get("type")
    if expected is not None:
        types = [expected] if isinstance(expected, str) else expected
        require(isinstance(types, list) and bool(types) and
                all(isinstance(kind, str) and kind in JSON_TYPES for kind in types),
                f"{path} has an unsupported declared JSON type")
        require(any(type(value) in (JSON_TYPES[kind] if isinstance(JSON_TYPES[kind], tuple)
                                    else (JSON_TYPES[kind],)) for kind in types), f"{path} has wrong JSON type")
    if isinstance(value, dict):
        properties = rule.get("properties", {})
        require(isinstance(properties, dict), f"{path} properties must be an object")
        for key in rule.get("required", []):
            require(key in value, f"{path}.{key} is required")
        for key, child in value.items():
            check_type(child, properties.get(key), f"{path}.{key}")
    if isinstance(value, list):
        for index, child in enumerate(value):
            check_type(child, rule.get("items"), f"{path}[{index}]")

def build(case, result, mapping):
    require(case["case_id"] == result["case_id"], "Case ID does not match the checked assessment")
    expected = field_names(case["output_contract"]) - {"case_id"}
    require(isinstance(mapping, dict) and set(mapping) == expected,
            f"Exact mapped fields required: {sorted(expected)}")
    output = {"case_id": case["case_id"]}
    for name, entry in mapping.items():
        require(isinstance(entry, dict) and len(entry) == 1 and set(entry) <= {"assessment", "value"},
                f"{name} needs one explicit assessment pointer or value")
        output[name] = locate(result, entry["assessment"]) if "assessment" in entry else entry["value"]
    contract = case["output_contract"]
    if isinstance(contract, dict):
        schema = contract if "properties" in contract else {"properties": contract}
        check_type(output, schema, "result")
    return output


def write(path, contents):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(contents)
        except BaseException:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("packet", type=Path)
    parser.add_argument("mapping", type=Path)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        case, packet, mapping = (json.loads(p.read_text(encoding="utf-8-sig"))
                                 for p in (args.case, args.packet, args.mapping))
        checked = assess(packet, args.source_root.resolve() if args.source_root else None)
        result = json.dumps(build(case, checked, mapping), ensure_ascii=False, indent=2, allow_nan=False)
        report = markdown(checked)
        args.output.mkdir(parents=True, exist_ok=True)
        write(args.output / "assessment.md", report)
        write(args.output / "result.json", result + "\n")
    except (OSError, TypeError, AttributeError, KeyError, IndexError, ValueError) as error:
        parser.exit(1, f"Cannot publish assessment: {error}\n")


if __name__ == "__main__":
    main()
