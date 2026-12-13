import csv
import json
import math
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

PLOT = Path(__file__).resolve().parents[1] / "skill" / "plot.py"


def call(tmp, source, mode, *extra):
    data = tmp / "input.csv"
    data.write_text(source, encoding="utf-8")
    out = tmp / "output"
    command = [sys.executable, "-B", str(PLOT), str(data), str(out), "--mode", mode,
               "--x", "x", "--y", "y", "--key", "id", "--title", "Raw < plot", "--xlabel", "X",
               "--ylabel", "Y (mV)", *extra]
    result = subprocess.run(command, capture_output=True)
    return out, result


def audit(out):
    report = json.loads((out / "evidence.json").read_text(encoding="utf-8"))
    svg = ET.parse(out / "figure.svg").getroot()
    mark_ids = {node.get("id") for node in svg if node.tag.endswith("}g")}
    assert mark_ids == {item["id"] for item in report["marks"]}
    assert svg.find("{*}title").text == "Raw < plot"
    assert svg.get("width") == "180mm"
    return report, svg


def test_explicit_and_implicit_time_gaps(tmp_path):
    out, result = call(tmp_path, "id,x,y\na,2026-08-01,5\nb,2026-08-02,\nc,2026-08-03,6\n"
                       "d,2026-08-07,4\ne,2026-08-08,0\n", "time")
    assert result.returncode == 0, result.stderr
    report, _ = audit(out)
    assert report["excluded_lines"] == [3]
    segments = [item["keys"] for item in report["marks"] if item["kind"] == "segment"]
    assert segments == [["d", "e"]]
    assert next(item for item in report["marks"] if item["keys"] == ["e"] and item["kind"] == "point")["y"] == 0


def test_counterexample_flags_real_missing_even_with_loose_gap(tmp_path):
    out, result = call(tmp_path, "id,x,y\na,2026-08-01,5\nb,2026-08-02,NA\nc,2026-08-03,6\n",
                       "time", "--counterexample", "--max-gap", "3")
    assert result.returncode == 0, result.stderr
    report, svg = audit(out)
    segment = next(item for item in report["marks"] if item["kind"] == "segment")
    assert segment["bridges_gap"] and segment["keys"] == ["a", "c"]
    mark = next(node for node in svg if node.get("id") == segment["id"])
    assert mark.find("{*}line").get("stroke-dasharray")


def test_group_reports_denominator_and_sample_sd(tmp_path):
    out, result = call(tmp_path, "id,x,y\na,A,2\nb,A,4\nc,A,\nd,B,0\ne,C,NA\n", "group")
    assert result.returncode == 0, result.stderr
    report, svg = audit(out)
    a, b, c = report["marks"]
    assert a["keys"] == ["a", "b"] and a["n"] == 2 and a["total"] == 3
    assert a["y"] == 3 and math.isclose(a["sd"], math.sqrt(2))
    node = next(mark for mark in svg if mark.get("id") == a["id"])
    _, top, _, bottom = report["scale"]["plot_box"]
    low, high = report["scale"]["y_limits"]
    whisker = node.find("{*}line")
    invert = lambda value: low + (bottom - float(value)) * (high - low) / (bottom - top)
    assert math.isclose(invert(whisker.get("y1")), 3 - math.sqrt(2), abs_tol=1e-5)
    assert math.isclose(invert(whisker.get("y2")), 3 + math.sqrt(2), abs_tol=1e-5)
    assert b["sd"] is None and b["y"] == 0
    assert c["kind"] == "no_data" and c["keys"] == ["e"]


def test_scatter_pairs_values_and_preserves_physical_row(tmp_path):
    out, result = call(tmp_path, 'id,x,y\n"a\ncontinued",3,4\nb,,8\nc,0,0\n', "scatter")
    assert result.returncode == 0, result.stderr
    report, _ = audit(out)
    assert report["excluded_lines"] == [4]
    assert [(mark["source_lines"], mark["x"], mark["y"]) for mark in report["marks"]] == [
        ([3], 3, 4), ([5], 0, 0)
    ]


def test_numeric_series_have_separate_sorted_tracks(tmp_path):
    out, result = call(
        tmp_path,
        "id,x,y,series\nb-09,9,8,B\na-45,45,7,A\nb-00,0,1,B\na-09,9,,A\n"
        "a-00,0,0,A\nb-27,27,,B\na-18,18,2,A\nb-36,36,4,B\na-27,27,5,A\n",
        "time", "--time-type", "numeric", "--series", "series", "--max-gap", "9",
    )
    assert result.returncode == 0, result.stderr
    report, svg = audit(out)
    segments = [item for item in report["marks"] if item["kind"] == "segment"]
    assert {(item["series"], *item["keys"], item["elapsed_x"]) for item in segments} == {
        ("B", "b-00", "b-09", 9), ("A", "a-18", "a-27", 9),
    }
    assert report["time_type"] == "numeric" and report["max_gap_x"] == 9
    assert report["scale"]["x_limits"] == [0, 45] and report["labels"]["x"] == "X"
    missing = [item for item in report["marks"] if item["kind"] == "missing"]
    assert {item["series"] for item in missing} == {"A", "B"}
    assert len({item["svg_y"] for item in missing}) == 2
    points = [item for item in report["marks"] if item["kind"] == "point"]
    for series, shape in {"A": "{*}rect", "B": "{*}circle"}.items():
        mark = next(item for item in points if item["series"] == series)
        node = next(node for node in svg if node.get("id") == mark["id"])
        assert node.find(shape) is not None


def test_long_category_labels_get_readable_codes_without_loss(tmp_path):
    categories = [f"Calibration condition {i:02d}" for i in range(10)]
    rows = "".join(f"{i},{name},{i}\n" for i, name in enumerate(categories))
    out, result = call(tmp_path, "id,x,y\n" + rows, "group")
    assert result.returncode == 0, result.stderr
    report, svg = audit(out)
    assert report["scale"]["x_ticks"] == [[name, f"G{i+1}"] for i, name in enumerate(categories)]
    texts = [node.text for node in svg.findall("{*}text")]
    assert all(f"G{i+1} · {name}" in texts for i, name in enumerate(categories))


def test_opt_in_mean_preserves_every_raw_record_and_missing_slots(tmp_path):
    source = (
        "id,x,y,probe\n"
        "a3,3,2,A\nb3,3,9,B\na0,0,8,A\na6,6,,A\n"
        "a0-repeat,0,2,A\na3-missing,3,NA,A\nb0,0,0,B\na6-repeat,6,,A\n"
        "a9,9,7,A\n"
    )
    options = ("--time-type", "numeric", "--series", "probe", "--max-gap", "3")
    out, result = call(tmp_path, source, "time", *options)
    assert result.returncode == 2 and not out.exists()
    out, result = call(tmp_path, source, "time", *options, "--aggregate", "mean")
    assert result.returncode == 0, result.stderr
    report, svg = audit(out)
    assert report["aggregate"] == "mean"
    points = {(mark["series"], mark["x"]): mark for mark in report["marks"] if mark["kind"] == "point"}
    assert points["A", 0]["y"] == (8 + 2) / 2
    assert points["A", 0]["source_lines"] == [4, 6]
    assert points["B", 0]["y"] == 0
    mixed = points["A", 3]
    assert (mixed["y"], mixed["n"], mixed["missing_n"], mixed["total"]) == (2, 1, 1, 2)
    assert mixed["used_source_lines"] == [2] and mixed["missing_source_lines"] == [7]
    assert "low" not in mixed and "high" not in mixed
    missing = next(mark for mark in report["marks"] if mark["kind"] == "missing")
    assert missing["keys"] == ["a6", "a6-repeat"] and missing["missing_n"] == 2
    segments = [mark for mark in report["marks"] if mark["kind"] == "segment"]
    assert {(s["series"], s["x"], s["x2"]) for s in segments} == {("A", 0, 3), ("B", 0, 3)}
    assert {tuple(s["source_lines"]) for s in segments} == {(4, 6, 2, 7), (8, 3)}
    assert "means" in svg.find("{*}desc").text


@pytest.mark.parametrize("source,mode", [
    ("id,x,y\na,2010-01-01,1\nb,2010-01-01,2\n", "time"),
    ("id,x,y\na,1,2\na,3,4\n", "scatter"),
    ("id,x,y\na,A,nan\n", "group"),
    ("id,x,y\na,A,1,extra\n", "group"),
])
def test_invalid_input_leaves_no_output(tmp_path, source, mode):
    out, result = call(tmp_path, source, mode)
    assert result.returncode == 2 and not out.exists()


@pytest.mark.parametrize("months", [range(1, 13), range(4, 7)])
def test_noaa_decimal_year_and_monthly_co2_are_readable(tmp_path, months):
    table = PLOT.parents[1] / "examples" / "mauna-loa-2024.csv"
    with table.open(encoding="utf-8", newline="") as stream:
        rows = [row for row in csv.DictReader(stream) if int(row["month"]) in months]
    source = "id,x,y\n" + "".join(
        f"{row['month']},{row['decimal date']},{row['average']}\n" for row in rows)
    out, result = call(tmp_path, source, "time", "--time-type", "numeric", "--max-gap", ".09")
    assert result.returncode == 0, result.stderr
    report, svg = audit(out)
    scale = report["scale"]
    left, top, right, bottom = scale["plot_box"]
    texts = svg.findall("{*}text")
    x_labels = [t.text for t in texts if t.get("y") == str(bottom + 25)]
    y_labels = [t.text for t in texts if t.get("x") == str(left - 12) and float(t.get("y")) <= bottom + 5]
    assert len(set(x_labels)) == len(x_labels) == 6
    assert len(set(y_labels)) == len(y_labels) == 4
    for axis, labels in (("x", x_labels), ("y", y_labels)):
        assert scale[axis + "_tick_offset"] == 0
        ticks = scale[axis + "_ticks"]
        assert [label for _, label in ticks] == labels
        step = ticks[1][0] - ticks[0][0]
        assert all(abs(float(label) - value) <= step * .01 for value, label in ticks)

    # Read only the final vector marks and visible endpoints to recover the observations.
    points = svg.findall("{*}g/{*}circle")
    assert len(points) == len(rows)
    for row, point in zip(rows, points):
        x = (float(point.get("cx")) - left) / (right - left)
        y = (bottom - float(point.get("cy"))) / (bottom - top)
        year = (1-x) * float(x_labels[0]) + x * float(x_labels[-1])
        co2 = (1-y) * float(y_labels[0]) + y * float(y_labels[-1])
        assert abs(year - float(row["decimal date"])) < .0005
        assert abs(co2 - float(row["average"])) < .00001


def test_large_offsets_are_printed_and_reversible(tmp_path):
    out, result = call(tmp_path, "id,x,y\na,1700000000,1000000.0001\nb,1700000005,1000000.0005\n", "scatter")
    assert result.returncode == 0, result.stderr
    report, svg = audit(out)
    texts = [node.text for node in svg.findall("{*}text")]
    for axis in ("x", "y"):
        offset = report["scale"][axis + "_tick_offset"]
        assert offset and f"{axis.upper()} = {offset} + tick" in texts
        for value, label in report["scale"][axis + "_ticks"]:
            assert abs(value - (offset + float(label))) < 1e-8
