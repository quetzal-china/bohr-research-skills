from decimal import Decimal
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill/scripts"))
from contrast import analyze

HEADER = "group,metric,unit,x,arm,value,source,quality\n"


def paired(differences):
    return "".join(f"a,V,mV,{x},reference,0,A:{x},ok\na,V,mV,{x},comparison,{d},B:{x},ok\n"
                   for x, d in enumerate(differences))


def read(rows, limit=None):
    return analyze((HEADER + rows).encode(), limit)


def test_known_public_readings():
    r = analyze((ROOT / "examples/pontius.csv").read_bytes())
    g, = r["groups"]
    assert g["largest_gap_x"] == [300000]
    assert g["pairs"][1]["reference"]["source"] == "Pontius.dat:L62:y"
    assert g["pairs"][1]["comparison"]["source"] == "Pontius.dat:L82:y"
    assert g["review_tail_x"] == [] and g["exceeds_limit_x"] is None


def test_absolute_tolerance_and_zero_mad_are_independent():
    g, = read(paired([2,2,2,2,-3]), 2)["groups"]
    assert g["screen_unavailable"] == "zero_mad"
    assert g["review_tail_x"] is None and g["exceeds_limit_x"] == [4]


def test_short_even_sample_and_ties():
    g, = read(paired(["2.1", "-2.1"]))["groups"]
    assert g["largest_gap_x"] == [0,1]
    assert g["median_delta"] == 0 and g["mad"] == Decimal("2.1")
    assert g["screen_unavailable"] == "few_pairs"


def test_sign_reversal_and_review_only():
    g, = read(paired([-1,0,1,20,2,0,1]))["groups"]
    assert g["review_tail_x"] == [3]
    assert g["trends"]["comparison"]["strict_reversal_x"] == [3,5]
    assert len(g["pairs"]) == 7


def test_unequal_arms_no_fabricated_pair():
    rows = paired([2,3]) + "a,V,mV,1.0,comparison,4,B:extra,ok\n"
    g, = read(rows)["groups"]
    assert g["paired_n"] == 1 and g["unpaired"][0]["reasons"] == ["comparison_duplicate"]
    assert g["trends"]["reference"]["n"] == 2 and g["paired_trends"]["reference"]["n"] == 1


def test_censoring_missing_and_invalid_values():
    rows = paired(["NaN",">4","", "3"]).replace("B:3,ok","B:3,saturated")
    g, = read(rows)["groups"]
    assert g["paired_n"] == 0 and len(g["unpaired"]) == 4
    assert g["unpaired"][-1]["records"]["comparison"][0]["quality"] == "saturated"


def test_no_implicit_unit_conversion():
    rows = paired([1]).replace("mV,0,comparison","V,0,comparison")
    r = read(rows)
    assert r["mixed_units"] and all(not g["paired_n"] for g in r["groups"])
    with pytest.raises(ValueError):
        read(rows, 1)


def test_wrong_shape_and_missing_identity():
    assert read("a,V,mV,0,reference,2,,ok\n")["rejected"][0]["csv_end_line"] == 2
    assert read("")["status"] == "partial"
    with pytest.raises(ValueError):
        analyze(b"x,value\n1,3\n")


def test_no_overwrite(tmp_path):
    out = tmp_path / "report.json"
    out.write_text("previous")
    proc = subprocess.run([sys.executable, "-B", str(ROOT/"skill/scripts/contrast.py"),
                           str(ROOT/"examples/pontius.csv"), str(out)], capture_output=True)
    assert proc.returncode and out.read_text() == "previous"


def test_bad_source_does_not_hide_duplicate():
    r = read(paired([0]) + "a,V,mV,0,comparison,33,,ok\n")
    assert r["rejected"] and r["groups"][0]["paired_n"] == 0
    assert r["groups"][0]["unpaired"][0]["reasons"] == ["comparison_duplicate"]


def test_ambiguous_source_and_malformed_numeric_text():
    rows = paired([33, "1__2"]).replace("B:0", "A:0")
    g, = read(rows)["groups"]
    assert g["paired_n"] == 0
    assert g["unpaired"][0]["reasons"] == ["same_source_both_arms"]
    assert g["unpaired"][1]["reasons"] == ["comparison_unusable"]
    with pytest.raises(ValueError):
        read(rows, "1__2")
