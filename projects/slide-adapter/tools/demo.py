"""Reproduce a template migration on a local numerical-methods example."""

import math
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill"))
from slide_adapter import build, lineage, write_json  # noqa: E402


def piecewise_trapezoids(n):
    samples = [math.sin(math.pi * k / n) for k in range(n + 1)]
    return (sum(samples[1:-1]) + (samples[0] + samples[-1]) / 2) / n


def template_with_custom_theme(destination):
    original = destination.with_name("original.pptx")
    deck = Presentation()
    deck.slide_layouts[0].name = "Numerical Methods Cover"
    deck.slide_layouts[1].name = "Numerical Methods Body"
    deck.save(original)
    theme = "ppt/theme/theme1.xml"
    with ZipFile(original) as source, ZipFile(destination, "w", ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = source.read(item)
            if item.filename == theme:
                data = data.replace(b'val="4F81BD"', b'val="126760"')
                data = data.replace(b'typeface="Calibri"', b'typeface="Arial"')
                data = data.replace(b'typeface="Calibri Light"', b'typeface="Arial"')
            target.writestr(item, data)
    if lineage(original)[theme] == lineage(destination)[theme]:
        raise RuntimeError("Demo theme replacement did not take effect")


def fixture(directory):
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "target-template.pptx"
    template_with_custom_theme(target)
    values = {n: abs(2 / math.pi - piecewise_trapezoids(n)) for n in (4, 8, 16)}
    statement = f"Absolute error drops from {values[4]:.5f} to {values[16]:.5f}."
    prior = Presentation()
    original = prior.slides.add_slide(prior.slide_layouts[1])
    original.shapes.title.text = "Measured error"
    original.placeholders[1].text = statement
    prior.save(directory / "starting-deck.pptx")

    method = "Composite trapezoid rule with equally spaced samples and half-weighted endpoints."
    limit = "This run measures one smooth function on one interval."
    (directory / "lab-notebook.txt").write_text(
        f"Integrate sin(pi x) from 0 to 1. Exact integral = 2/pi.\n{method}\n"
        f"{statement}\n{limit}\n", encoding="utf-8",
    )
    (directory / "errors.csv").write_text(
        "category,value\n" + "".join(f"n={n},{value:.8f}\n" for n, value in values.items()),
        encoding="utf-8",
    )
    rows = [
        ("cover", "How mesh refinement changes error", "Composite trapezoid rule on sin(pi x)",
         "Introduce the unit interval and the known reference value.", "", 10),
        ("method", "Compare to the exact integral", method,
         "Explain why endpoint weights are halved before showing the errors.", method, 20),
        ("result", "Finer meshes lower the error", statement,
         "Read the absolute errors for four and sixteen intervals. Ask how the ratio changes.", statement, 35),
        ("limits", "Scope of the measurement", limit,
         "Say which assumptions this example uses and which additional functions would test generality.", limit, 15),
    ]
    slides = []
    for role, title, body, notes, quote, seconds in rows:
        slides.append({
            "role": role, "layout": "0:0" if role == "cover" else "0:1",
            "text": {"0": title, "1": body}, "notes": notes, "seconds": seconds,
            "sources": [{"file": "lab-notebook.txt", "quote": quote}] if quote else [],
        })
    slides[2].update({
        "layout": "0:3", "text": {"0": rows[2][1], "1": f"{statement}\nFigure 1"},
        "charts": [{"idx": 2, "file": "errors.csv", "source_label": "Figure 1",
                    "series_name": "Absolute error"}],
    })
    case = directory / "case.json"
    plan = directory / "plan.json"
    write_json(case, {"case_id": "DEMO-TRAPEZOIDS", "output_contract": [
        "case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions",
    ]})
    write_json(plan, {"template": target.name, "starting_deck": "starting-deck.pptx",
                      "slide_count": 4, "total_seconds": 80, "slides": slides,
                      "preserve": [{"from_slide": 1, "to_slide": 3, "quote": statement}]})
    return case, plan


def run(directory):
    case, plan = fixture(directory / "inputs")
    result = build(case, plan, directory / "rendered")
    report = result["compliance_checks"]
    template_parts = report["verified_template_parts"]
    default = lineage(directory / "inputs/original.pptx")
    baseline_count = sum(default.get(name) == expected for name, expected in template_parts.items())
    print(f"Slides and PDF pages: {report['slide_count']}, renderer: {report['renderer']}")
    print(f"Target master/layout/theme parts preserved: {len(template_parts)}/{len(template_parts)}")
    print(f"Default package agrees with {baseline_count}/{len(template_parts)} target parts")
    print(f"PDF visible text checks: {sum(page['visible_text_items'] for page in report['rendered_pages'])}")
    print(f"Starting-slide preservation records: {len(report['preservation'])}")
    return result


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "demo-output")
