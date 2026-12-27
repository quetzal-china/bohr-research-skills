"""Build and verify editable academic decks using actual PowerPoint layouts."""

from __future__ import annotations

import argparse
import csv
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

try:
    import pymupdf as fitz
except ImportError:
    fitz = None

try:
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.enum.text import MSO_AUTO_SIZE
    from pptx.enum.shapes import PP_PLACEHOLDER
except ImportError:
    Presentation = None


def check_dependencies(pdf=False):
    if Presentation is None:
        raise ValueError("Install python-pptx from requirements.txt in the working Python environment")
    if pdf and fitz is None:
        raise ValueError("Install PyMuPDF from requirements.txt in the working Python environment for PDF checks")


def diagnostics():
    packages = {}
    for name in ("python-pptx", "PyMuPDF"):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    return {
        "packages": packages,
        "pptx_importable": Presentation is not None,
        "pymupdf_importable": fitz is not None,
        "libreoffice_path": shutil.which("libreoffice") or shutil.which("soffice"),
        "powershell_path": shutil.which("powershell.exe"),
    }


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def layouts(deck):
    return {
        f"{mi}:{li}": layout
        for mi, master in enumerate(deck.slide_masters)
        for li, layout in enumerate(master.slide_layouts)
    }


def lineage(deck_path):
    with ZipFile(deck_path) as package:
        return {
            name: hashlib.sha256(package.read(name)).hexdigest()
            for name in package.namelist()
            if name.startswith(("ppt/slideMasters/", "ppt/slideLayouts/", "ppt/theme/"))
            and "/_rels/" not in name
        }


def normalized(text):
    return re.sub(r"\s+", "", text).casefold()


def literal(text):
    return " ".join(text.split())


def box(shape):
    return tuple(round(getattr(shape, key) / 12700, 2) for key in ("left", "top", "width", "height"))


def inspect(path):
    check_dependencies()
    deck = Presentation(path)
    return {
        "size_pt": [deck.slide_width / 12700, deck.slide_height / 12700],
        "layouts": {
            key: {
                "name": layout.name,
                "placeholders": [
                    {"idx": s.placeholder_format.idx, "name": s.name,
                     "kind": s.placeholder_format.type.name, "box_pt": box(s)}
                    for s in layout.placeholders
                ],
            }
            for key, layout in layouts(deck).items()
        },
        "slides": [
            {"slide": number, "layout_part": str(s.slide_layout.part.partname),
             "texts": [
                 {"shape_id": item.shape_id, "text": item.text}
                 for item in s.shapes if item.has_text_frame and item.text
             ]}
            for number, s in enumerate(deck.slides, 1)
        ],
    }


def source_text(path, page):
    if path.suffix.lower() == ".pdf":
        check_dependencies(pdf=True)
        with fitz.open(path) as document:
            if type(page) is not int or not 1 <= page <= len(document):
                raise ValueError(f"Invalid one-based PDF page {page} for {path.name}")
            return document[page - 1].get_text()
    if path.suffix.lower() == ".pptx":
        deck = Presentation(path)
        if type(page) is not int or not 1 <= page <= len(deck.slides):
            raise ValueError(f"Invalid one-based slide {page} for {path.name}")
        return "\n".join(s.text for s in deck.slides[page - 1].shapes if s.has_text_frame)
    return path.read_text(encoding="utf-8-sig")


def clear_slides(deck):
    for entry in list(deck.slides._sldIdLst):
        deck.part.drop_rel(entry.rId)
        deck.slides._sldIdLst.remove(entry)


def fill(shape, text):
    frame = shape.text_frame
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.word_wrap = True
    lines = text.splitlines() or [""]
    for i, line in enumerate(lines):
        paragraph = frame.paragraphs[i] if i < len(frame.paragraphs) else frame.add_paragraph()
        paragraph.text = line
    for paragraph in list(frame.paragraphs)[len(lines):]:
        frame._txBody.remove(paragraph._p)


def fit_picture(slide, placeholder, path):
    from PIL import Image

    with Image.open(path) as image:
        width, height = image.size
    scale = min(placeholder.width / width, placeholder.height / height)
    x = placeholder.left + round((placeholder.width - width * scale) / 2)
    y = placeholder.top + round((placeholder.height - height * scale) / 2)
    placeholder._element.getparent().remove(placeholder._element)
    slide.shapes.add_picture(path, x, y, round(width * scale), round(height * scale))


def add_chart(slide, placeholder, path, series_name):
    with path.open(encoding="utf-8-sig", newline="") as infile:
        rows = list(csv.reader(infile))
    if len(rows) < 3 or rows[0] != ["category", "value"] or any(len(row) != 2 for row in rows):
        raise ValueError("Chart CSV needs category,value and at least two data rows")
    categories, values = zip(*rows[1:])
    values = [float(value) for value in values]
    if not all(math.isfinite(value) for value in values) or not all(categories):
        raise ValueError("Invalid chart points")
    data = CategoryChartData()
    data.categories = categories
    data.add_series(series_name, values)
    bounds = placeholder.left, placeholder.top, placeholder.width, placeholder.height
    placeholder._element.getparent().remove(placeholder._element)
    chart = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, *bounds, data).chart
    chart.has_legend = False
    chart.value_axis.has_title = True
    chart.value_axis.axis_title.text_frame.text = series_name
    if min(values) >= 0:
        chart.value_axis.minimum_scale = 0
    return [series_name, *categories]


def export_pdf(pptx_path, pdf_path):
    executable = shutil.which("libreoffice") or shutil.which("soffice")
    if executable:
        profile = pptx_path.parent / "lo-profile"
        process = subprocess.run(
            [executable, f"-env:UserInstallation={profile.as_uri()}", "--headless",
             "--convert-to", "pdf", "--outdir", str(pdf_path.parent), str(pptx_path)],
            capture_output=True, text=True, timeout=180,
        )
        renderer = "LibreOffice"
    elif shutil.which("powershell.exe"):
        ps_cmd = (
            "$ErrorActionPreference='Stop';"
            "$p=New-Object -ComObject PowerPoint.Application;$d=$null;"
            "try{$d=$p.Presentations.Open($env:SLIDE_IN_PPTX,-1,0,0);$d.SaveAs($env:SLIDE_OUT_PDF,32)}"
            "finally{if($null -ne $d){$d.Close();[void][Runtime.InteropServices.Marshal]::ReleaseComObject($d)}"
            "[void][Runtime.InteropServices.Marshal]::ReleaseComObject($p)}"
        )
        env = dict(os.environ, SLIDE_IN_PPTX=str(pptx_path), SLIDE_OUT_PDF=str(pdf_path))
        process = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
            capture_output=True, text=True, timeout=180, env=env,
        )
        renderer = "Microsoft PowerPoint"
    else:
        raise ValueError("PDF rendering needs LibreOffice or desktop PowerPoint")
    if process.returncode or not pdf_path.is_file() or not pdf_path.stat().st_size:
        details = process.stderr.strip() or process.stdout.strip()
        raise ValueError(f"{renderer} did not create a PDF. {details[-800:]}")
    return renderer


def rendered_checks(path, per_slide):
    check_dependencies(pdf=True)
    checks = []
    with fitz.open(path) as document:
        if len(document) != len(per_slide):
            raise ValueError("PDF page count differs from PowerPoint slide count")
        for page, expected in zip(document, per_slide, strict=True):
            all_text = normalized(page.get_text())
            fonts = sorted({span["font"] for block in page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]
                            for line in block.get("lines", []) for span in line["spans"]})
            missing = [item for item in expected["rendered_text"] if normalized(item) not in all_text]
            if missing:
                raise ValueError(f"PDF p.{page.number + 1} missing visible text: {missing}")
            if len(page.get_image_info()) < expected["picture_count"]:
                raise ValueError(f"PDF p.{page.number + 1} lost a picture")
            checks.append({"page": page.number + 1, "visible_text_items": len(expected["rendered_text"]),
                           "images": len(page.get_image_info()), "rendered_fonts": fonts})
    return checks


def relative_file(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"Missing or out-of-scope input: {name}")
    return path


def evidence(root, entries):
    checked = []
    for entry in entries:
        path = relative_file(root, entry["file"])
        text = source_text(path, entry.get("page"))
        if not literal(entry["quote"]) or literal(entry["quote"]) not in literal(text):
            raise ValueError(f"Source quote does not match {entry['file']} at {entry.get('page', 'text')}")
        checked.append(dict(entry))
    return checked


def make_slide(deck, layout, item, root):
    slide = deck.slides.add_slide(layout)
    if not item["text"] or not item["notes"].strip():
        raise ValueError("Each slide needs visible text and a presenter note")
    texts = []
    for key, text in item["text"].items():
        placeholder = slide.placeholders[int(key)]
        if not placeholder.has_text_frame:
            raise ValueError(f"Placeholder {key} cannot contain editable text")
        fill(placeholder, text)
        texts.extend(line.strip() for line in text.splitlines() if line.strip())
    pictures = item.get("pictures", [])
    used = set(map(int, item["text"]))
    for picture in pictures:
        idx = int(picture["idx"])
        if idx in used:
            raise ValueError(f"Duplicate slide slot {idx}")
        used.add(idx)
        placeholder = slide.placeholders[idx]
        if placeholder.placeholder_format.type != PP_PLACEHOLDER.PICTURE:
            raise ValueError("Picture needs a dedicated picture placeholder")
        if not picture.get("source_label"):
            raise ValueError("Each picture needs an explicit source label")
        if not any(picture["source_label"] in text for text in texts):
            raise ValueError("A picture's source label must appear as editable slide text")
        fit_picture(slide, placeholder, relative_file(root, picture["file"]))
    for chart in item.get("charts", []):
        idx = int(chart["idx"])
        if idx in used:
            raise ValueError(f"Duplicate slide slot {idx}")
        used.add(idx)
        placeholder = slide.placeholders[idx]
        if placeholder.placeholder_format.type not in {PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.CHART}:
            raise ValueError("Chart needs an object or chart placeholder")
        if not chart.get("source_label") or not any(chart["source_label"] in text for text in texts):
            raise ValueError("A chart's source label must appear as editable slide text")
        texts.extend(add_chart(slide, placeholder, relative_file(root, chart["file"]), chart["series_name"]))
    slide.notes_slide.notes_text_frame.text = item["notes"]
    return slide, texts, len(pictures)


def check_rectangles(deck, slide):
    for shape in slide.shapes:
        if shape.is_placeholder and (not shape.has_text_frame or not shape.text):
            continue
        left, top, width, height = box(shape)
        if min(left, top, width, height) < 0 or left + width > deck.slide_width / 12700 + .02 or top + height > deck.slide_height / 12700 + .02:
            raise ValueError(f"Shape outside slide canvas: {shape.name}")


def publish(stage, output, files):
    # Copy before renaming so the source and destination can live on different volumes.
    # Publish the result manifest last, after every named artifact is in place.
    with tempfile.TemporaryDirectory(dir=output, prefix=".publish-") as intermediate:
        transfer = Path(intermediate)
        for name in files:
            shutil.copyfile(stage / name, transfer / name)
        for name in files:
            (transfer / name).replace(output / name)


def prepare_example(destination):
    check_dependencies()
    destination.mkdir(parents=True, exist_ok=True)
    sample_files = ("target-template.pptx", "case.json", "plan.json", "source-example.txt")
    if any((destination / name).exists() for name in sample_files):
        raise ValueError("Choose a fresh directory for the generated example")
    here = Path(__file__).resolve().parent
    Presentation().save(destination / "target-template.pptx")
    shutil.copyfile(here / "plan-example.json", destination / "plan.json")
    shutil.copyfile(here / "source-example.txt", destination / "source-example.txt")
    write_json(destination / "case.json", {"case_id": "SYN-SLIDE-PORTABILITY", "output_contract": [
        "case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions",
    ]})


def build(case_path, plan_path, output, allow_pptx_only=False, work_dir=None):
    check_dependencies()
    root = case_path.parent.resolve()
    case = read_json(case_path)
    plan = read_json(plan_path)
    template = relative_file(root, plan["template"])
    deck = Presentation(template)
    known_layouts = layouts(deck)
    clear_slides(deck)
    if plan["slide_count"] != len(plan["slides"]) or not plan["slides"]:
        raise ValueError("Requested slide count and plan differ")
    times = [item["seconds"] for item in plan["slides"]]
    if any(type(value) is not int or value <= 0 for value in times) or sum(times) != plan["total_seconds"]:
        raise ValueError("Slide timing must exactly match the specified total")
    per_slide = []
    for number, item in enumerate(plan["slides"], 1):
        sources = evidence(root, item["sources"])
        if not sources and item.get("role") != "cover":
            raise ValueError(f"Slide {number} has no verified source")
        slide, texts, count = make_slide(deck, known_layouts[item["layout"]], item, root)
        check_rectangles(deck, slide)
        per_slide.append({"slide": number, "role": item["role"], "layout": item["layout"],
                          "layout_part": str(slide.slide_layout.part.partname), "sources": sources,
                          "rendered_text": texts, "picture_count": count,
                          "seconds": item["seconds"], "notes": item["notes"],
                          "figures": item.get("pictures", []) + item.get("charts", [])})
    starting = plan.get("starting_deck")
    preservation = []
    if starting:
        original_path = relative_file(root, starting)
        for check in plan["preserve"]:
            original = source_text(original_path, check["from_slide"])
            target_number = check["to_slide"]
            if type(target_number) is not int or not 1 <= target_number <= len(per_slide):
                raise ValueError(f"Invalid one-based target slide {target_number}")
            target = per_slide[target_number - 1]
            quote = literal(check["quote"])
            if not quote or quote not in literal(original) or quote not in literal("\n".join(target["rendered_text"])):
                raise ValueError(f"Preservation rule failed: {check}")
            preservation.append(check)
        if not preservation:
            raise ValueError("Provide preservation records when adapting a starting deck")
    output.mkdir(parents=True, exist_ok=True)
    work = work_dir if work_dir is not None else output
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work, prefix=".build-") as staging:
        stage = Path(staging).resolve()
        pptx_path = stage / "presentation.pptx"
        pdf_path = stage / "presentation.pdf"
        deck.save(pptx_path)
        before = lineage(template)
        after = lineage(pptx_path)
        changed = [part for part, sha in before.items() if after.get(part) != sha]
        if changed:
            raise ValueError(f"Template lineage changed: {changed}")
        saved = Presentation(pptx_path)
        for saved_slide, expected in zip(saved.slides, per_slide, strict=True):
            if str(saved_slide.slide_layout.part.partname) != expected["layout_part"]:
                raise ValueError(f"Layout relationship changed on slide {expected['slide']}")
        status = "completed"
        render_errors = []
        renderer = None
        try:
            check_dependencies(pdf=True)
            renderer = export_pdf(pptx_path, pdf_path)
            pages = rendered_checks(pdf_path, per_slide)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            if not allow_pptx_only:
                raise
            if (output / "result.json").exists() or (output / pdf_path.name).exists():
                raise ValueError("Use a fresh destination for a partial result") from error
            status = "partial"
            render_errors.append({"stage": "rendering", "message": str(error)})
            pages = []
        compliance = {"renderer": renderer, "verified_template_parts": before,
                      "slide_count": len(per_slide), "total_seconds": sum(times), "rendered_pages": pages,
                      "preservation": preservation, "font_comparison": "Actual PDF font names listed for review"}
        changes = [{"slide": item["slide"], "role": item["role"], "layout": item["layout"],
                    "action": "mapped source and rebuilt slide in target layout"} for item in per_slide]
        result = {"case_id": case["case_id"], "status": status, "editable_source": "presentation.pptx",
                  "export_artifact": pdf_path.name if status == "completed" else None, "content_map": per_slide,
                  "compliance_checks": compliance, "exceptions": plan.get("exceptions", []) + render_errors,
                  "change_log": changes, "timing": times}
        for key, value in plan.get("result_fields", {}).items():
            result.setdefault(key, value)
        contract = case.get("output_contract", {})
        required = contract if isinstance(contract, list) else contract.get("required_fields", [])
        if not required and isinstance(contract, dict) and "properties" in contract:
            required = contract.get("required", list(contract["properties"]))
        missing = set(required) - result.keys()
        if missing:
            raise ValueError(f"Provide actual case-specific result fields: {sorted(missing)}")
        write_json(stage / "result.json", result)
        write_json(stage / "slide-plan.json", per_slide)
        write_json(stage / "change-log.json", changes)
        files = ["presentation.pptx", "slide-plan.json", "change-log.json", "result.json"]
        if status == "completed":
            files.insert(1, pdf_path.name)
        publish(stage, output, files)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    example = commands.add_parser("make-example")
    example.add_argument("destination", type=Path)
    inspection = commands.add_parser("inspect")
    inspection.add_argument("deck", type=Path)
    builder = commands.add_parser("build")
    builder.add_argument("case", type=Path)
    builder.add_argument("plan", type=Path)
    builder.add_argument("output", type=Path)
    builder.add_argument("--allow-pptx-only", action="store_true")
    builder.add_argument("--work-dir", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "doctor":
            print(json.dumps(diagnostics(), indent=2))
        elif args.command == "make-example":
            prepare_example(args.destination.resolve())
        elif args.command == "inspect":
            print(json.dumps(inspect(args.deck), ensure_ascii=True, indent=2))
        else:
            work = args.work_dir.resolve() if args.work_dir else None
            result = build(args.case.resolve(), args.plan.resolve(), args.output.resolve(), args.allow_pptx_only, work)
            print(f"{result['status']}: {result['compliance_checks']['slide_count']} slides")
    except (OSError, KeyError, ValueError, IndexError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(2, f"Slide adaptation failed: {error}\n")


if __name__ == "__main__":
    main()
