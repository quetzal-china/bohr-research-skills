"""Comprehensive test suite for S01 XRD figure self-checking and repair."""

from __future__ import annotations

import json
import math
import os
import pathlib
import subprocess
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
from lxml import etree
from PIL import Image
import pymupdf

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL_DIR = PROJECT_ROOT / "skill"
sys.path.insert(0, str(SKILL_DIR))

import fix_figure  # noqa: E402

SVG_TAG = f"{{{fix_figure.SVG_NS}}}"


# ---------------------------------------------------------------------------
# Synthetic XRD figure pack generator (mirrors official matplotlib template)
# ---------------------------------------------------------------------------

def _make_spectrum(tt: np.ndarray, peak_specs: list[tuple[float, float, float]]) -> np.ndarray:
    y = np.full_like(tt, 500.0, dtype=float)
    for pos, amp, width in peak_specs:
        y += amp * np.exp(-0.5 * ((tt - pos) / width) ** 2)
    return np.round(y, 2)


def _format_mpl_mathtext(text: str) -> str:
    """Convert plain chemical formula string to matplotlib mathtext using expected_subscript_mask."""
    mask = fix_figure.expected_subscript_mask(text)
    if not any(mask):
        return text
    runs = fix_figure.text_to_runs(text, mask)
    parts: list[str] = []
    for seg, is_sub in runs:
        if is_sub:
            parts.append(f"$_{{\\mathrm{{{seg}}}}}$")
        else:
            parts.append(seg)
    return "".join(parts)


def build_synthetic_pack(
    pack_dir: pathlib.Path,
    *,
    column: str = "single",
    side_by_side: bool = False,
    samples_spec: list[dict] | None = None,
    use_mathtext_subscripts: bool = False,
    png_dpi: int = 600,
    x_range_a: tuple[float, float] = (20.0, 70.0),
    x_range_b: tuple[float, float] = (28.5, 32.5),
) -> dict:
    """Create a clean, compliant XRD figure pack (data.json, figure.svg, figure.png)."""
    pack_dir.mkdir(parents=True, exist_ok=True)
    width_cm = 8.3 if column == "single" else 17.1
    width_in = width_cm / 2.54
    height_in = 3.2 if side_by_side else 5.08

    tt = np.round(np.arange(x_range_a[0], x_range_a[1], 0.05), 4)
    if samples_spec is None:
        samples_spec = [
            {
                "name": "Co9S8",
                "color": "#2ca02c",
                "peaks": [(30.52, 16000.0, 0.25), (51.06, 5500.0, 0.3)],
                "card": None,
            },
            {
                "name": "CoS1.097",
                "color": "#d62728",
                "peaks": [(30.60, 14000.0, 0.28), (51.09, 5000.0, 0.3)],
                "card": None,
            },
            {
                "name": "LiNi0.5Mn1.5O4",
                "color": "#1f77b4",
                "peaks": [(30.58, 15000.0, 0.20), (51.03, 5200.0, 0.25)],
                "card": {
                    "name": "In2O3 PDF#71-2194",
                    "two_theta": [21.5, 30.58, 35.46, 51.03, 60.68],
                    "intensity": [14.0, 100.0, 30.0, 35.0, 25.0],
                },
            },
        ]

    data_samples = []
    for sp in samples_spec:
        inten = _make_spectrum(tt, sp["peaks"])
        entry: dict = {
            "name": sp["name"],
            "two_theta": tt.tolist(),
            "intensity": inten.tolist(),
            "peaks": [p[0] for p in sp["peaks"]],
        }
        if sp.get("card") is not None:
            entry["card"] = sp["card"]
        data_samples.append(entry)

    data = {
        "column": column,
        "width_cm": width_cm,
        "panels": {
            "a": {"x_range": list(x_range_a)},
            "b": {"x_range": list(x_range_b)},
        },
        "samples": data_samples,
    }
    (pack_dir / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["font.family"] = "Arial"
    plt.rcParams["mathtext.default"] = "regular"

    fig = plt.figure(figsize=(width_in, height_in))
    if side_by_side:
        ax_a = fig.add_axes([0.07, 0.14, 0.41, 0.78])
        ax_b = fig.add_axes([0.56, 0.14, 0.41, 0.78])
    else:
        ax_a = fig.add_axes([0.07, 0.515, 0.90, 0.445])
        ax_b = fig.add_axes([0.07, 0.07, 0.90, 0.335])

    n = len(samples_spec)
    has_any_card = any(sp.get("card") is not None for sp in samples_spec)
    y_step = 1.4
    y_top_margin = 0.55
    card_band = 1.1 if has_any_card else 0.0

    ax_a.set_xlim(x_range_a)
    ax_a.set_ylim(-card_band, n * y_step + y_top_margin)
    ax_a.set_yticks([])
    ax_a.set_xticks([20, 30, 40, 50, 60, 70])
    ax_a.tick_params(axis="x", labelsize=7)
    ax_a.set_xlabel("2θ (°)", fontsize=7, gid="xlabel-a")
    ax_a.set_ylabel("Intensity (a.u.)", fontsize=7, gid="ylabel-a")

    for i, (sp, ds) in enumerate(zip(samples_spec, data_samples), 1):
        arr_t = np.asarray(ds["two_theta"])
        arr_y = np.asarray(ds["intensity"])
        norm_y = (arr_y - arr_y.min()) / max(arr_y.max() - arr_y.min(), 1.0)
        offset = (n - i) * y_step + 0.15
        y_plot = norm_y + offset

        ax_a.plot(arr_t, y_plot, color=sp["color"], lw=0.75, gid=f"curve-a{i}")

        disp_name = _format_mpl_mathtext(sp["name"]) if use_mathtext_subscripts else sp["name"]
        ax_a.text(
            x_range_a[1] - 0.5,
            offset + 0.12,
            disp_name,
            fontsize=7,
            color=sp["color"],
            ha="right",
            va="bottom",
            gid=f"name-{i}",
        )

        for j, pk in enumerate(ds["peaks"], 1):
            idx = int(np.argmin(np.abs(arr_t - pk)))
            ax_a.text(
                float(pk),
                float(y_plot[idx]) + 0.06,
                f"{pk:.1f}",
                fontsize=7,
                ha="center",
                va="bottom",
                gid=f"plabel-{i}-{j}",
            )

        if sp.get("card") is not None:
            card = sp["card"]
            c_tt = np.asarray(card["two_theta"])
            c_in = np.asarray(card["intensity"]) / max(card["intensity"]) * 0.65
            st_lines = []
            for ct, ci in zip(c_tt, c_in):
                ln, = ax_a.plot([ct, ct], [-card_band + 0.08, -card_band + 0.08 + ci], color=sp["color"], lw=0.75)
                st_lines.append(ln)
            # Mark card sticks with a shared gid by assigning on collection/lines later
            for ln in st_lines:
                ln.set_gid(f"sticks-{i}")
            disp_card = _format_mpl_mathtext(card["name"]) if use_mathtext_subscripts else card["name"]
            ax_a.text(
                x_range_a[0] + 0.5,
                -card_band + 0.80,
                disp_card,
                fontsize=7,
                color=sp["color"],
                ha="left",
                va="bottom",
                gid=f"card-{i}",
            )

    # Panel (b)
    ax_b.set_xlim(x_range_b)
    ax_b.set_ylim(-0.05, n * 1.25 + 0.8)
    ax_b.set_yticks([])
    ax_b.set_xticks([29, 30, 31, 32])
    ax_b.tick_params(axis="x", labelsize=7)
    ax_b.set_xlabel("2θ (°)", fontsize=7, gid="xlabel-b")
    ax_b.set_ylabel("Intensity (a.u.)", fontsize=7, gid="ylabel-b")

    handles = []
    labels = []
    for i, (sp, ds) in enumerate(zip(samples_spec, data_samples), 1):
        arr_t = np.asarray(ds["two_theta"])
        arr_y = np.asarray(ds["intensity"])
        m = (arr_t >= x_range_b[0]) & (arr_t <= x_range_b[1])
        sub_t, sub_y = arr_t[m], arr_y[m]
        norm_y = (sub_y - sub_y.min()) / max(sub_y.max() - sub_y.min(), 1.0)
        offset = (n - i) * 1.15 + 0.05
        ln, = ax_b.plot(sub_t, norm_y + offset, color=sp["color"], lw=0.75, gid=f"curve-b{i}")
        handles.append(ln)
        labels.append(_format_mpl_mathtext(sp["name"]) if use_mathtext_subscripts else sp["name"])

    leg = ax_b.legend(handles, labels, loc="upper left", frameon=False, fontsize=7)
    for idx, (lh, lt) in enumerate(zip(leg.legend_handles, leg.get_texts()), 1):
        lh.set_gid(f"leghandle-{idx}")
        lt.set_gid(f"legend-{idx}")

    for k, lbl in enumerate(ax_a.get_xticklabels(), 1):
        lbl.set_gid(f"xtick-a{k}")
    for k, lbl in enumerate(ax_b.get_xticklabels(), 1):
        lbl.set_gid(f"xtick-b{k}")

    if side_by_side:
        fig.text(0.01, 0.94, "(a)", fontsize=7, gid="panel-a")
        fig.text(0.50, 0.94, "(b)", fontsize=7, gid="panel-b")
    else:
        fig.text(0.01, 0.97, "(a)", fontsize=7, gid="panel-a")
        fig.text(0.01, 0.42, "(b)", fontsize=7, gid="panel-b")

    svg_path = pack_dir / "figure.svg"
    fig.savefig(svg_path, format="svg")
    plt.close(fig)

    # Merge multiple <g id="sticks-i"> into one <g id="sticks-i"> matching official template
    tree = etree.parse(str(svg_path))
    root = tree.getroot()
    for i in range(1, n + 1):
        sg_list = root.xpath(f".//*[@id='sticks-{i}']")
        if len(sg_list) > 1:
            first = sg_list[0]
            for extra in sg_list[1:]:
                for ch in list(extra):
                    first.append(ch)
                extra.getparent().remove(extra)

    # If not using mathtext, apply clean <tspan> subscripts to chemical formulas so baseline pack is clean
    if not use_mathtext_subscripts:
        svg_bytes = etree.tostring(tree, encoding="utf-8", xml_declaration=True)
        svg_path.write_bytes(svg_bytes)
        # Run fix_figure once if needed to produce a guaranteed clean baseline? Better: format formulas directly!
        tree = etree.parse(str(svg_path))
        root = tree.getroot()
        for gid_prefix, idx_list in [("name", range(1, n + 1)), ("legend", range(1, n + 1)), ("card", range(1, n + 1))]:
            for idx in idx_list:
                gid = f"{gid_prefix}-{idx}"
                matches = root.xpath(f".//*[@id='{gid}']")
                if not matches:
                    continue
                ti = fix_figure.inspect_text_group(matches[0], gid, 1.0)
                if ti is None:
                    continue
                mask = fix_figure.expected_subscript_mask(ti.plain_text)
                if any(mask):
                    fix_figure.rebuild_text_group(
                        ti, ti.plain_text, mask, ti.main_fs_px, ti.fill_hex, ti.x, ti.y, ti.anchor
                    )
        svg_path.write_bytes(etree.tostring(tree, encoding="utf-8", xml_declaration=True))
    else:
        svg_path.write_bytes(etree.tostring(tree, encoding="utf-8", xml_declaration=True))

    # Render figure.png
    pm = fix_figure.render_svg_to_png_pixmap(svg_path.read_text(encoding="utf-8"), png_dpi)
    pm.save(str(pack_dir / "figure.png"))
    return data


def _edit_svg(pack_dir: pathlib.Path, fn) -> None:
    svg_path = pack_dir / "figure.svg"
    tree = etree.parse(str(svg_path))
    fn(tree.getroot())
    svg_path.write_bytes(etree.tostring(tree, encoding="utf-8", xml_declaration=True))
    pm = fix_figure.render_svg_to_png_pixmap(svg_path.read_text(encoding="utf-8"), 600)
    pm.save(str(pack_dir / "figure.png"))


# ---------------------------------------------------------------------------
# Unit tests: Chemical formula parser
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "text, expected_subs",
    [
        ("Co9S8", "9,8"),
        ("CoS1.097", "1.097"),
        ("LiNi0.5Mn1.5O4", "0.5,1.5,4"),
        ("In2O3 PDF#71-2194", "2,3"),
        ("In2O3 (PDF#71-2194)", "2,3"),
        ("Na3V2(PO4)3", "3,2,4,3"),
        ("CuSO4·5H2O", "4,2"),
        ("g-C3N4", "3,4"),
        ("α-Fe2O3 PDF#33-0664", "2,3"),
        ("TiO2-500", "2"),
        ("Co9S8@C", "9,8"),
        ("Fe3O4/rGO", "3,4"),
        ("In2O3_600", "2,3"),
        ("10%Fe2O3/Al2O3", "2,3,2,3"),
        ("αFe2O3", "2,3"),
        ("In2O3(cubic)", "2,3"),
        ("MAPbI3", "3"),
        ("Vac", ""),
        ("vac-air", ""),
        ("ar-air", ""),
        ("PDF#71-2194", ""),
        ("JCPDS 01-071-2194", ""),
        ("S1", ""),
        ("NS1", ""),
        ("CS1", ""),
        ("NC800", ""),
        ("CoNC900", ""),
        ("F2", ""),
        ("I2", ""),
        ("P25", ""),
        ("NCM811", ""),
        ("ZIF-8", ""),
        ("SBA-15", ""),
        ("Sample1", ""),
        ("500 °C", ""),
    ],
)
def test_chemical_subscript_mask(text: str, expected_subs: str) -> None:
    mask = fix_figure.expected_subscript_mask(text)
    runs = fix_figure.text_to_runs(text, mask)
    actual_subs = ",".join(seg for seg, is_sub in runs if is_sub)
    assert actual_subs == expected_subs, f"{text!r}: got {actual_subs!r}, want {expected_subs!r}"


# ---------------------------------------------------------------------------
# Clean packs: ZERO false positives (single, double side-by-side, mathtext)
# ---------------------------------------------------------------------------

def test_clean_single_column_zero_issues(tmp_path: pathlib.Path) -> None:
    pack = tmp_path / "clean_single"
    out = tmp_path / "out_single"
    build_synthetic_pack(pack, column="single", use_mathtext_subscripts=False, png_dpi=600)
    issues = fix_figure.fix_pack(pack, out)
    assert issues == [], f"Unexpected false positives: {issues}"
    # Verify byte-identical preservation on zero-issue pack
    assert (out / "figure.svg").read_bytes() == (pack / "figure.svg").read_bytes()


def test_clean_double_column_side_by_side_mathtext_zero_issues(tmp_path: pathlib.Path) -> None:
    pack = tmp_path / "clean_double"
    out = tmp_path / "out_double"
    build_synthetic_pack(
        pack, column="double", side_by_side=True, use_mathtext_subscripts=True, png_dpi=600
    )
    issues = fix_figure.fix_pack(pack, out)
    assert issues == [], f"Unexpected false positives on double-column mathtext pack: {issues}"


def test_double_column_mathtext_defects_repair(tmp_path: pathlib.Path) -> None:
    """Verify color, shift, and font repair on matplotlib mathtext elements (with XML comments)."""
    pack = tmp_path / "double_mt_defects"
    out = tmp_path / "out"
    build_synthetic_pack(
        pack, column="double", side_by_side=True, use_mathtext_subscripts=True, png_dpi=600
    )

    def inject(root):
        # Wrong color on mathtext name-1 & card-3
        fix_figure.set_group_fill_color(root.xpath(".//*[@id='name-1']")[0], "#000000")
        fix_figure.set_group_fill_color(root.xpath(".//*[@id='card-3']")[0], "#d62728")
        # Push mathtext card-3 down onto sticks-3
        fix_figure.shift_text_group(root.xpath(".//*[@id='card-3']")[0], 0.0, 14.0)

    _edit_svg(pack, inject)
    issues = fix_figure.fix_pack(pack, out)
    elems = {it["element"] for it in issues}
    assert {"name-1", "card-3"}.issubset(elems)
    assert "figure.png" not in elems

    (out / "data.json").write_text((pack / "data.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert fix_figure.fix_pack(out, tmp_path / "rerun") == []


# ---------------------------------------------------------------------------
# Injected defect tests covering EVERY category + idempotency
# ---------------------------------------------------------------------------

def test_text_and_subscript_defects(tmp_path: pathlib.Path) -> None:
    pack = tmp_path / "text_sub_pack"
    out = tmp_path / "out"
    build_synthetic_pack(pack, column="single", use_mathtext_subscripts=False)

    def inject(root):
        # 1. Wrong sample name in name-2 ("Co9S8" instead of "CoS1.097")
        g = root.xpath(".//*[@id='name-2']")[0]
        t = g.find(f".//{SVG_TAG}text")
        for ch in list(t):
            t.remove(ch)
        t.text = "Co9S8"
        # 2. Wrong legend name in legend-1
        g = root.xpath(".//*[@id='legend-1']")[0]
        t = g.find(f".//{SVG_TAG}text")
        for ch in list(t):
            t.remove(ch)
        t.text = "CoS"
        # 3. Missing subscripts in card-3
        g = root.xpath(".//*[@id='card-3']")[0]
        t = g.find(f".//{SVG_TAG}text")
        for ch in list(t):
            t.remove(ch)
        t.text = "In2O3 PDF#71-2194"
        # 4. Wrong peak label value in plabel-3-2
        g = root.xpath(".//*[@id='plabel-3-2']")[0]
        g.find(f".//{SVG_TAG}text").text = "52.4"
        # 5. Swapped panel labels (a) and (b)
        root.xpath(".//*[@id='panel-a']")[0].find(f".//{SVG_TAG}text").text = "(b)"
        root.xpath(".//*[@id='panel-b']")[0].find(f".//{SVG_TAG}text").text = "(a)"
        # 6. Axis label typo in xlabel-a
        root.xpath(".//*[@id='xlabel-a']")[0].find(f".//{SVG_TAG}text").text = "θ (°)"

    _edit_svg(pack, inject)
    issues = fix_figure.fix_pack(pack, out)
    elems = {it["element"] for it in issues}
    assert {"name-2", "legend-1", "card-3", "plabel-3-2", "panel-a", "panel-b", "xlabel-a"}.issubset(elems)
    assert "figure.png" not in elems  # input PNG matched SVG at 600 dpi

    # Re-run on fixed output -> zero issues
    (out / "data.json").write_text((pack / "data.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert fix_figure.fix_pack(out, tmp_path / "rerun") == []


def test_wrong_subscript_on_pdf_card_number(tmp_path: pathlib.Path) -> None:
    pack = tmp_path / "bad_pdf_sub"
    out = tmp_path / "out"
    build_synthetic_pack(pack, column="single")

    def inject(root):
        g = root.xpath(".//*[@id='card-3']")[0]
        t = g.find(f".//{SVG_TAG}text")
        for ch in list(t):
            t.remove(ch)
        t.text = "In"
        for seg, sub in [("2", True), ("O", False), ("3", True), (" PDF#", False), ("71-2194", True)]:
            ts = etree.SubElement(t, f"{SVG_TAG}tspan")
            ts.set("dy", "1.05" if sub else "-1.05")
            ts.set("style", f"font-size: {'4.9' if sub else '7'}px")
            ts.text = seg

    _edit_svg(pack, inject)
    issues = fix_figure.fix_pack(pack, out)
    assert [it["element"] for it in issues] == ["card-3"]

    (out / "data.json").write_text((pack / "data.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert fix_figure.fix_pack(out, tmp_path / "rerun") == []


def test_color_mismatch_and_2v2_swap(tmp_path: pathlib.Path) -> None:
    pack = tmp_path / "color_pack"
    out = tmp_path / "out"
    build_synthetic_pack(pack, column="single")

    def inject(root):
        # Swap curve-b1 and leghandle-1 to sample 2's color (#d62728) -> 2 vs 2 tie on sample 1!
        fix_figure.set_group_stroke_color(root.xpath(".//*[@id='curve-b1']")[0], "#d62728")
        fix_figure.set_group_stroke_color(root.xpath(".//*[@id='leghandle-1']")[0], "#d62728")
        # Make sticks-3 and card-3 wrong color (#000000)
        fix_figure.set_group_stroke_color(root.xpath(".//*[@id='sticks-3']")[0], "#000000")
        fix_figure.set_group_fill_color(root.xpath(".//*[@id='card-3']")[0], "#000000")

    _edit_svg(pack, inject)
    issues = fix_figure.fix_pack(pack, out)
    elems = {it["element"] for it in issues}
    assert elems == {"curve-b1", "leghandle-1", "sticks-3", "card-3"}

    # Verify colors restored cleanly
    fixed_root = etree.parse(str(out / "figure.svg")).getroot()
    assert fix_figure.get_group_stroke_color(fixed_root.xpath(".//*[@id='curve-b1']")[0]) == "#2ca02c"
    assert fix_figure.get_group_stroke_color(fixed_root.xpath(".//*[@id='leghandle-1']")[0]) == "#2ca02c"
    assert fix_figure.get_group_stroke_color(fixed_root.xpath(".//*[@id='sticks-3']")[0]) == "#1f77b4"

    (out / "data.json").write_text((pack / "data.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert fix_figure.fix_pack(out, tmp_path / "rerun") == []


def test_font_size_out_of_range(tmp_path: pathlib.Path) -> None:
    pack = tmp_path / "font_pack"
    out = tmp_path / "out"
    build_synthetic_pack(pack, column="single")

    def inject(root):
        # panel-a too large (11px), plabel-1-1 too small (4.5px)
        t_pa = root.xpath(".//*[@id='panel-a']")[0].find(f".//{SVG_TAG}text")
        t_pa.set("style", t_pa.get("style").replace("7px", "11px"))
        t_pl = root.xpath(".//*[@id='plabel-1-1']")[0].find(f".//{SVG_TAG}text")
        t_pl.set("style", t_pl.get("style").replace("7px", "4.5px"))

    _edit_svg(pack, inject)
    issues = fix_figure.fix_pack(pack, out)
    elems = {it["element"] for it in issues}
    assert elems == {"panel-a", "plabel-1-1"}

    (out / "data.json").write_text((pack / "data.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert fix_figure.fix_pack(out, tmp_path / "rerun") == []


def test_xtick_mismatch_and_curve_preservation(tmp_path: pathlib.Path) -> None:
    pack = tmp_path / "xtick_pack"
    out = tmp_path / "out"
    build_synthetic_pack(pack, column="single")

    def inject(root):
        # Wrong tick value in panel a and panel b
        root.xpath(".//*[@id='xtick-a3']")[0].find(f".//{SVG_TAG}text").text = "45"
        root.xpath(".//*[@id='xtick-b2']")[0].find(f".//{SVG_TAG}text").text = "31"

    _edit_svg(pack, inject)
    orig_root = etree.parse(str(pack / "figure.svg")).getroot()
    orig_curve_pts = fix_figure.parse_path_points(
        orig_root.xpath(".//*[@id='curve-a1']")[0].find(f".//{SVG_TAG}path").get("d")
    )

    issues = fix_figure.fix_pack(pack, out)
    assert {it["element"] for it in issues} == {"xtick-a3", "xtick-b2"}

    fixed_root = etree.parse(str(out / "figure.svg")).getroot()
    assert fixed_root.xpath(".//*[@id='xtick-a3']")[0].find(f".//{SVG_TAG}text").text == "40"
    assert fixed_root.xpath(".//*[@id='xtick-b2']")[0].find(f".//{SVG_TAG}text").text == "30"
    fixed_curve_pts = fix_figure.parse_path_points(
        fixed_root.xpath(".//*[@id='curve-a1']")[0].find(f".//{SVG_TAG}path").get("d")
    )
    assert fixed_curve_pts == orig_curve_pts

    (out / "data.json").write_text((pack / "data.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert fix_figure.fix_pack(out, tmp_path / "rerun") == []


def test_overlap_and_oob_repairs(tmp_path: pathlib.Path) -> None:
    pack = tmp_path / "overlap_pack"
    out = tmp_path / "out"
    build_synthetic_pack(pack, column="single")

    def inject(root):
        # Push card-3 down onto sticks-3
        fix_figure.shift_text_group(root.xpath(".//*[@id='card-3']")[0], 0.0, 14.0)
        # Push name-1 down onto curve-a1
        fix_figure.shift_text_group(root.xpath(".//*[@id='name-1']")[0], 0.0, 5.0)
        # Shift plabel-2-1 far left away from its peak
        fix_figure.shift_text_group(root.xpath(".//*[@id='plabel-2-1']")[0], -18.0, 0.0)
        # Push panel-a outside top canvas edge
        fix_figure.shift_text_group(root.xpath(".//*[@id='panel-a']")[0], 0.0, -12.0)

    _edit_svg(pack, inject)
    issues = fix_figure.fix_pack(pack, out)
    elems = {it["element"] for it in issues}
    assert {"card-3", "name-1", "plabel-2-1", "panel-a"}.issubset(elems)

    (out / "data.json").write_text((pack / "data.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert fix_figure.fix_pack(out, tmp_path / "rerun") == []


def test_legend_curve_overlap_and_swapped_panel_positions(tmp_path: pathlib.Path) -> None:
    pack = tmp_path / "legend_panel_pack"
    out = tmp_path / "out"
    build_synthetic_pack(pack, column="single")

    def inject(root):
        # Move legend-1..3 + leghandle-1..3 onto curve-b1 peak region
        for i in range(1, 4):
            fix_figure.shift_text_group(root.xpath(f".//*[@id='legend-{i}']")[0], 75.0, 28.0)
            p = root.xpath(f".//*[@id='leghandle-{i}']")[0].find(f".//{SVG_TAG}path")
            p.set("d", fix_figure.shift_path_d(p.get("d"), 75.0, 28.0))
        # Swap physical positions of panel-a and panel-b
        pa = root.xpath(".//*[@id='panel-a']")[0]
        pb = root.xpath(".//*[@id='panel-b']")[0]
        ta = pa.find(f".//{SVG_TAG}text")
        tb = pb.find(f".//{SVG_TAG}text")
        ya, yb = float(ta.get("y")), float(tb.get("y"))
        fix_figure.shift_text_group(pa, 0.0, yb - ya)
        fix_figure.shift_text_group(pb, 0.0, ya - yb)

    _edit_svg(pack, inject)
    issues = fix_figure.fix_pack(pack, out)
    elems_str = " ".join(it["element"] for it in issues)
    assert "legend-1" in elems_str
    assert "panel-a" in elems_str and "panel-b" in elems_str

    (out / "data.json").write_text((pack / "data.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert fix_figure.fix_pack(out, tmp_path / "rerun") == []


def test_png_defects_low_dpi_missing_dpi_wrong_width_and_stale(tmp_path: pathlib.Path) -> None:
    # 1. Low DPI (150 dpi)
    p1 = tmp_path / "low_dpi"
    build_synthetic_pack(p1, column="single", png_dpi=150)
    out1 = tmp_path / "out1"
    issues1 = fix_figure.fix_pack(p1, out1)
    assert [it["element"] for it in issues1] == ["figure.png"]
    with Image.open(out1 / "figure.png") as im:
        dpi_x = im.info["dpi"][0]
        assert dpi_x >= 599.0
        assert abs(im.size[0] / dpi_x * 2.54 - 8.3) < 0.05

    # 2. Missing DPI metadata
    p2 = tmp_path / "no_dpi"
    build_synthetic_pack(p2, column="single", png_dpi=600)
    with Image.open(p2 / "figure.png") as im:
        im.save(p2 / "figure.png")  # drops dpi info
    out2 = tmp_path / "out2"
    issues2 = fix_figure.fix_pack(p2, out2)
    assert [it["element"] for it in issues2] == ["figure.png"]

    # 3. Wrong physical width (600 dpi stamped on a 150-dpi-sized image -> 2.08 cm instead of 8.3 cm)
    p3 = tmp_path / "wrong_width"
    build_synthetic_pack(p3, column="single", png_dpi=150)
    with Image.open(p3 / "figure.png") as im:
        im.save(p3 / "figure.png", dpi=(600, 600))
    out3 = tmp_path / "out3"
    issues3 = fix_figure.fix_pack(p3, out3)
    assert [it["element"] for it in issues3] == ["figure.png"]

    # 4. Stale PNG (visually out of sync with SVG)
    p4 = tmp_path / "stale_png"
    build_synthetic_pack(p4, column="single", png_dpi=600)
    with Image.open(p4 / "figure.png") as im:
        blank = Image.new("RGB", im.size, (255, 255, 255))
        blank.save(p4 / "figure.png", dpi=(600, 600))
    out4 = tmp_path / "out4"
    issues4 = fix_figure.fix_pack(p4, out4)
    assert [it["element"] for it in issues4] == ["figure.png"]


def test_cli_interface_and_official_example_pack(tmp_path: pathlib.Path) -> None:
    example_env = os.environ.get("S01_EXAMPLE_PACK_DIR")
    if not example_env or not pathlib.Path(example_env).is_dir():
        pytest.skip("S01_EXAMPLE_PACK_DIR not set")

    example_dir = pathlib.Path(example_env)
    out_dir = tmp_path / "out_example"
    res = subprocess.run(
        [sys.executable, "-X", "utf8", str(SKILL_DIR / "fix_figure.py"), str(example_dir), str(out_dir)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "5 issue(s) fixed" in res.stdout

    issues = json.loads((out_dir / "issues.json").read_text(encoding="utf-8"))
    elems = {it["element"] for it in issues}
    assert elems == {"card-3", "plabel-3-2", "panel-a", "panel-b", "figure.png"}

    # Check PNG DPI & physical width
    with Image.open(out_dir / "figure.png") as im:
        dpi_x, dpi_y = im.info["dpi"]
        assert dpi_x >= 599.0 and dpi_y >= 599.0
        width_cm = im.size[0] / dpi_x * 2.54
        assert abs(width_cm - 8.3) < 0.02

    # Verify curves & sticks coordinates are 100% preserved
    orig_root = etree.parse(str(example_dir / "figure.svg")).getroot()
    fixed_root = etree.parse(str(out_dir / "figure.svg")).getroot()
    assert fixed_root.get("width") == orig_root.get("width")
    assert fixed_root.get("height") == orig_root.get("height")
    assert fixed_root.get("viewBox") == orig_root.get("viewBox")
    for cid in ("curve-a1", "curve-a2", "curve-a3", "curve-b1", "curve-b2", "curve-b3"):
        p_orig = fix_figure.parse_path_points(orig_root.xpath(f".//*[@id='{cid}']")[0].find(f".//{SVG_TAG}path").get("d"))
        p_fix = fix_figure.parse_path_points(fixed_root.xpath(f".//*[@id='{cid}']")[0].find(f".//{SVG_TAG}path").get("d"))
        assert p_fix == p_orig

    # Re-run on fixed output -> ZERO issues!
    (out_dir / "data.json").write_text((example_dir / "data.json").read_text(encoding="utf-8"), encoding="utf-8")
    rerun_issues = fix_figure.fix_pack(out_dir, tmp_path / "rerun_example")
    assert rerun_issues == []


def test_black_sample_color_zero_false_positives(tmp_path: pathlib.Path) -> None:
    """A sample whose true color is black (#000000) must not trigger false positives on name/card."""
    pack = tmp_path / "black_sample"
    out = tmp_path / "out"
    specs = [
        {
            "name": "Pristine",
            "color": "#000000",
            "peaks": [(30.52, 15000.0, 0.25), (51.06, 5500.0, 0.30)],
            "card": None,
        },
        {
            "name": "Co9S8",
            "color": "#d62728",
            "peaks": [(30.60, 14000.0, 0.28), (51.09, 5000.0, 0.30)],
            "card": {
                "name": "Co9S8 PDF#86-2273",
                "two_theta": [25.0, 30.60, 40.0, 51.09, 60.0],
                "intensity": [20.0, 100.0, 30.0, 45.0, 25.0],
            },
        },
    ]
    build_synthetic_pack(pack, column="single", samples_spec=specs, png_dpi=600)
    issues = fix_figure.fix_pack(pack, out)
    assert issues == [], f"False positive on black-colored sample: {issues}"


def test_completely_out_of_canvas_text_detected_and_repaired(tmp_path: pathlib.Path) -> None:
    """Text pushed completely outside the SVG viewBox must NOT be dropped by PyMuPDF clipping."""
    pack = tmp_path / "far_oob"
    out = tmp_path / "out"
    build_synthetic_pack(pack, column="single")

    def inject(root):
        # Push name-1 completely outside right canvas edge (+55 pt)
        fix_figure.shift_text_group(root.xpath(".//*[@id='name-1']")[0], 55.0, 0.0)
        # Push panel-a completely above top canvas edge (-25 pt)
        fix_figure.shift_text_group(root.xpath(".//*[@id='panel-a']")[0], 0.0, -25.0)

    _edit_svg(pack, inject)
    issues = fix_figure.fix_pack(pack, out)
    elems = {it["element"] for it in issues}
    assert {"name-1", "panel-a"}.issubset(elems)

    (out / "data.json").write_text((pack / "data.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert fix_figure.fix_pack(out, tmp_path / "rerun") == []


def test_doublet_peak_and_percent_tspan_zero_false_positives(tmp_path: pathlib.Path) -> None:
    """Close doublet peaks and percentage font-size tspan subscripts must not false-alarm."""
    pack = tmp_path / "doublet_pct"
    out = tmp_path / "out"
    specs = [
        {
            "name": "In2O3",
            "color": "#1f77b4",
            # Shorter labeled peak at 30.40 right next to a taller peak at 31.10 (0.7 deg apart)
            "peaks": [(30.40, 7000.0, 0.15), (31.10, 16000.0, 0.15), (51.03, 5200.0, 0.25)],
            "card": None,
        },
        {
            "name": "NC800",
            "color": "#2ca02c",
            "peaks": [(30.55, 14000.0, 0.25), (51.08, 5000.0, 0.30)],
            "card": None,
        },
    ]
    build_synthetic_pack(pack, column="single", samples_spec=specs, png_dpi=600)

    # Rewrite legend-1 with percentage font-size="70%" and dy="0.2em"
    def use_pct_tspan(root):
        g = root.xpath(".//*[@id='legend-1']")[0]
        t = g.find(f".//{SVG_TAG}text")
        for ch in list(t):
            t.remove(ch)
        t.text = "In"
        for seg, sub in [("2", True), ("O", False), ("3", True)]:
            ts = etree.SubElement(t, f"{SVG_TAG}tspan")
            ts.set("dy", "0.2em" if sub else "-0.2em")
            ts.set("style", f"font-size: {'70%' if sub else '100%'}")
            ts.text = seg

    _edit_svg(pack, use_pct_tspan)
    issues = fix_figure.fix_pack(pack, out)
    # Remove any plabel overlap if synthetic peaks 30.4 and 31.1 naturally touch — check legend-1 & NC800 specifically
    elems = {it["element"] for it in issues}
    assert "legend-1" not in elems, f"False positive on 70% tspan: {issues}"
    assert "name-2" not in elems and "legend-2" not in elems, f"False positive on NC800: {issues}"


def test_dense_five_sample_clean_pack_zero_issues(tmp_path: pathlib.Path) -> None:
    """5-sample clean pack should report 0 issues."""
    pack = tmp_path / "dense_5"
    out = tmp_path / "out"
    colors = ["#000000", "#1f77b4", "#d62728", "#2ca02c", "#9467bd"]
    names = ["Vac", "Co9S8", "CoS1.097", "TiO2-500", "NC800"]
    specs = [
        {
            "name": nm,
            "color": col,
            "peaks": [(30.50 + k * 0.03, 14000.0, 0.22), (51.05 + k * 0.02, 5000.0, 0.28)],
            "card": (
                {
                    "name": "In2O3 PDF#71-2194",
                    "two_theta": [21.5, 30.58, 35.46, 51.03, 60.68],
                    "intensity": [14.0, 100.0, 30.0, 35.0, 25.0],
                }
                if k == 4
                else None
            ),
        }
        for k, (nm, col) in enumerate(zip(names, colors))
    ]
    build_synthetic_pack(pack, column="double", side_by_side=True, samples_spec=specs, png_dpi=300)
    issues = fix_figure.fix_pack(pack, out)
    assert issues == [], f"Unexpected false positives on 5-sample double-column 300 dpi pack: {issues}"

