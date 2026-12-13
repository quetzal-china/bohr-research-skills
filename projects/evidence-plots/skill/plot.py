"""Write an editable SVG and a source-row audit for a declared data view."""

import argparse
import csv
import hashlib
import io
import json
import math
import statistics
import sys
import textwrap
import unicodedata
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory


MISSING = {"", "NA", "N/A"}
INK = "#142e31"
TEAL = "#087c76"
GRID = "#d5dfdd"
ORANGE = "#9b501e"
SERIES_STYLES = [
    (TEAL, "", "circle"), ("#5b4a8d", "7 4", "square"),
    ("#91452b", "2 3", "diamond"), ("#315475", "8 3 2 3", "triangle"),
]


def number(raw):
    val = float(raw)
    if not math.isfinite(val):
        raise ValueError(f"non-finite number: {raw}")
    return val


def load_rows(raw, mode, x_column, y_column, key_column, time_type, series_column):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    headers = reader.fieldnames or []
    required = {x_column, y_column} | {field for field in (key_column, series_column) if field}
    if not required.issubset(headers) or len(headers) != len(set(headers)):
        raise ValueError("columns missing or ambiguous")
    if x_column == y_column:
        raise ValueError("coordinate columns must differ")
    rows, seen = [], set()
    for raw_row in reader:
        line = reader.line_num
        if None in raw_row or None in raw_row.values():
            raise ValueError(f"invalid record width at source line {line}")
        key = raw_row[key_column] if key_column else str(line)
        if not key.strip() or key in seen:
            raise ValueError(f"blank or duplicate record key at source line {line}")
        seen.add(key)
        raw_x, raw_y = raw_row[x_column].strip(), raw_row[y_column].strip()
        series = raw_row[series_column].strip() if series_column else None
        if series_column and series in MISSING:
            raise ValueError(f"missing series at source line {line}")
        if raw_x in MISSING and mode != "scatter":
            raise ValueError(f"missing x coordinate at source line {line}")
        try:
            if mode == "time":
                x = date.fromisoformat(raw_x).toordinal() if time_type == "date" else number(raw_x)
            elif mode == "scatter":
                x = None if raw_x in MISSING else number(raw_x)
            else:
                x = raw_x
            y = None if raw_y in MISSING else number(raw_y)
        except ValueError as exc:
            raise ValueError(f"source line {line}: {exc}") from exc
        rows.append({"line": line, "key": key, "x": x, "y": y, "raw_x": raw_x, "raw_y": raw_y, "series": series})
    if not rows:
        raise ValueError("source contains no records")
    return rows


def data_marks(rows, mode, max_gap, comparison=False, aggregate=None):
    marks = []

    def record(kind, source, **data):
        marks.append(dict(id=f"mark-{len(marks) + 1:04d}", kind=kind,
                          source_lines=[r["line"] for r in source],
                          keys=[r["key"] for r in source], **data))

    if mode == "group":
        groups = defaultdict(list)
        for row in rows:
            groups[row["x"]].append(row)
        if len(groups) > 12:
            raise ValueError("more than 12 groups; facet or select justified groups first")
        for category, group in groups.items():
            usable = [row for row in group if row["y"] is not None]
            values = [row["y"] for row in usable]
            if values:
                mean = statistics.mean(values)
                spread = statistics.stdev(values) if len(values) > 1 else None
                record("summary", usable, x=category, y=mean, n=len(usable), total=len(group),
                       sd=spread, low=mean - spread if spread is not None else None,
                       high=mean + spread if spread is not None else None)
            else:
                record("no_data", group, x=category, n=0, total=len(group))
        return marks

    if mode == "scatter":
        for row in rows:
            if row["x"] is not None and row["y"] is not None:
                record("point", [row], x=row["x"], y=row["y"])
        return marks

    groups = defaultdict(list)
    for row in rows:
        groups[row["series"]].append(row)
    if len(groups) > len(SERIES_STYLES):
        raise ValueError("more than 4 time series; facet before plotting")
    for series, group in groups.items():
        ordered = sorted(group, key=lambda row: row["x"])
        by_position = defaultdict(list)
        for row in ordered:
            by_position[row["x"]].append(row)
        previous = None
        passed_missing = False
        for x, records in by_position.items():
            if len(records) > 1 and aggregate is None:
                line = records[1]["line"]
                raise ValueError(f"duplicate coordinate within series at source line {line}; resolve replicates first")
            usable = [row for row in records if row["y"] is not None]
            y = statistics.mean(row["y"] for row in usable) if usable else None
            counts = {}
            if aggregate:
                counts = {
                    "statistic": aggregate,
                    "n": len(usable),
                    "missing_n": len(records) - len(usable),
                    "total": len(records),
                    "used_source_lines": [row["line"] for row in usable],
                    "missing_source_lines": [row["line"] for row in records if row["y"] is None],
                }
            if y is None:
                if not comparison:
                    previous = None
                record("missing", records, x=x, series=series, **counts)
                passed_missing = True
                continue
            if previous is not None:
                prior_x, prior_y, prior_records = previous
                gap = x - prior_x
                over_gap = gap > max_gap and not math.isclose(gap, max_gap, rel_tol=1e-12)
                if comparison or not over_gap:
                    interval = {"elapsed_days": gap} if isinstance(x, int) else {"elapsed_x": gap}
                    record("segment", prior_records + records, x=prior_x, y=prior_y,
                           x2=x, y2=y, bridges_gap=over_gap or passed_missing, series=series, **interval)
            record("point", records, x=x, y=y, series=series, **counts)
            previous = x, y, records
            passed_missing = False
    return marks


def numeric_ticks(values, max_chars):
    """Resolve adjacent ticks and bound rounding error to 1% of one interval."""
    values = sorted(set(values))
    gap = min((b - a for a, b in zip(values, values[1:])), default=0)

    def labels_for(offset):
        for precision in range(3, 18):
            labels = [format(value - offset, f".{precision}g") for value in values]
            if all(abs(float(label) + offset - value) <= gap * .01
                   for value, label in zip(values, labels)):
                return labels
        return [repr(value - offset) for value in values]

    labels = labels_for(0)
    offset = 0
    if gap and max(map(len, labels)) > max_chars and abs(values[0]) > 100 * gap:
        relative = labels_for(values[0])
        if max(map(len, relative)) < max(map(len, labels)):
            offset, labels = values[0], relative
    return list(zip(values, labels)), offset


def svg_plot(rows, marks, mode, title, xlabel, ylabel, width_mm, comparison=False, time_type="date", aggregate=None):
    series = list(dict.fromkeys(row["series"] for row in rows))
    series_positions = {name: i for i, name in enumerate(series)}
    multi = mode == "time" and series != [None]
    left, right, top, bottom = 105, 863, 113, 413
    categories = list(dict.fromkeys(row["x"] for row in rows)) if mode == "group" else []
    category_codes = {}
    if categories:
        slots = (right - left) / len(categories)
        if any(sum(14 if unicodedata.east_asian_width(c) in "WF" else 9 for c in label) > slots - 12
               for label in categories):
            category_codes = {name: f"G{i+1}" for i, name in enumerate(categories)}
    legend = [textwrap.wrap(f"{code} · {name}", width=55) for name, code in category_codes.items()]
    width, height = 900, 520 + (44 * len(series) if multi else 0)
    height += sum(22 * len(lines) for lines in legend)
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width=f"{width_mm}mm",
                     height=f"{width_mm * height / width:.4f}mm", viewBox=f"0 0 {width} {height}",
                     role="img", attrib={"aria-labelledby": "title description"})

    def tag(name, parent=svg, text=None, **attrs):
        node = ET.SubElement(parent, name, {k.replace("_", "-"): str(v) for k, v in attrs.items()})
        node.text = text
        return node

    def text(x, y, value, size=16, **attrs):
        return tag("text", x=x, y=y, text=value, font_size=size, fill=INK, **attrs)

    def line(parent, x1, y1, x2, y2, color, **attrs):
        return tag("line", parent, x1=f"{x1:.4f}", y1=f"{y1:.4f}", x2=f"{x2:.4f}", y2=f"{y2:.4f}",
                   stroke=color, **attrs)

    def point(parent, x, y, color, shape):
        style = {"fill": color, "stroke": "#fcfbf6", "stroke_width": .6}
        if shape == "circle":
            tag("circle", parent, cx=f"{x:.4f}", cy=f"{y:.4f}", r=3, **style)
        elif shape == "square":
            tag("rect", parent, x=f"{x-3.5:.4f}", y=f"{y-3.5:.4f}", width=7, height=7, **style)
        else:
            corners = ([(0, -4.5), (4.5, 0), (0, 4.5), (-4.5, 0)] if shape == "diamond"
                       else [(0, -4.5), (4.5, 4), (-4.5, 4)])
            tag("polygon", parent, points=" ".join(f"{x+dx:.4f},{y+dy:.4f}" for dx, dy in corners), **style)

    explanation = {
        "time": "Points show input values. Crosses mark missing measurements. Gaps break lines.",
        "scatter": "Each point is one complete record. Rows missing either coordinate are omitted.",
        "group": "Diamonds show group means. Whiskers show ±1 sample SD. Labels give usable / total.",
    }[mode]
    if aggregate:
        explanation = "Points show means of available inputs. Crosses mark time slots with no measured value."
    if comparison:
        explanation = "Counterexample · joining observations crosses missing intervals."
    tag("title", text=title, id="title")
    tag("desc", text=explanation, id="description")
    svg.set("font-family", "Arial, Helvetica, sans-serif")
    tag("rect", x=0, y=0, width=width, height=height, fill="#fcfbf6")
    text(left, 46, title, 27, font_weight=700)
    text(left, 75, explanation, 15)

    values = [val for mark in marks for val in (mark.get("y"), mark.get("low"), mark.get("high"))
              if val is not None]
    low, high = (min(values), max(values)) if values else (0, 1)
    y_span = high - low or max(abs(high), 1)
    if not math.isfinite(y_span) or y_span < 1e-295:
        raise ValueError("rescale values before plotting this dynamic range")
    step_power = 10 ** math.floor(math.log10(y_span / 4))
    step = next(increment * step_power for increment in (1, 2, 2.5, 5, 10)
                if increment * step_power >= y_span / 4)
    y_min, y_max = math.floor(low / step) * step, math.ceil(high / step) * step
    if y_min == y_max:
        y_min -= step
        y_max += step
    y = lambda value: bottom - (value - y_min) / (y_max - y_min) * (bottom - top)

    x_offset = 0
    if mode == "group":
        positions = {name: left + (i + .5) * (right - left) / len(categories) for i, name in enumerate(categories)}
        x = positions.__getitem__
        xticks = [(category, category_codes.get(category, category)) for category in categories]
    else:
        positions = [row["x"] for row in rows if row["x"] is not None]
        x_min, x_max = (min(positions), max(positions)) if positions else (0, 1)
        if not math.isfinite(x_max - x_min):
            raise ValueError("rescale the x values before plotting this dynamic range")
        x = lambda value: left + (value - x_min) / (x_max - x_min) * (right - left) if x_max > x_min else (left + right) / 2
        ticks = [x_min + (x_max - x_min) * i / 5 for i in range(6)] if x_max > x_min else [x_min]
        if mode == "time" and time_type == "date":
            days = sorted({round(value) for value in ticks})
            compact = date.fromordinal(days[0]).year == date.fromordinal(days[-1]).year
            xticks = [(value, date.fromordinal(value).isoformat()[5 if compact else 0:]) for value in days]
        else:
            xticks, x_offset = numeric_ticks(ticks, 9)

    yticks, y_offset = numeric_ticks(
        [y_min + i * step for i in range(round((y_max - y_min) / step) + 1)], 7)
    if x_offset:
        text(right, 98, f"X = {x_offset} + tick", 14, text_anchor="end")
    if y_offset:
        text(left, 98, f"Y = {y_offset} + tick", 14)
    for value, label in yticks:
        py = y(value)
        line(svg, left, py, right, py, GRID)
        text(left - 12, py + 5, label, 14, text_anchor="end")
    line(svg, left, top, left, bottom, INK)
    line(svg, left, bottom, right, bottom, INK)
    for pos, label in xticks:
        px = x(pos)
        line(svg, px, bottom, px, bottom + 5, INK)
        text(px, bottom + 25, label, 14, text_anchor="middle")
    xlabel_y = 478 + (22 * len(series) if multi else 0)
    text((left + right) / 2, xlabel_y, xlabel, 17, text_anchor="middle")
    text(28, 260, ylabel, 17, transform="rotate(-90 28 260)", text_anchor="middle")

    for mark in sorted(marks, key=lambda m: m["kind"] != "segment"):
        kind = mark["kind"]
        group = tag("g", id=mark["id"], data_kind=kind)
        coverage = f" · {mark['n']}/{mark['total']} usable" if aggregate and "n" in mark else ""
        tag("title", group, text=f"{kind}{coverage} · source lines {', '.join(map(str, mark['source_lines']))}")
        px = x(mark["x"])
        series_index = series_positions.get(mark.get("series"), 0)
        color, dash, shape = SERIES_STYLES[series_index] if multi else (TEAL, "", "circle")
        if kind == "segment":
            flagged = comparison and mark["bridges_gap"]
            pattern = "6 4" if flagged else dash
            style = {"stroke_dasharray": pattern} if pattern else {}
            line(group, px, y(mark["y"]), x(mark["x2"]), y(mark["y2"]),
                 ORANGE if flagged else color, stroke_width=1.6, **style)
        elif kind == "point":
            point(group, px, y(mark["y"]), color, shape)
        elif kind == "missing":
            py = bottom + 44 + (22 * series_index if multi else 0)
            ink = color if multi else ORANGE
            line(group, px - 2.5, py - 2.5, px + 2.5, py + 2.5, ink)
            line(group, px + 2.5, py - 2.5, px - 2.5, py + 2.5, ink)
            mark["svg_y"] = py
        elif kind == "summary":
            py = y(mark["y"])
            if mark["sd"] is not None:
                a, b = y(mark["low"]), y(mark["high"])
                line(group, px, a, px, b, TEAL, stroke_width=2)
                for end in (a, b):
                    line(group, px - 8, end, px + 8, end, TEAL, stroke_width=2)
            corners = [(px, py-5), (px+5, py), (px, py+5), (px-5, py)]
            tag("polygon", group, points=" ".join(f"{a:.4f},{b:.4f}" for a,b in corners), fill=INK)
        if kind in {"summary", "no_data"}:
            tag("text", group, x=px, y=bottom+46, text=f"{mark['n']} / {mark['total']}",
                font_size=13, text_anchor="middle", fill=INK)
        mark["svg_x"] = round(px, 4)
        if "y" in mark:
            mark["svg_y"] = round(y(mark["y"]), 4)
    if not values:
        text((left + right) / 2, 260, "No observed values in this view", 20, text_anchor="middle")
    if multi:
        for i, name in enumerate(series):
            color, dash, shape = SERIES_STYLES[i]
            text(left - 12, bottom + 48 + 22*i, f"Missing S{i+1}", 13, text_anchor="end")
            py = xlabel_y + 24 + 22*i
            style = {"stroke_dasharray": dash} if dash else {}
            line(svg, left, py, left + 30, py, color, stroke_width=1.6, **style)
            point(svg, left + 15, py, color, shape)
            text(left + 42, py + 5, f"S{i+1} · {name}", 14)
    elif mode == "time":
        text(left - 12, bottom+48, "Missing" if any(mark["kind"] == "missing" for mark in marks) else "",
             13, text_anchor="end")
    py = 502
    for group_lines in legend:
        for label in group_lines:
            text(left, py, label, 14)
            py += 22
    scales = {"plot_box": [left, top, right, bottom], "y_limits": [y_min, y_max],
              "x_ticks": xticks, "y_ticks": yticks, "x_tick_offset": x_offset, "y_tick_offset": y_offset}
    if mode == "group":
        scales["group_x"] = positions
    else:
        scales["x_limits"] = [x_min, x_max]
    return ET.tostring(svg, encoding="unicode") + "\n", scales


def execute(args):
    raw = args.source.read_bytes()
    if not math.isfinite(args.max_gap) or args.max_gap <= 0 or not math.isfinite(args.width_mm) or args.width_mm < 70:
        raise ValueError("invalid gap or width (minimum 70 mm)")
    if args.mode != "time" and (args.series or args.time_type != "date" or args.aggregate):
        raise ValueError("--series, --time-type, and --aggregate are supported in time mode")
    if args.counterexample and args.mode != "time":
        raise ValueError("gap counterexample is available for time only")
    rows = load_rows(raw, args.mode, args.x, args.y, args.key, args.time_type, args.series)
    marks = data_marks(rows, args.mode, args.max_gap, args.counterexample, args.aggregate)
    svg, scale = svg_plot(rows, marks, args.mode, args.title, args.xlabel, args.ylabel,
                          args.width_mm, args.counterexample, args.time_type, args.aggregate)
    audit = {
        "mode": args.mode, "counterexample": args.counterexample,
        "input_file": args.source.name, "input_sha256": hashlib.sha256(raw).hexdigest(),
        "fields": {"x": args.x, "y": args.y, "key": args.key, "series": args.series},
        "labels": {"x": args.xlabel, "y": args.ylabel},
        "scale": scale, "rows": rows, "marks": marks,
        "time_type": args.time_type if args.mode == "time" else None,
        "aggregate": args.aggregate,
        "max_gap_days": args.max_gap if args.mode == "time" and args.time_type == "date" else None,
        "max_gap_x": args.max_gap if args.mode == "time" and args.time_type == "numeric" else None,
        "missing_tokens": sorted(MISSING),
        "excluded_lines": [row["line"] for row in rows if row["x"] is None or row["y"] is None],
    }
    output = args.output
    if output.exists() or output.is_symlink():
        raise ValueError("output must be a fresh directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as directory:
        stage = Path(directory) / "plot"
        stage.mkdir()
        (stage / "figure.svg").write_text(svg, encoding="utf-8")
        (stage / "evidence.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                                            encoding="utf-8")
        stage.rename(output)
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--mode", choices=["time", "scatter", "group"], required=True)
    for arg in ("x", "y", "xlabel", "ylabel", "title"):
        parser.add_argument(f"--{arg}", required=True)
    parser.add_argument("--key")
    parser.add_argument("--time-type", choices=["date", "numeric"], default="date")
    parser.add_argument("--series", help="optional time series column (up to four series)")
    parser.add_argument("--aggregate", choices=["mean"], help="average comparable numeric values at each series/time")
    parser.add_argument("--max-gap", type=float, default=1, help="maximum interval in days or numeric x units")
    parser.add_argument("--width-mm", type=float, default=180)
    parser.add_argument("--counterexample", action="store_true")
    try:
        audit = execute(parser.parse_args())
    except (ValueError, OSError, OverflowError, csv.Error) as exc:
        print(f"Plot failed: {exc}", file=sys.stderr)
        return 2
    print(f"{len(audit['rows'])} input rows; {len(audit['marks'])} SVG marks; {len(audit['excluded_lines'])} missing pairs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
