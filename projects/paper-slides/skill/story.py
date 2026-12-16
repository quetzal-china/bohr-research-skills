"""Turn an evidence matrix and an authored outline into a checkable page plan."""
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re

MARK = re.compile(r"\[\[([A-Za-z][\w.-]*)(?: minus ([A-Za-z][\w.-]*))?\]\]")


def encoded(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(data):
    return sha256(encoded(data)).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def matrix(records):
    """Each value points to a document, physical page, evidence unit, row and metric."""
    result = {}
    for source in records:
        for field in ("source", "version", "locator", "scope", "row", "metric", "unit", "id", "value"):
            require(isinstance(source.get(field), str) and source[field].strip(), f"Missing field: {field}")
        key = source["id"]
        require(key not in result, f"Duplicate cell id: {key}")
        require(re.fullmatch(r"[A-Za-z][\w.-]*", key), f"Unsupported id: {key}")
        result[key] = source
    return result


def compile_pages(data, outline):
    facts = matrix(data)
    require(outline["audience"].strip(), "Specify the audience")
    budget = outline["seconds"]
    slides = outline["slides"]
    require(0 < len(slides) <= outline["max_slides"], "Slide count outside brief")
    require(0 < budget and all(type(s["seconds"]) is int and s["seconds"] > 0 for s in slides), "Invalid duration")
    require(sum(s["seconds"] for s in slides) <= budget, "Time budget exceeded")
    pages = []
    for i, s in enumerate(slides, 1):
        mapped, warnings = [], []

        def be(key):
            require(key in facts, f"Page {i}: unknown fact {key}")
            allowed=outline.get("source_versions")
            if allowed is not None:
                fact=facts[key]
                require(fact["source"] in allowed, f"Page {i}: source outside declared list")
                require(fact["version"]==allowed[fact["source"]], f"Page {i}: version outside declared list")
            return facts[key]

        def use(key, target):
            cell = be(key)
            mapped.append({"target":target, "fact":cell})
            return cell["value"]

        def fill(text, target):
            def expand(match):
                left, right = match.groups()
                a = use(left, target)
                if not right:
                    return a
                b = use(right, target)
                for k in ("scope", "source", "version", "metric", "unit"):
                    require(be(left)[k] == be(right)[k], f"Page {i}: cannot subtract across {k}")
                try:
                    value = Decimal(a) - Decimal(b)
                except InvalidOperation as error:
                    raise ValueError("Difference requires plain decimals") from error
                require(value.is_finite(), "Non-finite difference")
                mapped.append({"target":target,"formula":[left,"minus",right],
                               "value":str(value), "unit":"pp" if be(left)["unit"]=="%" else be(left)["unit"]})
                return str(value)
            require(isinstance(text, str) and text.strip(), "Empty text in " + target)
            result = MARK.sub(expand, text)
            require("[[" not in result and "]]" not in result, "Unresolved evidence marker")
            if re.search(r"(?<!\w)\d+(?:\.\d+)?", MARK.sub("", text)) and target != "Source":
                warnings.append("Review literal numbers in " + target)
            return result

        fields = {k:fill(v, k) for k,v in s["fields"].items()}
        require(fields, "Missing page content")
        notes = fill(s["notes"], "notes")
        for key in s.get("refs", []):
            use(key, "page")
        table = []
        if "matrix" in s:
            grid = s["matrix"]
            cols = grid["conditions"]
            require(len(cols) == len(set(cols)) and len(cols) > 0, "Duplicate or missing conditions")
            table = [[grid["label"], *cols]]
            for metric,keys in grid["rows"].items():
                require(len(keys)==len(cols), "Ragged table")
                cells = [be(key) for key in keys]
                for c,cell in enumerate(cells):
                    require(cell["row"] == cols[c] and cell["metric"] == metric,
                            f"Page {i}: wrong row or metric at {metric}, {cols[c]}")
                for k in ("scope", "source", "version", "unit"):
                    require(len({cell[k] for cell in cells})==1, f"Page {i}: mixed {k}")
                table.append([metric, *(use(key,f"table[{len(table)},{j}]")
                                        for j,key in enumerate(keys,1))])
            require(len(table)>1, "No evidence rows")
        require(mapped, f"Page {i}: no evidence")
        sources = sorted({f"{e['fact']['source']} ({e['fact']['version']}), {e['fact']['locator']}"
                          for e in mapped if "fact" in e})
        if notes in fields.values():
            warnings.append("Notes repeat visible text")
        pages.append(dict(number=i, role=s["role"], seconds=s["seconds"], fields=fields,
                          notes=notes, sources=sources, table=table, evidence=mapped,
                          review=sorted(set(warnings)), limits=s.get("limits",[]),
                          layout=s.get("layout"), slots=s.get("slots",{})))
    return dict(audience=outline["audience"], allocated_seconds=sum(s["seconds"] for s in slides),
                maximum_seconds=budget, evidence_sha256=digest(data),
                outline_sha256=digest(outline), pages=pages)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("facts",type=Path)
    cli.add_argument("outline",type=Path)
    cli.add_argument("output",type=Path)
    a=cli.parse_args()
    save(a.output, compile_pages(load(a.facts),load(a.outline)))

