"""Order born-digital scientific PDFs, retaining original line and span coordinates,
plus structured outline, caption/table/equation indices, and completeness self-checks."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET


_MATH_FONT_RE = re.compile(
    r"(?:cmmi|cmsy|cmex|cmr\d|msbm|msam|eufm|cambriamath|stix|symbol|"
    r"mt\s*extra|texgyre.*math|latinmodernmath|asana|libertinusmath|math)",
    re.I,
)
_GREEK_OR_OP_RE = re.compile(
    r"[\u0370-\u03ff\u1f00-\u1fff"
    r"±×÷≠≤≥≈≡∝∞∂∇∑∏∫√∈∉⊂⊃⊆⊇∪∩∀∃→←↔⇒⇔−·⊗⊕∥⊥"
    r"\u00b2\u00b3\u00b9\u2070-\u209f]"
)
_CAPTION_RE = re.compile(
    r"^(Table|Tab\.|Figure|Fig\.|Algorithm|Alg\.|Scheme|Chart|表|图|算法|续表)\s*"
    r"([A-Z]?\d+(?:[.-]\d+)*[a-z]?|[IVX]+)?\s*(?:[.:：(\s]|$)",
    re.I,
)
_CONTINUED_RE = re.compile(
    r"(?:\(\s*(?:continued|cont\.?)\s*\)|\bcontinued\b|续表|[（(]\s*续\s*[)）])",
    re.I,
)
_STANDARD_SECTION_RE = re.compile(
    r"^(abstract|摘要|introduction|引言|related\s+work|background|methods?|"
    r"methodology|experiments?|experimental\s+setup|results?|discussion|"
    r"conclusions?|concluding\s+remarks|references|bibliography|参考文献|"
    r"acknowledg[e]?ments?|致谢|appendix|appendices|附录|supplementary\s+material)"
    r"[:：.]?$",
    re.I,
)
_ROMAN_HEADING_RE = re.compile(r"^(I|II|III|IV|V|VI|VII|VIII|IX|X)\.\s+[A-Z\u4e00-\u9fff]")
_CN_HEADING_RE = re.compile(r"^(?:第[一二三四五六七八九十\d]+[章节篇]|[一二三四五六七八九十]+、|（[一二三四五六七八九十]+）)\s*\S")
_APPENDIX_HEADING_RE = re.compile(r"^(?:Appendix|附录)\s+[A-Z\d]+(?:\.\d+)*\b", re.I)
_EQ_NUM_ONLY_RE = re.compile(r"^\(\s*[A-Z]?\d+(?:\.\d+)*[a-z]?\s*\)$")
_EQ_NUM_TRAIL_RE = re.compile(r"(?:\s|^)(\(\s*[A-Z]?\d+(?:\.\d+)*[a-z]?\s*\))$")
_HYPHEN_COMPOUND_PREFIXES = {
    "self", "non", "cross", "multi", "pre", "post", "co", "sub", "high", "low",
    "well", "two", "three", "four", "real", "end", "state", "fine", "zero",
    "one", "open", "full", "half", "semi", "anti", "over", "under", "inter",
    "intra", "meta", "pseudo", "micro", "macro", "long", "short", "large", "small",
}
_CROSSREF_RE = re.compile(
    r"\b(Figures?|Figs?\.|Tables?|Tabs?\.|Equations?|Eqs?\.|Sections?|Secs?\.)\s*"
    r"\(?([A-Z]?\d+(?:\.\d+)*[a-z]?)\)?|"
    r"(图|表|公式|第)\s*([A-Z]?\d+(?:\.\d+)*[a-z]?)",
    re.I,
)


def _is_pua(ch: str) -> bool:
    code = ord(ch)
    return (0xE000 <= code <= 0xF8FF) or (0xF0000 <= code <= 0xFFFFD) or (0x100000 <= code <= 0x10FFFD)


def order(blocks, width, height):
    """Column-major within horizontal bands. Unresolved mixed geometry retains native order."""
    margin = {b["id"] for b in blocks if b["role"] in {"folio", "running_matter"}}
    body = [b for b in blocks if b["id"] not in margin]
    front = [b for b in body if b["role"] in {"title_candidate", "byline_candidate"}]
    front_ids = {b["id"] for b in front}
    body = [b for b in body if b["id"] not in front_ids]
    warnings = []
    if not body:
        warnings.append("no_readable_body")

    def far_side(b):
        x0, _, x1, _ = b["box"]
        if x1 <= width * 0.508:
            return "left"
        if x0 >= width * 0.492:
            return "right"
        return "across"

    # Only well-separated horizontal prose establishes the page layout.
    left, right = [
        [
            b
            for b in body
            if b["role"] == "text"
            and b["weight"] >= 44
            and far_side(b) == side
            and b["box"][2] - b["box"][0] >= 0.20 * width
        ]
        for side in ("left", "right")
    ]
    native = [b["id"] for b in body]
    anchors = {b["id"] for b in left + right}

    def crossed(group):
        side = [far_side(b) for b in group if b["id"] in anchors]
        return "right" in side and "left" in side[side.index("right") :]

    def reorder(group):
        if not crossed(group):
            return [b["id"] for b in group]
        return [
            b["id"]
            for side in (True, False)
            for b in group
            if ((b["box"][0] + b["box"][2]) / 2 < cut) == side
        ]

    def finish(ids, method):
        if Counter(ids + [b["id"] for b in front] + list(margin)) != Counter(b["id"] for b in blocks):
            raise ValueError("Reading order changed the set of source blocks")
        return {
            "method": method,
            "reading_order": [b["id"] for b in front] + ids,
            "margins": [b["id"] for b in blocks if b["id"] in margin],
            "moved": sum(a != b for a, b in zip(ids, native)),
            "review": warnings,
        }

    if len(body) > 2500:
        warnings.append("dense_geometry")
        return finish(native, "native_uncertain")
    if not left or not right:
        return finish(native, "native")
    gutter_left = max(b["box"][2] for b in left)
    gutter_right = min(b["box"][0] for b in right)
    overlap = min(max(b["box"][3] for b in side) for side in (left, right)) - max(
        min(b["box"][1] for b in side) for side in (left, right)
    )
    if gutter_right - gutter_left < width * 0.009 or overlap < height * 0.08:
        warnings.append("weak_column_evidence")
        return finish(native, "native_uncertain")
    cut = (gutter_left + gutter_right) / 2
    wide, narrow = [], []
    for block in body:
        x, top, x2, bottom = block["box"]
        if x < cut < x2 and x2 - x > width * 0.51:
            wide.append(block)
        else:
            narrow.append(block)
    # A crossing block surrounded by parallel prose is not a safe divider.
    for b in wide:
        if any(min(q["box"][3], b["box"][3]) - max(q["box"][1], b["box"][1]) > 4 for q in left + right):
            warnings.append("overlapping_spanner:" + b["id"])
            return finish(native, "native_uncertain")
    # One horizontal run of small cells crossing the gutter can be a wide table.
    # Keep its row order rather than splitting it into two unrelated columns.
    cells = sorted(
        (b["box"][1], b["box"][0], b["box"][2])
        for b in narrow
        if b["box"][2] - b["box"][0] < width * 0.18 and b["weight"] < 28
    )
    run = []
    for y, x, x2 in cells:
        if run and y - run[0][0] > 2:
            run = []
        run.append((y, x, x2))
        if len(run) >= 4 and min(t[1] for t in run) < cut - width * 0.1 and max(t[2] for t in run) > cut + width * 0.1:
            warnings.append("wide_table_candidate")
            return finish(native, "native_uncertain")
    if not crossed(body):
        result = finish(native, "two_columns_native")
        result.update(cut=cut, gutter=[gutter_left, gutter_right], spanning_ids=[b["id"] for b in wide])
        return result
    separators = sorted(wide, key=lambda b: b["box"][1])
    ids = []

    def flush(group):
        # Keep native order within a column to avoid scrambling inline mathematics.
        ids.extend(reorder(group))

    for span in separators:
        before = [x for x in narrow if x["box"][1] < span["box"][1]]
        flush(before)
        narrow = [x for x in narrow if x["box"][1] >= span["box"][1]]
        ids.append(span["id"])
    flush(narrow)
    result = finish(ids, "two_columns")
    result.update(cut=cut, gutter=[gutter_left, gutter_right], spanning_ids=[b["id"] for b in separators])
    return result


def role_for(text, box, size, bold, width, height, typical, number):
    x, y, x2, y2 = box
    value = " ".join(text.split())
    margin = y2 < height * 0.09 or y > height * 0.90
    if margin and abs((x + x2) / 2 - width / 2) < 0.09 * width and re.fullmatch(r"[-–—]?\s*\d{1,6}\s*[-–—]?", value):
        return "folio"
    if margin and (re.match(r"Proceedings of |arXiv:|©\s*\d{4}", value) or (y > 0.95 * height and size < 0.88 * typical)):
        return "running_matter"
    if (
        re.match(r"^(?:Table|Tab\.|Figure|Fig\.|Algorithm|Alg\.|Scheme|表|图|算法)\s*[A-Z]?\d+[.:：\s(（]", value, re.I)
        or re.match(r"^(?:TABLE|Table|TAB\.|Tab\.|FIGURE|Figure|FIG\.|Fig\.)\s+[IVX]{1,5}[.:：(（\s]", value)
        or re.match(r"^续表(?:\s*[A-Z]?\d+)?(?:[.:：\s(（]|$)", value)
    ):
        return "caption"
    if _STANDARD_SECTION_RE.fullmatch(value):
        return "section"
    if number == 1 and y < 0.24 * height and size > 1.17 * typical:
        return "title_candidate"
    if bold and len(value) < 150 and (
        re.match(r"^(\d+(\.\d+)*|[A-Z])\s+\S", value)
        or _ROMAN_HEADING_RE.match(value)
        or _CN_HEADING_RE.match(value)
        or _APPENDIX_HEADING_RE.match(value)
    ):
        return "section"
    if _EQ_NUM_ONLY_RE.fullmatch(value):
        return "equation_number_candidate"
    if size < 0.91 * typical and y > 0.64 * height and re.match(r"^(\d+|[*†‡])\s*\D", value):
        return "footnote_candidate"
    return "text"


def _clean_md_cell(val) -> str:
    if val is None:
        return ""
    text = str(val).replace("|", "\\|").strip()
    return "<br>".join(line.strip() for line in text.splitlines() if line.strip())


def _table_to_markdown(rows, header_rows=1) -> str:
    if not rows:
        return ""
    ncols = max((len(r) for r in rows), default=0)
    if ncols == 0:
        return ""
    norm = [
        [_clean_md_cell(r[c] if c < len(r) else "") for c in range(ncols)]
        for r in rows
    ]
    lines = ["| " + " | ".join(norm[0]) + " |", "| " + " | ".join(["---"] * ncols) + " |"]
    for row in norm[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _extract_page_tables(page, page_number: int):
    """Extract tables via PyMuPDF find_tables() with cell span & header metadata."""
    if not hasattr(page, "find_tables"):
        return [], []
    tables = []
    warnings = []
    try:
        finder = page.find_tables()
    except Exception as err:
        return [], [f"table_extract_error:{type(err).__name__}"]
    raw_tables = getattr(finder, "tables", None) or []
    for idx, t in enumerate(raw_tables, 1):
        try:
            grid = t.extract() or []
            row_objs = getattr(t, "rows", None) or []
            nrows = len(grid)
            ncols = max((len(r) for r in grid), default=0)
            if nrows == 0 or ncols == 0:
                continue
            # Estimate canonical row y-bounds and col x-bounds for exact span calculation.
            row_y = []
            for r_i in range(nrows):
                rb = getattr(row_objs[r_i], "bbox", None) if r_i < len(row_objs) else None
                if rb is not None:
                    row_y.append((float(rb[1]), float(rb[3])))
                else:
                    row_y.append(None)
            col_x = [None] * ncols
            for c_i in range(ncols):
                widths = []
                for r_i in range(min(nrows, len(row_objs))):
                    rcells = getattr(row_objs[r_i], "cells", None) or []
                    cb = rcells[c_i] if c_i < len(rcells) else None
                    if cb is not None:
                        widths.append((cb[2] - cb[0], float(cb[0]), float(cb[2])))
                if widths:
                    _, x0, x1 = min(widths, key=lambda item: item[0])
                    col_x[c_i] = (x0, x1)

            cells = []
            merged_count = 0
            for r_i in range(nrows):
                rcells = getattr(row_objs[r_i], "cells", None) if r_i < len(row_objs) else []
                for c_i in range(ncols):
                    val = grid[r_i][c_i] if c_i < len(grid[r_i]) else None
                    cb = rcells[c_i] if c_i < len(rcells) else None
                    if cb is None and val is None:
                        continue
                    colspan = 1
                    rowspan = 1
                    if cb is not None:
                        cx0, cy0, cx1, cy1 = [float(v) for v in cb]
                        # Count rightward covered slots inside [cx0, cx1]
                        c2 = c_i + 1
                        while c2 < ncols:
                            next_cb = rcells[c2] if c2 < len(rcells) else None
                            next_val = grid[r_i][c2] if c2 < len(grid[r_i]) else None
                            if next_cb is None and next_val is None and col_x[c2] is not None:
                                if col_x[c2][0] >= cx0 - 2.5 and col_x[c2][1] <= cx1 + 2.5:
                                    colspan += 1
                                    c2 += 1
                                    continue
                            break
                        # Count downward covered slots inside [cy0, cy1]
                        r2 = r_i + 1
                        while r2 < nrows:
                            r2_cells = getattr(row_objs[r2], "cells", None) if r2 < len(row_objs) else []
                            down_cb = r2_cells[c_i] if c_i < len(r2_cells) else None
                            down_val = grid[r2][c_i] if c_i < len(grid[r2]) else None
                            if down_cb is None and down_val is None and row_y[r2] is not None:
                                if row_y[r2][0] >= cy0 - 2.5 and row_y[r2][1] <= cy1 + 2.5:
                                    rowspan += 1
                                    r2 += 1
                                    continue
                            break
                        box_out = [round(cx0, 2), round(cy0, 2), round(cx1, 2), round(cy1, 2)]
                    else:
                        box_out = None
                    if colspan > 1 or rowspan > 1:
                        merged_count += 1
                    cells.append(
                        {
                            "row": r_i,
                            "col": c_i,
                            "rowspan": rowspan,
                            "colspan": colspan,
                            "text": "" if val is None else str(val),
                            "bbox": box_out,
                        }
                    )

            header_obj = getattr(t, "header", None)
            header_names = list(getattr(header_obj, "names", []) or []) if header_obj else []
            hb = getattr(header_obj, "bbox", None) if header_obj else None
            header_bbox = [round(float(v), 2) for v in hb] if hb is not None else None
            header_external = bool(getattr(header_obj, "external", False)) if header_obj else False
            # Detect multi-row header when row 0 has horizontal spans covering sub-headers in row 1
            header_rows = 1 if nrows >= 1 else 0
            if nrows >= 2 and any(c["row"] == 0 and c["colspan"] > 1 for c in cells):
                row1_vals = [str(v or "").strip() for v in grid[1]]
                if row1_vals and not any(re.fullmatch(r"[-+]?\d+(?:\.\d+)?%?", v) for v in row1_vals if v):
                    header_rows = 2

            tid = f"p{page_number}.t{idx}"
            tables.append(
                {
                    "id": tid,
                    "page": page_number,
                    "bbox": [round(float(v), 2) for v in t.bbox],
                    "row_count": nrows,
                    "col_count": ncols,
                    "header_rows": header_rows,
                    "header_names": header_names,
                    "header_bbox": header_bbox,
                    "header_external": header_external,
                    "merged_cells_count": merged_count,
                    "rows": grid,
                    "cells": cells,
                    "markdown": _table_to_markdown(grid, header_rows),
                }
            )
            if merged_count > 0:
                warnings.append(f"table_has_merged_cells:{tid}")
        except Exception as err:
            warnings.append(f"table_parse_error:p{page_number}.t{idx}:{type(err).__name__}")
    return tables, warnings


def parse_page(page, pdf, *, extract_tables: bool = True, table_budget_exceeded: bool = False):
    number = page.number + 1
    data = page.get_text("dict", flags=pdf.TEXTFLAGS_TEXT, sort=False)
    width, height = data["width"], data["height"]
    sizes = [
        s["size"]
        for b in data["blocks"]
        for line in b.get("lines", [])
        for s in line["spans"]
        if len(s["text"]) >= 6
    ]
    typical = median(sizes) if sizes else 10
    blocks = []
    flags = []
    for block in data["blocks"]:
        bid = f"p{number}.b{block['number']}"
        lines = []
        for j, line in enumerate(block.get("lines", []), 1):
            spans = [{k: s[k] for k in ("text", "bbox", "font", "size", "flags", "origin")} for s in line["spans"]]
            value = "".join(s["text"] for s in spans)
            name = f"{bid}.l{j}"
            if abs(line["dir"][1]) > 0.05 or line["dir"][0] < 0:
                flags.append("direction:" + name)
            if "\ufffd" in value or any(ord(c) < 32 and not c.isspace() for c in value):
                flags.append("inspect_encoding:" + name)
            if any(_is_pua(c) for c in value):
                flags.append("inspect_pua_glyph:" + name)
            lines.append(dict(id=name, box=line["bbox"], direction=line["dir"], text=value, spans=spans))
        if not lines:
            continue
        text = "\n".join(l["text"] for l in lines)
        spans = [s for l in lines for s in l["spans"]]
        size = median(s["size"] for s in spans) if spans else typical
        bold = any(s["flags"] & 16 for s in spans)
        box = block["bbox"]
        role = role_for(text, box, size, bold, width, height, typical, number)
        blocks.append(dict(id=bid, role=role, box=box, lines=lines, weight=sum(c.isalpha() for c in text)))
    if number == 1 and any(b["role"] == "title_candidate" for b in blocks):
        abstract = next(
            (
                b
                for b in blocks
                if b["role"] == "section" and b["lines"][0]["text"].strip().lower().rstrip(":：") in {"abstract", "摘要"}
            ),
            None,
        )
        if abstract:
            for b in blocks:
                if b["role"] == "text" and b["box"][3] <= abstract["box"][1] and b["box"][1] < height * 0.35:
                    b["role"] = "byline_candidate"
    layout = order(blocks, width, height)
    layout["review"].extend(flags)
    if page.rotation:
        layout["review"].append("page_rotation")
    images = [
        {"pixel_width": img["width"], "pixel_height": img["height"], "box": img["bbox"]}
        for img in page.get_image_info()
    ]
    if images:
        layout["review"].append("inspect_images_and_captions")
    body_chars = sum(
        len(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]", l["text"]))
        for b in blocks
        for l in b["lines"]
    )
    page_area = max(float(width) * float(height), 1.0)
    max_img_ratio = (
        max(
            max(0.0, img["box"][2] - img["box"][0]) * max(0.0, img["box"][3] - img["box"][1]) / page_area
            for img in images
        )
        if images
        else 0.0
    )
    scanned_candidate = (body_chars < 30 and max_img_ratio >= 0.45) or (not blocks and bool(images))
    if scanned_candidate:
        layout["review"].append("scanned_page_candidate")
    if not extract_tables:
        tables, table_warnings = [], []
        if table_budget_exceeded:
            table_warnings.append("table_extract_budget_exceeded")
    elif scanned_candidate:
        tables, table_warnings = [], []
    else:
        tables, table_warnings = _extract_page_tables(page, number)
    layout["review"].extend(table_warnings)
    return dict(
        page=number,
        width=width,
        height=height,
        rotation=page.rotation,
        blocks=blocks,
        images=images,
        tables=tables,
        scanned_candidate=scanned_candidate,
        **layout,
    )


def from_poppler(raw):
    """Read trusted pdftotext -bbox-layout XHTML. Offending control characters stay traceable."""
    replacements = []

    def mark(match):
        replacements.append([match.start(), match[0][0]])
        return "\ufffd".encode("utf8")

    clean = re.sub(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]", mark, raw)
    if b"<!ENTITY" in clean:
        raise ValueError("Entity declarations not accepted")
    root = ET.fromstring(clean)
    report = dict(
        reader="pdftotext -bbox-layout",
        xhtml_sha256=sha256(raw).hexdigest(),
        replaced_control_bytes=replacements,
        pages=[],
    )

    def box(node):
        return [float(node.attrib[k]) for k in ("xMin", "yMin", "xMax", "yMax")]

    for i, page in enumerate(root.iterfind(".//{*}page"), 1):
        width, height = float(page.attrib["width"]), float(page.attrib["height"])
        blocks = []
        heights = [box(line)[3] - box(line)[1] for line in page.iterfind(".//{*}line")]
        typical = median(heights) if heights else 10
        flags = []
        for j, block in enumerate(page.iterfind(".//{*}block")):
            bid = f"p{i}.b{j}"
            lines = []
            for k, line in enumerate(block.iterfind("{*}line"), 1):
                words = [dict(text=w.text or "", bbox=box(w)) for w in line.iterfind("{*}word")]
                value = " ".join(w["text"] for w in words)
                name = f"{bid}.l{k}"
                if "\ufffd" in value:
                    flags.append("inspect_encoding:" + name)
                if any(_is_pua(c) for c in value):
                    flags.append("inspect_pua_glyph:" + name)
                lines.append(dict(id=name, box=box(line), text=value, words=words))
            if not lines:
                flags.append("empty_block:" + bid)
                continue
            text = "\n".join(l["text"] for l in lines)
            size = median(l["box"][3] - l["box"][1] for l in lines)
            role = role_for(text, box(block), size, size > 1.05 * typical, width, height, typical, i)
            blocks.append(dict(id=bid, role=role, box=box(block), lines=lines, weight=sum(c.isalpha() for c in text)))
        if i == 1:
            abstract = next(
                (
                    b
                    for b in blocks
                    if b["role"] == "section"
                    and b["lines"][0]["text"].strip().lower().rstrip(":：") in {"abstract", "摘要"}
                ),
                None,
            )
            if abstract:
                for b in blocks:
                    if b["role"] == "text" and b["box"][3] <= abstract["box"][1] and b["box"][1] < height * 0.35:
                        b["role"] = "byline_candidate"
        layout = order(blocks, width, height)
        layout["review"].extend(flags)
        report["pages"].append(dict(page=i, width=width, height=height, blocks=blocks, **layout))
    if not report["pages"]:
        raise ValueError("No pages in Poppler XML")
    report.update(
        page_count=len(report["pages"]),
        status="partial" if replacements or any(p["review"] for p in report["pages"]) else "text_extracted",
    )
    report["structure"] = build_structured(report)
    return report


def _parse_heading(role: str, raw_text: str):
    """Classify a heading/front-matter block into (kind, number, level, title)."""
    clean = " ".join(raw_text.split())
    if role == "title_candidate":
        return "title", None, 0, clean
    if role == "byline_candidate":
        return "byline", None, 0, clean
    low = clean.lower().rstrip(":：.")
    if low in {"abstract", "摘要"}:
        return "abstract", None, 1, clean
    if low in {"references", "bibliography", "参考文献"}:
        return "references", None, 1, clean
    if low in {"acknowledgments", "acknowledgements", "acknowledgment", "acknowledgement", "致谢"}:
        return "acknowledgments", None, 1, clean
    m_num = re.match(r"^(\d+(?:\.\d+)*)\.?\s+(.+)$", clean)
    if m_num:
        num = m_num.group(1)
        level = len(num.split("."))
        return "heading", num, level, clean
    m_app = re.match(r"^(?:Appendix|附录)\s+([A-Z\d]+(?:\.\d+)*)\b", clean, re.I)
    if m_app:
        num = m_app.group(1)
        level = 1 + num.count(".")
        return "appendix", num, level, clean
    m_alpha = re.match(r"^([A-Z](?:\.\d+)*)\.?\s+(\S.+)$", clean)
    if m_alpha and role == "section":
        num = m_alpha.group(1)
        level = 1 + num.count(".")
        return "appendix", num, level, clean
    m_rom = _ROMAN_HEADING_RE.match(clean)
    if m_rom:
        return "heading", m_rom.group(1), 1, clean
    m_cn = _CN_HEADING_RE.match(clean)
    if m_cn:
        level = 2 if clean.startswith("（") else 1
        return "heading", m_cn.group(0).strip(), level, clean
    return "heading", None, 1, clean


def _norm_caption_kind(prefix: str) -> str:
    low = prefix.lower().rstrip(".")
    if low in {"table", "tab", "表", "续表"}:
        return "table"
    if low in {"figure", "fig", "图"}:
        return "figure"
    if low in {"algorithm", "alg", "算法"}:
        return "algorithm"
    return "other"


def _vertical_overlap(b1, b2) -> float:
    return min(b1[3], b2[3]) - max(b1[1], b2[1])


def _normalize_row_signature(row) -> list[str]:
    return [" ".join(str(c or "").split()).lower() for c in row]


def _extract_line_math_cues(line):
    """Detect math fonts, Unicode operators/Greek, sub/superscript geometry, and ambiguous glyphs."""
    text = line["text"]
    cues = []
    reasons = []
    math_fonts = set()
    spans = line.get("spans") or []
    sizes = [s["size"] for s in spans if s.get("text", "").strip()]
    med_size = median(sizes) if sizes else None
    baselines = [s["origin"][1] for s in spans if s.get("origin") and s.get("text", "").strip()]
    med_base = median(baselines) if baselines else None

    for s in spans:
        font = s.get("font") or ""
        stext = s.get("text") or ""
        if _MATH_FONT_RE.search(font):
            math_fonts.add(font)
        if re.search(r"\bsymbol\b", font, re.I) and any("A" <= ch <= "z" or ch in "£³±´" for ch in stext):
            reasons.append("symbol_font_encoding")
        if med_size and med_base is not None and s.get("origin") and stext.strip():
            if s["size"] < med_size * 0.84 and abs(s["origin"][1] - med_base) > med_size * 0.14:
                if "sub_superscript_geometry" not in cues:
                    cues.append("sub_superscript_geometry")

    if math_fonts:
        cues.append("math_font")
    if _GREEK_OR_OP_RE.search(text):
        cues.append("greek_or_operator")
    if "−" in text:
        cues.append("unicode_minus")
    if re.search(r"[=<>≤≥≈≠∝]", text) and re.search(r"[A-Za-z\u0370-\u03ff]\s*[=<>≤≥≈≠]\s*[-+−\dA-Za-z(\u0370-\u03ff]", text):
        cues.append("equation_relation")
    if "\ufffd" in text:
        reasons.append("replacement_char")
    if any(_is_pua(ch) for ch in text):
        reasons.append("pua_glyph")
    if "sub_superscript_geometry" in cues:
        reasons.append("sub_superscript_geometry")
    if math_fonts and len(text.strip()) <= 120:
        reasons.append("math_font_verify")

    return sorted(math_fonts), cues, sorted(set(reasons))


def build_structured(report: dict) -> dict:
    """Build traceable document outline, captions, tables (with cross-page links),
    equations/math spans, footnotes, references, dehyphenation hints, and self-checks."""
    pages = report.get("pages") or []
    outline = []
    captions = []
    all_tables = []
    equations = []
    footnotes = []
    dehyphenations = []
    glyph_warnings = []
    references_section = None
    reference_entries = []

    sec_stack = []  # list of (level, section_id)
    current_sec = None
    in_references = False
    sec_seq = 0
    cap_seq = 0
    eq_seq = 0
    fn_seq = 0

    mentioned_figures = set()
    mentioned_tables = set()
    mentioned_equations = set()
    mentioned_sections = set()
    layout_methods = Counter()
    scanned_pages = []
    zero_text_pages = []
    rotated_pages = []
    uncertain_order_pages = []
    reading_order_ok = True

    for page in pages:
        pnum = page["page"]
        pwidth = page.get("width", 600.0)
        pheight = page.get("height", 800.0)
        blocks_by_id = {b["id"]: b for b in page.get("blocks", [])}
        reading_ids = page.get("reading_order", [])
        margin_ids = page.get("margins", [])
        if Counter(reading_ids + margin_ids) != Counter(blocks_by_id.keys()):
            reading_order_ok = False
        layout_methods[page.get("method", "unknown")] += 1
        if page.get("scanned_candidate"):
            scanned_pages.append(pnum)
        if not page.get("blocks") or "no_readable_body" in page.get("review", []):
            zero_text_pages.append(pnum)
        if page.get("rotation"):
            rotated_pages.append(pnum)
        if page.get("method") == "native_uncertain":
            uncertain_order_pages.append(pnum)

        page_captions = []
        eq_num_blocks = []
        paired_block_ids = set()

        # First pass over reading_order blocks on this page
        ordered_blocks = [blocks_by_id[bid] for bid in reading_ids if bid in blocks_by_id]
        for b in ordered_blocks:
            btext = "\n".join(l["text"] for l in b["lines"])
            bclean = " ".join(btext.split())
            role = b["role"]

            # Glyph & encoding audit across lines
            for line in b["lines"]:
                ltext = line["text"]
                bad_codes = sorted({f"U+{ord(ch):04X}" for ch in ltext if ch == "\ufffd" or (ord(ch) < 32 and not ch.isspace())})
                if bad_codes:
                    glyph_warnings.append(
                        {
                            "page": pnum,
                            "line_id": line["id"],
                            "kind": "replacement_or_control",
                            "codes": bad_codes,
                            "snippet": ltext[:120],
                        }
                    )
                pua_codes = sorted({f"U+{ord(ch):04X}" for ch in ltext if _is_pua(ch)})
                if pua_codes:
                    glyph_warnings.append(
                        {
                            "page": pnum,
                            "line_id": line["id"],
                            "kind": "pua_glyph",
                            "codes": pua_codes,
                            "snippet": ltext[:120],
                        }
                    )

            # Dehyphenation suggestions within block (strictly non-destructive)
            lines = b["lines"]
            for idx in range(len(lines) - 1):
                cur_t = lines[idx]["text"].rstrip()
                nxt_t = lines[idx + 1]["text"].lstrip()
                m1 = re.search(r"([A-Za-z]{2,})-$", cur_t)
                m2 = re.match(r"^([a-z]{2,})\b", nxt_t)
                if m1 and m2 and not cur_t.endswith("--"):
                    left_part, right_part = m1.group(1), m2.group(1)
                    conf = "review_compound" if left_part.lower() in _HYPHEN_COMPOUND_PREFIXES else "high"
                    dehyphenations.append(
                        {
                            "page": pnum,
                            "block_id": b["id"],
                            "line_id": lines[idx]["id"],
                            "next_line_id": lines[idx + 1]["id"],
                            "raw_pair": f"{left_part}-\n{right_part}",
                            "suggested": f"{left_part}{right_part}",
                            "confidence": conf,
                        }
                    )

            # Cross-reference extraction from prose
            if role in {"text", "footnote_candidate", "caption"}:
                for m in _CROSSREF_RE.finditer(bclean):
                    if m.group(1):
                        kw = m.group(1).lower().rstrip("s.")
                        num = m.group(2)
                        if kw in {"figure", "fig"}:
                            mentioned_figures.add(f"Figure {num}")
                        elif kw in {"table", "tab"}:
                            mentioned_tables.add(f"Table {num}")
                        elif kw in {"equation", "eq"}:
                            mentioned_equations.add(f"({num})")
                        elif kw in {"section", "sec"}:
                            mentioned_sections.add(num)
                    elif m.group(3):
                        kw, num = m.group(3), m.group(4)
                        if kw == "图":
                            mentioned_figures.add(f"图 {num}")
                        elif kw == "表":
                            mentioned_tables.add(f"表 {num}")
                        elif kw == "公式":
                            mentioned_equations.add(f"({num})")

            # Section outline & hierarchy
            if role in {"title_candidate", "byline_candidate", "section"}:
                kind, num, level, title = _parse_heading(role, btext)
                sec_seq += 1
                sid = f"s{sec_seq}"
                parent_id = None
                if level >= 1:
                    while sec_stack and sec_stack[-1][0] >= level:
                        sec_stack.pop()
                    parent_id = sec_stack[-1][1] if sec_stack else None
                    sec_stack.append((level, sid))
                sec_entry = {
                    "id": sid,
                    "kind": kind,
                    "number": num,
                    "level": level,
                    "title": title,
                    "raw_text": btext,
                    "page": pnum,
                    "block_id": b["id"],
                    "bbox": [round(float(v), 2) for v in b["box"]],
                    "parent_id": parent_id,
                    "block_ids": [],
                }
                outline.append(sec_entry)
                current_sec = sec_entry
                if kind == "references":
                    in_references = True
                    references_section = {
                        "section_id": sid,
                        "start_page": pnum,
                        "start_block_id": b["id"],
                    }
                elif kind in {"appendix", "acknowledgments"} or (kind == "heading" and level == 1):
                    in_references = False
            else:
                if current_sec is not None:
                    current_sec["block_ids"].append(b["id"])
                if in_references and role == "text" and bclean:
                    numbered_lines = [l for l in b["lines"] if re.match(r"^\s*\[\d+\]\s+\S", l["text"])]
                    if len(numbered_lines) > 1:
                        for nl in numbered_lines:
                            lt = " ".join(nl["text"].split())
                            m_ref = re.match(r"^(\[\d+\])\s+", lt)
                            reference_entries.append(
                                {
                                    "index": len(reference_entries) + 1,
                                    "label": m_ref.group(1) if m_ref else None,
                                    "page": pnum,
                                    "block_id": b["id"],
                                    "line_id": nl["id"],
                                    "bbox": [round(float(v), 2) for v in nl["box"]],
                                    "text_preview": lt[:160],
                                }
                            )
                    else:
                        m_ref = re.match(r"^(\[\d+\]|\d+\.)\s+", bclean)
                        reference_entries.append(
                            {
                                "index": len(reference_entries) + 1,
                                "label": m_ref.group(1) if m_ref else None,
                                "page": pnum,
                                "block_id": b["id"],
                                "bbox": [round(float(v), 2) for v in b["box"]],
                                "text_preview": bclean[:160],
                            }
                        )

            # Captions
            if role == "caption":
                cap_seq += 1
                m_cap = _CAPTION_RE.match(bclean)
                prefix = m_cap.group(1) if m_cap else "Other"
                num = m_cap.group(2) if m_cap else None
                kind = _norm_caption_kind(prefix)
                continued = bool(_CONTINUED_RE.search(bclean))
                if kind == "table":
                    label = f"{'表' if prefix in {'表', '续表'} else 'Table'} {num}".strip() if num else prefix
                elif kind == "figure":
                    label = f"{'图' if prefix == '图' else 'Figure'} {num}".strip() if num else prefix
                elif kind == "algorithm":
                    label = f"{'算法' if prefix == '算法' else 'Algorithm'} {num}".strip() if num else prefix
                else:
                    label = f"{prefix} {num}".strip() if num else prefix
                linked_imgs = []
                if kind == "figure" and page.get("images"):
                    for img in page["images"]:
                        ib = img["box"]
                        vdist = min(abs(b["box"][1] - ib[3]), abs(ib[1] - b["box"][3]))
                        if vdist < pheight * 0.25:
                            linked_imgs.append([round(float(v), 2) for v in ib])
                cap_entry = {
                    "id": f"c{cap_seq}",
                    "kind": kind,
                    "label": label,
                    "number": num,
                    "continued": continued,
                    "text": bclean,
                    "page": pnum,
                    "block_id": b["id"],
                    "bbox": [round(float(v), 2) for v in b["box"]],
                    "linked_image_boxes": linked_imgs,
                }
                captions.append(cap_entry)
                page_captions.append(cap_entry)

            # Footnotes
            if role == "footnote_candidate":
                fn_seq += 1
                m_fn = re.match(r"^(\d+|[*†‡])\s*", bclean)
                footnotes.append(
                    {
                        "id": f"fn{fn_seq}",
                        "marker": m_fn.group(1) if m_fn else None,
                        "page": pnum,
                        "block_id": b["id"],
                        "bbox": [round(float(v), 2) for v in b["box"]],
                        "text": bclean,
                    }
                )

            # Collect standalone equation numbers for pairing
            if role == "equation_number_candidate":
                eq_num_blocks.append(b)

        # Pair standalone equation numbers with horizontally aligned formula blocks
        for eq_nb in eq_num_blocks:
            eq_num_str = " ".join(l["text"] for l in eq_nb["lines"]).strip()
            best_target = None
            best_score = -1.0
            for cand in ordered_blocks:
                if cand["id"] == eq_nb["id"] or cand["role"] in {"caption", "section", "title_candidate", "byline_candidate"}:
                    continue
                ov = _vertical_overlap(eq_nb["box"], cand["box"])
                if ov > 0 and (cand["box"][2] <= eq_nb["box"][0] + 15 or cand["box"][0] >= eq_nb["box"][2] - 15):
                    if ov > best_score:
                        best_score = ov
                        best_target = cand
            target = best_target or eq_nb
            paired_block_ids.add(target["id"])
            paired_block_ids.add(eq_nb["id"])
            eq_seq += 1
            raw_t = "\n".join(l["text"] for l in target["lines"])
            all_fonts = set()
            all_cues = ["equation_number"]
            all_reasons = []
            for line in target["lines"]:
                mf, cues, reasons = _extract_line_math_cues(line)
                all_fonts.update(mf)
                for c in cues:
                    if c not in all_cues:
                        all_cues.append(c)
                all_reasons.extend(reasons)
            if target is eq_nb:
                all_reasons.append("equation_body_not_paired")
            union_box = [
                round(float(min(target["box"][0], eq_nb["box"][0])), 2),
                round(float(min(target["box"][1], eq_nb["box"][1])), 2),
                round(float(max(target["box"][2], eq_nb["box"][2])), 2),
                round(float(max(target["box"][3], eq_nb["box"][3])), 2),
            ]
            equations.append(
                {
                    "id": f"eq{eq_seq}",
                    "kind": "display_equation",
                    "equation_number": eq_num_str,
                    "page": pnum,
                    "block_id": target["id"],
                    "number_block_id": eq_nb["id"],
                    "line_ids": [l["id"] for l in target["lines"]],
                    "bbox": union_box,
                    "raw_text": raw_t,
                    "math_fonts": sorted(all_fonts),
                    "cues": all_cues,
                    "needs_visual_check": bool(all_reasons),
                    "visual_check_reasons": sorted(set(all_reasons)),
                }
            )

        # Detect inline-numbered equations & math-heavy lines on unpaired blocks
        for b in ordered_blocks:
            if b["id"] in paired_block_ids or b["role"] in {"caption", "folio", "running_matter", "title_candidate", "byline_candidate"}:
                continue
            for line in b["lines"]:
                ltext = line["text"].strip()
                if not ltext:
                    continue
                mf, cues, reasons = _extract_line_math_cues(line)
                m_trail = _EQ_NUM_TRAIL_RE.search(ltext)
                eq_num = None
                if m_trail and len(ltext) > len(m_trail.group(1)) + 2:
                    # Ensure trailing (N) is likely an equation tag (has math cues or short display line)
                    if cues or len(ltext) < 95:
                        eq_num = m_trail.group(1).strip()
                        if "equation_number" not in cues:
                            cues.append("equation_number")
                is_display = bool(eq_num) or (
                    len(ltext) < 110
                    and ("equation_relation" in cues)
                    and ("math_font" in cues or "greek_or_operator" in cues)
                )
                is_math_line = bool(mf) or (
                    "greek_or_operator" in cues and ("equation_relation" in cues or "sub_superscript_geometry" in cues)
                )
                if is_display or is_math_line:
                    eq_seq += 1
                    equations.append(
                        {
                            "id": f"eq{eq_seq}",
                            "kind": "display_equation" if is_display else "math_line",
                            "equation_number": eq_num,
                            "page": pnum,
                            "block_id": b["id"],
                            "line_ids": [line["id"]],
                            "bbox": [round(float(v), 2) for v in line["box"]],
                            "raw_text": line["text"],
                            "math_fonts": mf,
                            "cues": cues,
                            "needs_visual_check": bool(reasons),
                            "visual_check_reasons": reasons,
                        }
                    )

        # Link page tables to nearest table captions on the same page
        page_table_caps = [c for c in page_captions if c["kind"] == "table"]
        used_caps = set()
        for tbl in page.get("tables", []):
            tb = tbl["bbox"]
            best_cap = None
            best_dist = float("inf")
            for cap in page_table_caps:
                if cap["id"] in used_caps:
                    continue
                cb = cap["bbox"]
                # Prefer caption just above or just below the table
                dist = min(abs(tb[1] - cb[3]), abs(cb[1] - tb[3]))
                if dist < pheight * 0.22 and dist < best_dist:
                    best_dist = dist
                    best_cap = cap
            if best_cap:
                used_caps.add(best_cap["id"])
            t_copy = dict(tbl)
            t_copy.update(
                caption_id=best_cap["id"] if best_cap else None,
                caption_label=best_cap["label"] if best_cap else None,
                caption_text=best_cap["text"] if best_cap else None,
                caption_block_id=best_cap["block_id"] if best_cap else None,
                caption_continued=best_cap["continued"] if best_cap else False,
                continuation_of=None,
                continuation_reason=None,
                repeated_header=False,
            )
            all_tables.append(t_copy)

    # Detect cross-page continued tables among extracted tables
    pages_by_num = {p["page"]: p for p in pages}
    continued_groups = []
    table_by_id = {t["id"]: t for t in all_tables}
    for idx, tbl in enumerate(all_tables):
        if idx == 0:
            continue
        prev = all_tables[idx - 1]
        if tbl["page"] != prev["page"] + 1:
            continue
        prev_h = pages_by_num.get(prev["page"], {}).get("height", 800.0)
        cur_h = pages_by_num.get(tbl["page"], {}).get("height", 800.0)
        same_cols = tbl["col_count"] == prev["col_count"] and tbl["col_count"] >= 2
        prev_hdr = _normalize_row_signature(prev["rows"][0]) if prev.get("rows") else []
        cur_hdr = _normalize_row_signature(tbl["rows"][0]) if tbl.get("rows") else []
        repeated_hdr = bool(prev_hdr and cur_hdr and prev_hdr == cur_hdr and any(prev_hdr))

        reason = None
        if tbl.get("caption_continued") and (
            not prev.get("caption_label") or not tbl.get("caption_label") or tbl["caption_label"] == prev["caption_label"]
        ):
            reason = "continued_caption"
        elif repeated_hdr and same_cols and not (
            tbl.get("caption_label") and prev.get("caption_label") and tbl["caption_label"] != prev["caption_label"]
        ):
            reason = "repeated_header"
        elif (
            same_cols
            and not tbl.get("caption_label")
            and prev["bbox"][3] > prev_h * 0.58
            and tbl["bbox"][1] < cur_h * 0.28
        ):
            reason = "geometry_and_columns"

        if reason:
            tbl["continuation_of"] = prev["id"]
            tbl["continuation_reason"] = reason
            tbl["repeated_header"] = repeated_hdr

    # Build continued_table_groups from extracted tables
    visited_cont = set()
    for tbl in all_tables:
        if tbl["continuation_of"] is None and tbl["id"] not in visited_cont:
            chain = [tbl]
            cur_id = tbl["id"]
            while True:
                nxt = next((t for t in all_tables if t["continuation_of"] == cur_id), None)
                if not nxt:
                    break
                chain.append(nxt)
                cur_id = nxt["id"]
            if len(chain) > 1:
                for item in chain:
                    visited_cont.add(item["id"])
                continued_groups.append(
                    {
                        "group_id": f"tg{len(continued_groups) + 1}",
                        "label": chain[0].get("caption_label") or chain[1].get("caption_label"),
                        "table_ids": [t["id"] for t in chain],
                        "pages": [t["page"] for t in chain],
                        "repeated_header_on_continuation": any(t["repeated_header"] for t in chain[1:]),
                        "source": "extracted_tables",
                    }
                )

    # Also detect caption-only continued tables (crucial when Poppler backend is used)
    extracted_cap_ids = {t["caption_id"] for t in all_tables if t.get("caption_id")}
    table_caps = [c for c in captions if c["kind"] == "table"]
    for idx, cap in enumerate(table_caps):
        if cap["continued"] and cap["id"] not in extracted_cap_ids:
            prior = next(
                (
                    c
                    for c in reversed(table_caps[:idx])
                    if c["page"] < cap["page"] and (not cap["number"] or c["number"] == cap["number"])
                ),
                None,
            )
            if prior:
                continued_groups.append(
                    {
                        "group_id": f"tg{len(continued_groups) + 1}",
                        "label": prior["label"] or cap["label"],
                        "caption_ids": [prior["id"], cap["id"]],
                        "pages": [prior["page"], cap["page"]],
                        "source": "caption_only",
                    }
                )

    # Unextracted table captions (e.g. Poppler backend or bitmap/borderless table)
    unextracted_tables = [
        {
            "caption_id": c["id"],
            "label": c["label"],
            "page": c["page"],
            "block_id": c["block_id"],
            "bbox": c["bbox"],
            "reason": "no_find_tables_match_inspect_render_or_blocks",
        }
        for c in table_caps
        if c["id"] not in extracted_cap_ids
    ]

    # Cross-reference completeness audit
    extracted_cap_labels = {c["label"].lower() for c in captions if c.get("label")}
    missing_refs = []
    for ref in sorted(mentioned_figures | mentioned_tables):
        if ref.lower() not in extracted_cap_labels:
            missing_refs.append(ref)

    flagged_pages = sorted(
        set(scanned_pages)
        | set(zero_text_pages)
        | set(rotated_pages)
        | set(uncertain_order_pages)
        | {w["page"] for w in glyph_warnings}
        | {e["page"] for e in equations if e["needs_visual_check"]}
        | {u["page"] for u in unextracted_tables}
    )

    if references_section is not None:
        references_section["entry_count_estimate"] = len(reference_entries)
        references_section["entries"] = reference_entries

    missing_pages = [err["page"] for err in report.get("extract_errors", []) if "page" in err]

    return {
        "document_meta": {
            "filename": report.get("filename"),
            "sha256": report.get("sha256"),
            "reader": report.get("reader"),
            "status": report.get("status"),
            "page_count": report.get("page_count", len(pages)),
            "bookmarks": report.get("bookmarks", []),
            "reason": report.get("reason"),
        },
        "outline": outline,
        "captions": captions,
        "tables": all_tables,
        "continued_table_groups": continued_groups,
        "equations": equations,
        "footnotes": footnotes,
        "references": references_section,
        "dehyphenation_suggestions": dehyphenations,
        "cross_references": {
            "mentioned_figures": sorted(mentioned_figures),
            "mentioned_tables": sorted(mentioned_tables),
            "mentioned_equations": sorted(mentioned_equations),
            "mentioned_sections": sorted(mentioned_sections),
            "referenced_but_missing_captions": missing_refs,
        },
        "self_check": {
            "access_status": report.get("status"),
            "page_count": report.get("page_count", len(pages)),
            "extracted_page_count": len(pages),
            "missing_pages": missing_pages,
            "scanned_pages": scanned_pages,
            "zero_text_pages": zero_text_pages,
            "rotated_pages": rotated_pages,
            "uncertain_order_pages": uncertain_order_pages,
            "layout_methods": dict(layout_methods),
            "reading_order_blocks_preserved": reading_order_ok,
            "counts": {
                "sections": len(outline),
                "captions": len(captions),
                "tables": len(all_tables),
                "continued_table_groups": len(continued_groups),
                "unextracted_table_captions": len(unextracted_tables),
                "equations": len(equations),
                "equations_needing_visual_check": sum(1 for e in equations if e["needs_visual_check"]),
                "footnotes": len(footnotes),
                "reference_entries": len(reference_entries),
                "glyph_warnings": len(glyph_warnings),
                "replaced_control_bytes": len(report.get("replaced_control_bytes", [])),
                "dehyphenation_suggestions": len(dehyphenations),
            },
            "unextracted_tables": unextracted_tables,
            "glyph_warnings": glyph_warnings,
            "flagged_pages": flagged_pages,
        },
    }


def render_pages(pdf_path: Path, page_numbers: list[int], out_dir: Path, dpi: int = 150, max_pages: int = 12) -> dict:
    """Render selected 1-based PDF pages to PNGs via PyMuPDF for visual verification."""
    try:
        import pymupdf as pdf
    except ImportError:
        return {"status": "unavailable", "reason": "PyMuPDF is required to render page images", "rendered": []}
    out_dir.mkdir(parents=True, exist_ok=True)
    rendered = []
    selected = sorted(set(p for p in page_numbers if p >= 1))[:max_pages]
    try:
        with pdf.open(pdf_path, filetype="pdf") as doc:
            if doc.needs_pass or not doc.permissions & pdf.PDF_PERM_COPY:
                return {"status": "restricted", "reason": "No access to render restricted PDF", "rendered": []}
            for pnum in selected:
                if pnum > len(doc):
                    continue
                target = out_dir / f"page_{pnum:03d}.png"
                if target.exists():
                    continue
                pix = doc[pnum - 1].get_pixmap(dpi=dpi)
                pix.save(str(target))
                rendered.append(
                    {
                        "page": pnum,
                        "path": target.name,
                        "width_px": pix.width,
                        "height_px": pix.height,
                        "dpi": dpi,
                    }
                )
    except Exception as err:
        return {"status": "error", "reason": str(err), "rendered": rendered}
    return {
        "status": "ok",
        "rendered": rendered,
        "truncated_from": len(set(page_numbers)) if len(set(page_numbers)) > max_pages else 0,
    }


def preflight(info):
    if info.returncode:
        return "restricted" if b"password" in info.stderr.lower() else "unreadable"
    match = re.search(rb"(?im)^Encrypted:\s*(yes|no)\b([^\r\n]*)", info.stdout)
    if not match:
        return "unverified_permissions"
    if match[1].lower() == b"no" or re.search(rb"(?i)\bcopy:\s*yes\b", match[2]):
        return None
    return "restricted"


def _apply_repeating_chrome(pages: list[dict]) -> list[str]:
    """Tag repeating top/bottom margin lines across >=3 pages as running_matter and re-order affected pages."""
    if len(pages) < 3:
        return []
    band_pages: dict[str, set[int]] = {}
    band_samples: dict[str, str] = {}
    candidates: list[tuple[int, dict, str]] = []
    for p_idx, page in enumerate(pages):
        ph = float(page.get("height") or 0.0)
        if ph <= 0:
            continue
        for b in page.get("blocks", []):
            if b.get("role") in {"folio", "running_matter", "caption", "section", "title_candidate", "byline_candidate"}:
                continue
            box = b.get("box")
            lines = b.get("lines") or []
            if not box or not lines or len(lines) > 2:
                continue
            if box[3] <= ph * 0.09 or box[1] >= ph * 0.90:
                raw_first = " ".join(lines[0].get("text", "").split())
                if len(raw_first) < 6 or len(raw_first) > 140:
                    continue
                norm = re.sub(r"\d+", "#", raw_first).strip().lower()
                band_pages.setdefault(norm, set()).add(page["page"])
                band_samples.setdefault(norm, raw_first)
                candidates.append((p_idx, b, norm))
    repeating = {k for k, pset in band_pages.items() if len(pset) >= 3}
    if not repeating:
        return []
    touched_pages: set[int] = set()
    for p_idx, b, norm in candidates:
        if norm in repeating:
            b["role"] = "running_matter"
            touched_pages.add(p_idx)
    for p_idx in sorted(touched_pages):
        page = pages[p_idx]
        prev_review = [r for r in page.get("review", []) if r != "no_readable_body"]
        new_layout = order(page["blocks"], page["width"], page["height"])
        # Preserve non-layout flags (direction, encoding, rotation, images, scanned, tables)
        merged_review = list(new_layout["review"])
        for r in prev_review:
            if r not in merged_review:
                merged_review.append(r)
        new_layout["review"] = merged_review
        page.update(new_layout)
        # Re-evaluate scanned_candidate excluding margin/running_matter blocks
        if page.get("images") and not page.get("scanned_candidate"):
            reading_set = set(page.get("reading_order") or [])
            body_chars = sum(
                len(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]", l["text"]))
                for b in page["blocks"]
                if b["id"] in reading_set
                for l in b["lines"]
            )
            page_area = max(float(page["width"]) * float(page["height"]), 1.0)
            max_img_ratio = max(
                max(0.0, img["box"][2] - img["box"][0]) * max(0.0, img["box"][3] - img["box"][1]) / page_area
                for img in page["images"]
            )
            if (body_chars < 30 and max_img_ratio >= 0.45) or not reading_set:
                page["scanned_candidate"] = True
                if "scanned_page_candidate" not in page["review"]:
                    page["review"].append("scanned_page_candidate")
    return sorted(band_samples[k] for k in repeating)


def extract(path, engine="auto", time_budget: float | None = None):
    path = Path(path)
    started = time.monotonic()
    if engine != "pymupdf" and shutil.which("pdftotext") and shutil.which("pdfinfo"):
        try:
            info = subprocess.run(["pdfinfo", str(path.resolve())], capture_output=True, timeout=45)
            state = preflight(info)
            if state:
                return dict(status=state, pages=[], reason="Check file readability and permission to copy.")
            proc = subprocess.run(
                ["pdftotext", "-bbox-layout", "-enc", "UTF-8", str(path.resolve()), "-"],
                capture_output=True,
                timeout=180,
            )
            if proc.returncode:
                return dict(
                    status="restricted" if proc.returncode == 3 else "unreadable",
                    pages=[],
                    reason=proc.stderr.decode("utf8", "replace")[:400],
                )
            result = from_poppler(proc.stdout)
            repeating_chrome = _apply_repeating_chrome(result["pages"])
            result.update(filename=path.name, sha256=sha256(path.read_bytes()).hexdigest())
            if repeating_chrome:
                result["repeating_chrome"] = repeating_chrome
            if proc.stderr:
                result.update(status="partial", reader_warnings=proc.stderr.decode("utf8", "replace")[:600])
            result["structure"] = build_structured(result)
            return result
        except (OSError, ValueError, ET.ParseError, subprocess.TimeoutExpired, KeyError) as err:
            return dict(status="unreadable", reason=str(err), pages=[])
    if engine == "poppler":
        return dict(status="unavailable", reason="Poppler pdftotext and pdfinfo are needed", pages=[])
    try:
        import pymupdf as pdf
    except ImportError:
        return {"status": "unavailable", "reason": "Install Poppler pdftotext or PyMuPDF", "pages": []}
    report = dict(
        filename=path.name,
        sha256=sha256(path.read_bytes()).hexdigest(),
        pages=[],
        reader=pdf.VersionBind,
        extract_errors=[],
    )
    try:
        with pdf.open(path, filetype="pdf") as doc:
            if doc.needs_pass or not doc.permissions & pdf.PDF_PERM_COPY:
                return dict(report, status="restricted", reason="No access to text. Request an authorized copy.")
            report.update(page_count=len(doc), bookmarks=doc.get_toc())
            for page in doc:
                try:
                    over_budget = time_budget is not None and (time.monotonic() - started) > time_budget
                    report["pages"].append(
                        parse_page(page, pdf, extract_tables=not over_budget, table_budget_exceeded=over_budget)
                    )
                except (RuntimeError, ValueError, KeyError, IndexError) as error:
                    report["extract_errors"].append({"page": page.number + 1, "error": str(error)})
    except (RuntimeError, ValueError, pdf.FileDataError) as error:
        return dict(report, status="partial" if report["pages"] else "unreadable", reason=str(error))
    repeating_chrome = _apply_repeating_chrome(report["pages"])
    if repeating_chrome:
        report["repeating_chrome"] = repeating_chrome
    report["status"] = (
        "partial"
        if report["extract_errors"] or not report["pages"] or any(p["review"] for p in report["pages"])
        else "text_extracted"
    )
    report["structure"] = build_structured(report)
    return report


def compact_summary(structured: dict, repeating_chrome: list[str] | None = None) -> dict:
    """Context-safe digest of structured extraction for fast Agent consumption."""
    return {
        "document_meta": structured.get("document_meta", {}),
        "self_check": {
            k: v
            for k, v in (structured.get("self_check") or {}).items()
            if k not in {"glyph_warnings", "unextracted_tables"}
        },
        "repeating_chrome": repeating_chrome or [],
        "outline_preview": [
            {"id": s["id"], "kind": s["kind"], "level": s["level"], "page": s["page"], "title": s["title"][:100]}
            for s in (structured.get("outline") or [])[:40]
        ],
        "tables_preview": [
            {
                "id": t["id"],
                "page": t["page"],
                "rows": t["row_count"],
                "cols": t["col_count"],
                "header_rows": t["header_rows"],
                "merged": t["merged_cells_count"],
                "caption": t.get("caption_label"),
                "continuation_of": t.get("continuation_of"),
            }
            for t in (structured.get("tables") or [])[:30]
        ],
        "continued_table_groups": structured.get("continued_table_groups") or [],
        "captions_preview": [
            {"id": c["id"], "kind": c["kind"], "label": c["label"], "page": c["page"], "continued": c["continued"]}
            for c in (structured.get("captions") or [])[:30]
        ],
        "equations_needing_check": [
            {"id": e["id"], "number": e.get("equation_number"), "page": e["page"], "reasons": e.get("visual_check_reasons")}
            for e in (structured.get("equations") or [])
            if e.get("needs_visual_check")
        ][:20],
        "cross_references": structured.get("cross_references") or {},
        "unextracted_tables": (structured.get("self_check") or {}).get("unextracted_tables", [])[:15],
        "glyph_warnings_sample": (structured.get("self_check") or {}).get("glyph_warnings", [])[:10],
    }


def transcript(report):
    """Plain-text navigation aid. Equation and table data remain in the detailed JSON."""
    for page in report["pages"]:
        blocks = {b["id"]: b for b in page["blocks"]}
        yield f"=== PDF {page['page']} / {page['method']} ==="
        if page["review"]:
            yield "Review: " + ", ".join(page["review"])
        for group in ("reading_order", "margins"):
            if group == "margins" and page[group]:
                yield "=== Margin candidates ==="
            for key in page[group]:
                b = blocks[key]
                yield f"[{key} {b['role']}]"
                for line in b["lines"]:
                    yield line["text"]
                yield ""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", choices=["poppler", "pymupdf", "auto"], default="auto")
    p.add_argument("pdf", type=Path)
    p.add_argument("out", type=Path, help="New JSON output")
    p.add_argument("--text", type=Path, help="Optional new plain text navigation file")
    p.add_argument("--structured", type=Path, help="Optional new compact structured JSON (outline, tables, equations, self_check)")
    p.add_argument("--summary", type=Path, help="Optional tiny summary JSON safe for quick inspection")
    p.add_argument("--render-flagged", type=Path, help="Optional directory to render flagged pages as PNGs (requires PyMuPDF)")
    p.add_argument("--dpi", type=int, default=150, help="DPI for --render-flagged (default: 150)")
    p.add_argument("--max-renders", type=int, default=12, help="Max flagged pages to render (default: 12)")
    p.add_argument("--time-budget", type=float, default=None, help="Optional seconds budget for PyMuPDF table extraction")
    p.add_argument("--overwrite", action="store_true", help="Allow overwriting existing output files")
    args = p.parse_args()
    out_resolved = args.out.resolve()
    if not args.overwrite and args.out.exists():
        p.error("Output path already exists; pass --overwrite or choose a new path")
    if args.text and (args.text.resolve() == out_resolved or (not args.overwrite and args.text.exists())):
        p.error("Choose a new and separate path for text")
    if args.structured:
        s_resolved = args.structured.resolve()
        if s_resolved == out_resolved or (args.text and s_resolved == args.text.resolve()) or (not args.overwrite and args.structured.exists()):
            p.error("Choose a new and separate path for structured JSON")
    if args.summary:
        sum_resolved = args.summary.resolve()
        if sum_resolved in {out_resolved, args.text.resolve() if args.text else None, args.structured.resolve() if args.structured else None} or (not args.overwrite and args.summary.exists()):
            p.error("Choose a new and separate path for summary JSON")
    mode = "w" if args.overwrite else "x"
    try:
        report = extract(args.pdf, args.engine, time_budget=args.time_budget)
        structured = report.get("structure") or build_structured(report)
        if args.render_flagged and report["pages"]:
            flagged = structured["self_check"]["flagged_pages"]
            structured["rendered_flagged_pages"] = render_pages(
                args.pdf, flagged, args.render_flagged, dpi=args.dpi, max_pages=args.max_renders
            )
            report["structure"] = structured
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open(mode, encoding="utf8") as f:
            json.dump(report, f, ensure_ascii=False)
        if args.structured:
            args.structured.parent.mkdir(parents=True, exist_ok=True)
            with args.structured.open(mode, encoding="utf8") as f:
                json.dump(structured, f, ensure_ascii=False, indent=2)
        if args.summary:
            args.summary.parent.mkdir(parents=True, exist_ok=True)
            with args.summary.open(mode, encoding="utf8") as f:
                json.dump(compact_summary(structured, report.get("repeating_chrome")), f, ensure_ascii=False, indent=2)
        if args.text:
            args.text.parent.mkdir(parents=True, exist_ok=True)
            with args.text.open(mode, encoding="utf8") as f:
                for line in transcript(report):
                    print(line, file=f)
    except (ValueError, OSError) as e:
        p.error(str(e))
    print(report["status"], len(report["pages"]), report.get("reason", ""))
    if not report["pages"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
