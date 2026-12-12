"""Inventory source MathML and verify explicitly bound substitutions."""

import argparse
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET


MAX_XML_BYTES = 25_000_000
BASE_UNITS = ("kg", "m", "s", "A", "K", "mol", "cd")
UNITLESS = (0,) * len(BASE_UNITS)
UNIT_RE = re.compile(r"(kg|g|mg|m|cm|mm|s|min|h|A|K|mol|cd|Hz|N|Pa|J|W|L)(?:\^(-?[0-9]{1,2}))?")


class Unsupported(ValueError):
    """The supplied evidence does not support this kind of check."""


@dataclass(frozen=True)
class Quantity:
    value: Decimal
    dims: tuple = UNITLESS

    def add(self, other, sign):
        if self.dims != other.dims:
            raise ValueError("addition/subtraction has incompatible dimensions")
        return Quantity(self.value + sign * other.value, self.dims)

    def mul(self, other, direction=1):
        if direction == -1 and not other.value:
            raise ValueError("division by zero; source-domain condition must be checked")
        dims = tuple(a + direction * b for a, b in zip(self.dims, other.dims))
        value = self.value / other.value if direction == -1 else self.value * other.value
        return Quantity(value, dims)

    def power(self, other):
        if other.dims != UNITLESS or other.value != other.value.to_integral() or abs(other.value) > 32:
            raise Unsupported("only small integer powers of measured quantities are supported")
        power = int(other.value)
        return Quantity(self.value**power, tuple(d * power for d in self.dims))


def read_unit(text):
    if text == "1":
        return Quantity(Decimal(1))
    scales = {
        "g": ("kg", ".001"), "mg": ("kg", ".000001"), "cm": ("m", ".01"),
        "mm": ("m", ".001"), "min": ("s", "60"), "h": ("s", "3600"),
        "L": ("m^3", ".001"), "Hz": ("s^-1", "1"), "N": ("kg*m/s^2", "1"),
        "Pa": ("kg/m/s^2", "1"), "J": ("kg*m^2/s^2", "1"), "W": ("kg*m^2/s^3", "1"),
    }
    value = Quantity(Decimal(1))
    direction = 1
    for index, part in enumerate(re.split(r"([*/])", text)):
        if index % 2:
            direction = -1 if part == "/" else 1
            continue
        match = UNIT_RE.fullmatch(part)
        if not match:
            raise Unsupported(f"unsupported unit {text!r}; use explicit products and powers")
        unit, power = match.groups()
        if unit in scales:
            base, scale = scales[unit]
            base_unit = read_unit(base)
            converted = Quantity(Decimal(scale), base_unit.dims)
        else:
            converted = Quantity(Decimal(1), tuple(int(unit == b) for b in BASE_UNITS))
        value = value.mul(converted.power(Quantity(Decimal(power or 1))), direction)
    return value


def tag(element):
    return element.tag.rsplit("}", 1)[-1]


def tree(element):
    return {
        "tag": tag(element),
        "text": (element.text or "").strip(),
        "attributes": dict(element.attrib),
        "children": [tree(child) for child in element],
        **({"tail": element.tail.strip()} if (element.tail or "").strip() else {}),
    }


def xml_formulas(path):
    with path.open("rb") as stream:
        data = stream.read(MAX_XML_BYTES + 1)
    if len(data) > MAX_XML_BYTES:
        raise Unsupported("XML exceeds the inventory size limit")
    if re.search(br"<!\s*(?:DOCTYPE|ENTITY)\b", data.replace(b"\0", b""), re.I):
        raise Unsupported("DTD and entities must be reviewed outside this tool")
    root = ET.fromstring(data)
    found = []

    def visit(node, loc, ancestors):
        sources = [*ancestors, (node, loc)]
        if tag(node) == "math":
            wrapper = next(((el, place) for el, place in reversed(sources)
                            if tag(el) in ("disp-formula", "inline-formula")), None)
            anchor = next(((el, place) for el, place in reversed(sources)
                           if el.get("id") or el.get("{http://www.w3.org/XML/1998/namespace}id")), None)
            el, anchor_path = wrapper if wrapper and (wrapper[0].get("id") or not anchor) else anchor or (node, loc)
            label = next(("".join(child.itertext()).strip() for child in el if tag(child) == "label"), None)
            found.append({
                "index": len(found) + 1, "source_file": path.name, "formula_path": loc,
                "anchor_path": anchor_path, "source_id": el.get("id") or el.get("{http://www.w3.org/XML/1998/namespace}id"),
                "label": label, "mathml_tree": tree(node),
            })
            return
        counts = {}
        for child in node:
            name = tag(child)
            counts[name] = counts.get(name, 0) + 1
            visit(child, f"{loc}/{name}[{counts[name]}]", sources)

    visit(root, f"/{tag(root)}[1]", [])
    return found


def symbol(node):
    if node["tag"] in ("mi", "mn") and not node["children"]:
        return node["text"]
    if node["tag"] == "msub" and len(node["children"]) == 2:
        base, sub = map(symbol, node["children"])
        return f"{base}_{{{sub}}}"
    raise Unsupported("compound symbol needs source-aware transcription")


def calculate(node, bindings):
    kind, text, children = node["tag"], node["text"], node["children"]
    if kind == "mn":
        value = Decimal(text.replace("−", "-"))
        if not value.is_finite():
            raise ValueError("non-finite numeric literal")
        return Quantity(value)
    if kind in ("mi", "msub"):
        key = symbol(node)
        if key not in bindings:
            raise Unsupported(f"missing binding for {key!r}")
        return bindings[key]
    if kind == "mfrac" and len(children) == 2:
        return calculate(children[0], bindings).mul(calculate(children[1], bindings), -1)
    if kind == "msup" and len(children) == 2:
        return calculate(children[0], bindings).power(calculate(children[1], bindings))
    if kind == "semantics" and children:
        return calculate(children[0], bindings)
    if kind in ("math", "mrow"):
        return evaluate_row(children, bindings)
    raise Unsupported(f"unhandled MathML element {kind!r}; structure preserved in inventory")


def evaluate_row(nodes, bindings):
    values = []
    operators = []
    precedence = {"+": 1, "-": 1, "*": 2, "/": 2, "sign-": 3, "sign+": 3}
    aliases = {"−": "-", "×": "*", "·": "*", "⋅": "*", "÷": "/", "\u2062": "*"}
    needs_value = True

    def reduce():
        op = operators.pop()
        right = values.pop()
        if op in ("sign-", "sign+"):
            values.append(Quantity(-right.value, right.dims) if op == "sign-" else right)
            return
        left = values.pop()
        if op in ("+", "-"):
            values.append(left.add(right, 1 if op == "+" else -1))
        else:
            values.append(left.mul(right, 1 if op == "*" else -1))

    for node in nodes:
        if node["tag"] != "mo":
            if not needs_value:
                raise Unsupported("adjacent operands are ambiguous; no implicit multiplication")
            values.append(calculate(node, bindings))
            needs_value = False
            continue
        text = aliases.get(node["text"], node["text"])
        if text == "(" and needs_value:
            operators.append(text)
            continue
        if text == ")" and not needs_value:
            if "(" not in operators:
                raise Unsupported("unmatched closing parenthesis")
            while operators[-1] != "(":
                reduce()
            operators.pop()
            continue
        if needs_value and text in ("+", "-"):
            operators.append("sign" + text)
            continue
        if needs_value or text not in precedence:
            raise Unsupported(f"unsupported or misplaced operator {text!r}")
        while operators and operators[-1] != "(" and precedence[operators[-1]] >= precedence[text]:
            reduce()
        operators.append(text)
        needs_value = True
    if needs_value or "(" in operators:
        raise Unsupported("incomplete expression")
    while operators:
        reduce()
    return values[0]


def evidence_quantity(record):
    if not isinstance(record, dict) or not isinstance(record.get("source"), str) or not record["source"].strip():
        raise Unsupported("each binding or expected value needs a source locator")
    if not isinstance(record.get("value"), (str, int, float)) or isinstance(record["value"], bool):
        raise Unsupported("each binding needs a numeric value supplied by the reader")
    value = Decimal(str(record["value"]))
    if not value.is_finite():
        raise ValueError("non-finite measurement")
    if not isinstance(record.get("unit"), str):
        raise Unsupported("record an explicit unit or use '1' for sourced dimensionless values")
    return Quantity(value).mul(read_unit(record["unit"]))


def check(formula, request):
    try:
        node = formula["mathml_tree"]
        while (node["tag"] in ("math", "mrow") and len(node["children"]) == 1
               or node["tag"] == "semantics" and node["children"]):
            node = node["children"][0]
        many = node["children"] if node["tag"] in ("math", "mrow") else [node]
        equality = [i for i, token in enumerate(many) if token["tag"] == "mo" and token["text"] == "="]
        if len(equality) > 1:
            raise Unsupported("split chained equations into individually sourced checks")
        groups = [many[:equality[0]], many[equality[0]+1:]] if equality else [many]
        bindings = {key: evidence_quantity(record) for key, record in request.get("bindings", {}).items()}
        if "expected" in request:
            expected = evidence_quantity(request["expected"])
            computed = evaluate_row(groups[-1], bindings)
            if equality and (len(groups[0]) != 1 or symbol(groups[0][0]) != request.get("target")):
                raise Unsupported("expected check requires the exact isolated left-hand target")
        elif equality:
            expected, computed = [evaluate_row(group, bindings) for group in groups]
        else:
            raise Unsupported("numeric check needs a sourced expected quantity")
        if not computed.value.is_finite() or not expected.value.is_finite():
            raise ValueError("non-finite substitution")
        result = {"computed_si": str(computed.value), "expected_si": str(expected.value),
                  "computed_dimensions": computed.dims, "expected_dimensions": expected.dims,
                  "base_units": BASE_UNITS}
        if computed.dims != expected.dims:
            return {"status": "mismatch", "reason": "incompatible dimensions", **result}
        if "tolerance" in request:
            tolerance = evidence_quantity(request["tolerance"])
            if tolerance.value < 0 or tolerance.dims != computed.dims:
                raise ValueError("tolerance must be nonnegative and have the result dimensions")
            bound = tolerance.value
        else:
            bound = Decimal(0)
        difference = abs(computed.value - expected.value)
        return {"status": "verified" if difference <= bound else "mismatch",
                "absolute_difference_si": str(difference), "absolute_tolerance_si": str(bound), **result}
    except Unsupported as exc:
        return {"status": "insufficient_evidence", "reason": str(exc)}
    except (ValueError, ArithmeticError) as exc:
        return {"status": "invalid_check", "reason": str(exc) or type(exc).__name__}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?")
    parser.add_argument("--request", type=Path, help="optional JSON numeric-check request")
    parser.add_argument("--out", type=Path, help="default: stdout")
    args = parser.parse_args(argv)
    try:
        inventory = xml_formulas(args.source) if args.source else []
        report = {"status": "indexed" if inventory else "insufficient_evidence", "formulas": inventory}
        if not inventory:
            report["reason"] = "no source MathML representation available"
        if args.request:
            request = json.loads(args.request.read_text(encoding="utf-8"))
            if not isinstance(request, dict) or not isinstance(request.get("bindings", {}), dict):
                raise ValueError("request and bindings must be JSON objects")
            index = request["formula_index"]
            if not isinstance(index, int) or isinstance(index, bool) or not 1 <= index <= len(inventory):
                raise Unsupported("formula_index does not resolve to a source formula")
            report["numeric_check"] = check(inventory[index - 1], request)
    except Unsupported as exc:
        report = {"status": "insufficient_evidence", "reason": str(exc), "formulas": []}
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError, RecursionError) as exc:
        report = {"status": "invalid_input", "reason": str(exc), "formulas": []}
    data = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.out:
        args.out.write_text(data, encoding="utf-8")
    else:
        sys.stdout.write(data)
    return 1 if report["status"] == "invalid_input" else 0


if __name__ == "__main__":
    raise SystemExit(main())
