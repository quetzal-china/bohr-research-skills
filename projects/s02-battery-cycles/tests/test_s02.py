"""Comprehensive deterministic SVG & numerical verification suite for s02-battery-cycles."""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = PROJECT_ROOT / "skill"
PLOT_SCRIPT = SKILL_DIR / "plot_cycles.py"
sys.path.insert(0, str(SKILL_DIR))

import plot_cycles  # noqa: E402

SVG_NS = "{http://www.w3.org/2000/svg}"
XLINK_NS = "{http://www.w3.org/1999/xlink}"


# ---------------------------------------------------------------------------
# SVG XML Parsing & Deterministic Audit Helpers
# ---------------------------------------------------------------------------

def _parse_pt(val: str) -> float:
    m = re.match(r"^\s*([0-9.]+)\s*(pt|px)?\s*$", val)
    assert m, f"Unexpected SVG dimension value: {val!r}"
    return float(m.group(1))


def _hex_to_lab(hex_color: str) -> np.ndarray:
    h = hex_color.strip().lstrip("#")
    rgb = np.array([int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)])
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    mat = np.array(
        [
            [0.4124564, 0.3575761, 0.1804375],
            [0.2126729, 0.7151522, 0.0721750],
            [0.0193339, 0.1191920, 0.9503041],
        ]
    )
    xyz = (mat @ lin) / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, xyz ** (1.0 / 3.0), 7.787 * xyz + 16.0 / 116.0)
    return np.array([116.0 * f[1] - 16.0, 500.0 * (f[0] - f[1]), 200.0 * (f[1] - f[2])])


def _parse_style(style_str: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for part in style_str.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def _extract_path_points(d_str: str) -> List[Tuple[float, float]]:
    """Extract all (x, y) vertices from M/L commands in an SVG path."""
    tokens = re.findall(r"[MLZmlz]|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", d_str)
    pts: List[Tuple[float, float]] = []
    i = 0
    cmd = None
    while i < len(tokens):
        t = tokens[i]
        if t in "MLZmlz":
            cmd = t
            i += 1
            continue
        if cmd in ("M", "L"):
            x = float(tokens[i])
            y = float(tokens[i + 1])
            pts.append((x, y))
            i += 2
        else:
            i += 1
    return pts


def _extract_group_stroke_color(group_el: ET.Element) -> Optional[str]:
    for p in group_el.iter(f"{SVG_NS}path"):
        st = _parse_style(p.attrib.get("style", ""))
        if "stroke" in st and st["stroke"] != "none":
            return st["stroke"]
    return None


def _extract_group_use_points(group_el: ET.Element) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    for u in group_el.iter(f"{SVG_NS}use"):
        if "x" in u.attrib and "y" in u.attrib:
            pts.append((float(u.attrib["x"]), float(u.attrib["y"])))
    return pts


def _extract_group_path_points(group_el: ET.Element) -> List[Tuple[float, float]]:
    for p in group_el.iter(f"{SVG_NS}path"):
        if p.attrib.get("d"):
            # Skip marker symbol definitions inside <defs>
            st = _parse_style(p.attrib.get("style", ""))
            if st.get("fill") == "none" or "stroke" in st:
                return _extract_path_points(p.attrib["d"])
    return []


def _extract_text_bboxes(root: ET.Element) -> List[Tuple[str, Optional[str], Tuple[float, float, float, float]]]:
    """Extract approximate SVG bounding boxes for all <text> elements (in pt).

    Returns list of (text_content, parent_gid_or_none, (x0, y0, x1, y1)).
    """
    parent_map = {child: parent for parent in root.iter() for child in parent}
    boxes: List[Tuple[str, Optional[str], Tuple[float, float, float, float]]] = []

    for tel in root.iter(f"{SVG_NS}text"):
        # Check enclosing <g> id and transform
        par = parent_map.get(tel)
        gid = None
        tx, ty, rot_deg = 0.0, 0.0, 0.0
        cur = par
        while cur is not None:
            if gid is None and cur.attrib.get("id", "").startswith(("cyclabel-", "text_")):
                gid = cur.attrib["id"]
            tr = cur.attrib.get("transform", "")
            if tr and (tx == 0.0 and ty == 0.0 and rot_deg == 0.0):
                m_tr = re.search(r"translate\(\s*([-0-9.eE]+)\s+([-0-9.eE]+)\s*\)", tr)
                if m_tr:
                    tx, ty = float(m_tr.group(1)), float(m_tr.group(2))
                m_rot = re.search(r"rotate\(\s*([-0-9.eE]+)", tr)
                if m_rot:
                    rot_deg = float(m_rot.group(1))
            cur = parent_map.get(cur)

        tspans = list(tel.findall(f"{SVG_NS}tspan"))
        if tspans:
            # Matplotlib mathtext: positioned via enclosing <g transform="translate(x y) scale(s -s)">
            text_str = "".join((sp.text or "") for sp in tspans).strip()
            xs = [float(sp.attrib.get("x", "0")) for sp in tspans]
            ys = [float(sp.attrib.get("y", "0")) for sp in tspans]
            fs = 6.5
            for sp in tspans:
                st = _parse_style(sp.attrib.get("style", ""))
                if "font-size" in st:
                    fs = max(fs, float(re.sub(r"[^0-9.]", "", st["font-size"])))
            scale = 1.0
            if par is not None:
                m_sc = re.search(r"scale\(\s*([-0-9.eE]+)\s+([-0-9.eE]+)\s*\)", par.attrib.get("transform", ""))
                if m_sc:
                    scale = abs(float(m_sc.group(1)))
            w = (max(xs) - min(xs) + fs * 0.55) * scale
            h = fs * 0.95 * scale
            x0 = tx + min(xs) * scale
            y0 = ty - h
            boxes.append((text_str, gid, (x0, y0, x0 + w, y0 + h)))
            continue

        text_str = "".join(tel.itertext()).strip()
        if not text_str:
            continue
        st = _parse_style(tel.attrib.get("style", ""))
        fs = float(re.sub(r"[^0-9.]", "", st.get("font-size", "6.0")))
        anchor = st.get("text-anchor", "start")
        x = float(tel.attrib.get("x", "0"))
        y = float(tel.attrib.get("y", "0"))
        tr = tel.attrib.get("transform", "")
        m_rot = re.search(r"rotate\(\s*([-0-9.eE]+)", tr)
        angle = float(m_rot.group(1)) if m_rot else 0.0

        # Tight Arial average glyph width (~0.48 * fs) & cap height (~0.72 * fs)
        w = len(text_str) * fs * 0.48
        h = fs * 0.72

        if abs(angle + 90.0) < 1.0:
            # Vertical rotated -90 deg (left/right y-axis label)
            if anchor == "middle":
                by0, by1 = y - w / 2.0, y + w / 2.0
            elif anchor == "end":
                by0, by1 = y, y + w
            else:
                by0, by1 = y - w, y
            bx0, bx1 = x - h, x
        else:
            if anchor == "middle":
                bx0, bx1 = x - w / 2.0, x + w / 2.0
            elif anchor == "end":
                bx0, bx1 = x - w, x
            else:
                bx0, bx1 = x, x + w
            by0, by1 = y - h, y

        boxes.append((text_str, gid, (bx0, by0, bx1, by1)))
    return boxes


def _boxes_overlap(b1: Tuple[float, float, float, float], b2: Tuple[float, float, float, float], margin: float = 0.0) -> bool:
    return (b1[0] + margin < b2[2] and b1[2] - margin > b2[0] and b1[1] + margin < b2[3] and b1[3] - margin > b2[1])


def _get_axes_clip_box(root: ET.Element, group_el: ET.Element) -> Tuple[float, float, float, float]:
    """Find the SVG (x0, y0, x1, y1) bounding box of the clip-path protecting an axes artist."""
    clip_id = None
    for el in group_el.iter():
        cp = el.attrib.get("clip-path", "")
        m = re.search(r"url\(#([^)]+)\)", cp)
        if m:
            clip_id = m.group(1)
            break
    assert clip_id is not None, f"No clip-path found on {group_el.attrib.get('id')}"
    clip_el = root.find(f".//{SVG_NS}clipPath[@id='{clip_id}']")
    assert clip_el is not None, f"clipPath #{clip_id} not found in SVG"
    rect = clip_el.find(f"{SVG_NS}rect")
    assert rect is not None
    x = float(rect.attrib["x"])
    y = float(rect.attrib["y"])
    w = float(rect.attrib["width"])
    h = float(rect.attrib["height"])
    return (x, y, x + w, y + h)


def audit_svg(
    svg_path: Path,
    expected_width_cm: float,
    expected_chg_cycles: List[int],
    expected_dchg_cycles: List[int],
    expected_label_cycles: List[int],
    forbidden_cycles: List[int],
    expected_ret_count: int,
    expected_ce_count: int,
) -> ET.Element:
    """Run full deterministic Nature & gid compliance audit on generated figure.svg."""
    assert svg_path.exists(), f"Missing SVG: {svg_path}"
    tree = ET.parse(svg_path)
    root = tree.getroot()

    # 1. Exact width == width_cm
    w_pt = _parse_pt(root.attrib["width"])
    h_pt = _parse_pt(root.attrib["height"])
    expected_w_pt = expected_width_cm / 2.54 * 72.0
    assert abs(w_pt - expected_w_pt) < 0.15, f"SVG width {w_pt:.2f}pt != expected {expected_w_pt:.2f}pt"

    # 2. Editable text (Arial, 5-7 pt except superscripts)
    text_els = list(root.iter(f"{SVG_NS}text"))
    assert len(text_els) >= 12, f"Too few <text> elements ({len(text_els)}); text may have been converted to paths"

    all_text_concat = []
    for tel in text_els:
        tspans = list(tel.findall(f"{SVG_NS}tspan"))
        if tspans:
            txt = "".join((sp.text or "") for sp in tspans)
            all_text_concat.append(txt)
            # Determine baseline y of mathtext (mode of y values)
            ys = [round(float(sp.attrib.get("y", "0")), 2) for sp in tspans]
            base_y = max(set(ys), key=ys.count)
            for sp in tspans:
                st = _parse_style(sp.attrib.get("style", ""))
                ff = st.get("font-family", "")
                assert "arial" in ff.lower(), f"Non-Arial tspan font-family: {ff!r}"
                fs = float(re.sub(r"[^0-9.]", "", st["font-size"]))
                sp_y = round(float(sp.attrib.get("y", "0")), 2)
                if abs(sp_y - base_y) < 0.5:
                    assert 5.0 <= fs <= 7.0, f"Main text font size {fs}pt outside [5, 7]pt in {txt!r}"
                else:
                    # Superscript/subscript exempted from 5-7pt floor, still reasonable
                    assert 3.0 <= fs <= 7.0, f"Superscript font size {fs}pt unreasonable"
        else:
            txt = "".join(tel.itertext())
            all_text_concat.append(txt)
            st = _parse_style(tel.attrib.get("style", ""))
            ff = st.get("font-family", "")
            assert "arial" in ff.lower(), f"Non-Arial text font-family: {ff!r} for {txt!r}"
            fs = float(re.sub(r"[^0-9.]", "", st["font-size"]))
            assert 5.0 <= fs <= 7.0, f"Font size {fs}pt outside [5, 7]pt for {txt!r}"

    joined = re.sub(r"\s+", " ", " ".join(all_text_concat))
    assert "Specific capacity" in joined and "mAh" in joined, f"Missing specific capacity label in {joined}"
    assert "Voltage (V)" in joined, f"Missing Voltage (V) label in {joined}"
    assert "Cycle number" in joined, f"Missing Cycle number label in {joined}"
    assert "Capacity retention (%)" in joined, f"Missing Capacity retention (%) label in {joined}"
    assert "Coulombic efficiency (%)" in joined, f"Missing Coulombic efficiency (%) label in {joined}"

    # 3. Element gids: presence, uniqueness, absence of forbidden cycles
    all_ids = [el.attrib["id"] for el in root.iter() if "id" in el.attrib]
    assert len(all_ids) == len(set(all_ids)), "Duplicate SVG element IDs detected"

    by_id = {el.attrib["id"]: el for el in root.iter() if "id" in el.attrib}

    cycle_colors: Dict[int, str] = {}
    curve_boxes: List[Tuple[float, float, float, float]] = []

    for cid in expected_chg_cycles:
        gid = f"chg-{cid}"
        assert gid in by_id, f"Missing {gid}"
        pts = _extract_group_path_points(by_id[gid])
        assert len(pts) >= 2, f"{gid} has fewer than 2 vertices"
        col = _extract_group_stroke_color(by_id[gid])
        assert col is not None
        cycle_colors[cid] = col
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        curve_boxes.append((min(xs), min(ys), max(xs), max(ys)))

    for cid in expected_dchg_cycles:
        gid = f"dchg-{cid}"
        assert gid in by_id, f"Missing {gid}"
        pts = _extract_group_path_points(by_id[gid])
        assert len(pts) >= 2, f"{gid} has fewer than 2 vertices"
        col = _extract_group_stroke_color(by_id[gid])
        assert col is not None
        if cid in cycle_colors:
            assert col.lower() == cycle_colors[cid].lower(), (
                f"Cycle {cid} chg ({cycle_colors[cid]}) and dchg ({col}) must share same color"
            )
        else:
            cycle_colors[cid] = col
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        curve_boxes.append((min(xs), min(ys), max(xs), max(ys)))

    for cid in expected_label_cycles:
        gid = f"cyclabel-{cid}"
        assert gid in by_id, f"Missing {gid}"
        lbl_txt = "".join(by_id[gid].itertext()).strip()
        assert re.search(rf"\b{cid}\b", lbl_txt), f"{gid} text {lbl_txt!r} does not contain cycle {cid}"

    for cid in forbidden_cycles:
        for prefix in ("chg", "dchg", "cyclabel", "cyclead"):
            assert f"{prefix}-{cid}" not in by_id, f"Forbidden residual element {prefix}-{cid} found"

    # Distinct colors across cycles (CIELAB delta-E >= 24)
    color_list = [cycle_colors[c] for c in expected_label_cycles if c in cycle_colors]
    labs = [_hex_to_lab(c) for c in color_list]
    for i in range(len(labs)):
        for j in range(i + 1, len(labs)):
            de = float(np.linalg.norm(labs[i] - labs[j]))
            assert de >= 24.0, f"Colors {color_list[i]} and {color_list[j]} too close (delta-E={de:.1f})"

    # 4. Retention & CE point counts and strict visibility inside clip-path frame
    if expected_ret_count > 0:
        assert "retention" in by_id, "Missing retention gid"
        ret_el = by_id["retention"]
        ret_pts = _extract_group_use_points(ret_el)
        ret_path_pts = _extract_group_path_points(ret_el)
        assert len(ret_pts) == expected_ret_count, f"retention markers {len(ret_pts)} != {expected_ret_count}"
        assert len(ret_path_pts) == expected_ret_count, f"retention path pts {len(ret_path_pts)} != {expected_ret_count}"
        bx0, by0, bx1, by1 = _get_axes_clip_box(root, ret_el)
        for px, py in ret_pts:
            assert bx0 < px < bx1 and by0 < py < by1, (
                f"Retention point ({px:.2f}, {py:.2f}) not strictly inside axes ({bx0:.1f},{by0:.1f},{bx1:.1f},{by1:.1f})"
            )

    if expected_ce_count > 0:
        assert "ce" in by_id, "Missing ce gid"
        ce_el = by_id["ce"]
        ce_pts = _extract_group_use_points(ce_el)
        ce_path_pts = _extract_group_path_points(ce_el)
        assert len(ce_pts) == expected_ce_count, f"ce markers {len(ce_pts)} != {expected_ce_count}"
        assert len(ce_path_pts) == expected_ce_count, f"ce path pts {len(ce_path_pts)} != {expected_ce_count}"
        bx0, by0, bx1, by1 = _get_axes_clip_box(root, ce_el)
        for px, py in ce_pts:
            assert bx0 < px < bx1 and by0 < py < by1, (
                f"CE point ({px:.2f}, {py:.2f}) not strictly inside axes ({bx0:.1f},{by0:.1f},{bx1:.1f},{by1:.1f})"
            )

    # 5. Text inside canvas, zero pairwise text overlap, zero cyclabel/curve overlap
    text_boxes = _extract_text_bboxes(root)
    for txt, gid, b in text_boxes:
        assert b[0] >= -1.0 and b[1] >= -1.0 and b[2] <= w_pt + 1.0 and b[3] <= h_pt + 1.0, (
            f"Text {txt!r} ({gid}) clipped outside canvas: box={b}, canvas=({w_pt:.1f}, {h_pt:.1f})"
        )

    for i in range(len(text_boxes)):
        for j in range(i + 1, len(text_boxes)):
            t1, g1, b1 = text_boxes[i]
            t2, g2, b2 = text_boxes[j]
            assert not _boxes_overlap(b1, b2, margin=0.2), (
                f"Text overlap between {t1!r} ({g1}, {b1}) and {t2!r} ({g2}, {b2})"
            )

    for txt, gid, b in text_boxes:
        if gid and gid.startswith("cyclabel-"):
            for cb in curve_boxes:
                assert not _boxes_overlap(b, cb, margin=0.0), (
                    f"Cycle label {gid} ({b}) overlaps curve bbox ({cb})"
                )

    return root


# ---------------------------------------------------------------------------
# Synthetic Data Generators for Instrument Format Variants
# ---------------------------------------------------------------------------

def _make_cycle_rows(
    cycle_id: int,
    q_chg_mah: Optional[float],
    q_dchg_mah: Optional[float],
    include_cv: bool = False,
    cv_frac: float = 0.15,
    n_pts: int = 20,
    v_low: float = 2.8,
    v_high: float = 4.3,
    curr_ma: float = 0.1,
    signed_current: bool = False,
    include_rest: bool = True,
) -> List[Dict]:
    rows: List[Dict] = []
    if include_rest:
        for k in range(3):
            rows.append(
                {
                    "cycle": cycle_id,
                    "step_id": cycle_id * 10 + 1,
                    "step_type": "Rest",
                    "v": v_low + 0.5,
                    "i": 0.0,
                    "cap_single": 0.0,
                    "cap_chg": 0.0,
                    "cap_dchg": 0.0,
                }
            )
    if q_chg_mah is not None:
        q_cc = q_chg_mah * (1.0 - cv_frac) if include_cv else q_chg_mah
        for k in range(n_pts):
            frac = k / (n_pts - 1)
            rows.append(
                {
                    "cycle": cycle_id,
                    "step_id": cycle_id * 10 + 2,
                    "step_type": "CC_Chg",
                    "v": v_low + 0.6 + (v_high - v_low - 0.6) * frac,
                    "i": curr_ma,
                    "cap_single": q_cc * frac,
                    "cap_chg": q_cc * frac,
                    "cap_dchg": 0.0,
                }
            )
        if include_cv:
            q_cv = q_chg_mah * cv_frac
            for k in range(10):
                frac = k / 9.0
                rows.append(
                    {
                        "cycle": cycle_id,
                        "step_id": cycle_id * 10 + 3,
                        "step_type": "CV_Chg",
                        "v": v_high,
                        "i": curr_ma * (1.0 - 0.85 * frac),
                        "cap_single": q_cv * frac,  # resets to 0 at CV step
                        "cap_chg": q_cc + q_cv * frac,  # cumulative in dual-column mode
                        "cap_dchg": 0.0,
                    }
                )
        if include_rest:
            for k in range(3):
                rows.append(
                    {
                        "cycle": cycle_id,
                        "step_id": cycle_id * 10 + 4,
                        "step_type": "Rest",
                        "v": v_high - 0.08,
                        "i": 0.0,
                        "cap_single": 0.0,
                        "cap_chg": q_chg_mah,
                        "cap_dchg": 0.0,
                    }
                )
    if q_dchg_mah is not None:
        for k in range(n_pts):
            frac = k / (n_pts - 1)
            rows.append(
                {
                    "cycle": cycle_id,
                    "step_id": cycle_id * 10 + 5,
                    "step_type": "CC_DChg",
                    "v": v_high - 0.15 - (v_high - 0.15 - v_low) * frac,
                    "i": -curr_ma if signed_current else curr_ma,
                    "cap_single": q_dchg_mah * frac,
                    "cap_chg": q_chg_mah if q_chg_mah is not None else 0.0,
                    "cap_dchg": q_dchg_mah * frac,
                }
            )
    return rows


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------

def test_official_example_if_configured(tmp_path: Path):
    """Run strict numerical + SVG audit on official example.csv when env var is set."""
    data_dir = os.environ.get("S02_OFFICIAL_DATA_DIR")
    if not data_dir:
        pytest.skip("Set S02_OFFICIAL_DATA_DIR to test against official example dataset")

    csv_path = Path(data_dir) / "example.csv"
    req_path = Path(data_dir) / "example_request.json"
    assert csv_path.exists() and req_path.exists()

    req = json.loads(req_path.read_text(encoding="utf-8-sig"))
    out_narrow = tmp_path / "official_83"
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", str(PLOT_SCRIPT), str(csv_path), str(req_path), str(out_narrow)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"CLI failed: {proc.stderr}"

    audit_svg(
        out_narrow / "figure.svg",
        expected_width_cm=8.3,
        expected_chg_cycles=[1, 2, 5, 10, 50, 100],
        expected_dchg_cycles=[1, 2, 5, 10, 50, 100],
        expected_label_cycles=[1, 2, 5, 10, 50, 100],
        forbidden_cycles=[3, 20, 200],
        expected_ret_count=100,
        expected_ce_count=100,
    )

    # Verify exact numerical values computed by parser against raw CSV
    cycles = plot_cycles.parse_battery_data(str(csv_path), 3.27e-3)
    assert len(cycles) == 100
    assert math.isclose(cycles[1].charge.spec_cap[0], 0.0, abs_tol=1e-6)
    assert math.isclose(cycles[1].charge.spec_cap[-1], 0.7325 / 0.00327, rel_tol=1e-6)
    assert math.isclose(cycles[1].discharge.spec_cap[-1], 0.6409 / 0.00327, rel_tol=1e-6)
    assert math.isclose(cycles[100].discharge.max_cap_mah / cycles[1].discharge.max_cap_mah * 100.0, 0.5740 / 0.6409 * 100.0, rel_tol=1e-6)
    assert math.isclose(cycles[1].discharge.max_cap_mah / cycles[1].charge.max_cap_mah * 100.0, 0.6409 / 0.7325 * 100.0, rel_tol=1e-6)

    # Also audit wide 17.1 cm layout on official example
    req_wide = dict(req, width_cm=17.1)
    out_wide = tmp_path / "official_171"
    plot_cycles.plot_battery_figure(str(csv_path), req_wide, str(out_wide), save_png=False)
    audit_svg(
        out_wide / "figure.svg",
        expected_width_cm=17.1,
        expected_chg_cycles=[1, 2, 5, 10, 50, 100],
        expected_dchg_cycles=[1, 2, 5, 10, 50, 100],
        expected_label_cycles=[1, 2, 5, 10, 50, 100],
        forbidden_cycles=[3, 20, 200],
        expected_ret_count=100,
        expected_ce_count=100,
    )


def test_mv_ah_g_units_and_cc_cv_stitching_single_cap(tmp_path: Path):
    """UTF-8 BOM, reordered columns, mV/A/Ah units, mass in g, single-col CC+CV stitching."""
    all_rows = []
    for c in range(1, 11):
        all_rows.extend(_make_cycle_rows(c, q_chg_mah=0.80 - 0.01 * c, q_dchg_mah=0.72 - 0.01 * c, include_cv=True))

    df = pd.DataFrame(
        {
            "Temperature(C)": 25.0,
            "Capacity[Ah]": [r["cap_single"] / 1000.0 for r in all_rows],
            "Voltage(mV)": [r["v"] * 1000.0 for r in all_rows],
            "Step Type": [r["step_type"] for r in all_rows],
            "Current[A]": [r["i"] / 1000.0 for r in all_rows],
            "Cycle_Index": [r["cycle"] for r in all_rows],
            "Step_Index": [r["step_id"] for r in all_rows],
        }
    )
    csv_path = tmp_path / "bom_units.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")

    req = {
        "active_mass": 0.004,
        "active_mass_unit": "g",
        "cycles": [1, 2, 5, 10],
        "retention_base_cycle": 1,
        "retention_of": "discharge",
        "coulombic_efficiency": "discharge/charge",
        "width_cm": 8.3,
    }
    req_path = tmp_path / "req.json"
    req_path.write_text(json.dumps(req), encoding="utf-8")

    # Verify CC+CV stitching numerical exactness: total Q_chg = 0.79 mAh -> 197.5 mAh g^-1
    cycles = plot_cycles.parse_battery_data(str(csv_path), 0.004)
    c1_chg = cycles[1].charge
    assert c1_chg is not None
    assert len(c1_chg.spec_cap) == 30  # 20 CC + 10 CV stitched continuously
    assert math.isclose(c1_chg.spec_cap[0], 0.0, abs_tol=1e-6)
    assert math.isclose(c1_chg.spec_cap[-1], 0.79 / 0.004, rel_tol=1e-5)
    assert np.all(np.diff(c1_chg.spec_cap) >= -1e-9), "Stitched CC+CV capacity must be monotonic"
    assert math.isclose(c1_chg.voltage[-1], 4.3, abs_tol=1e-5)

    out_dir = tmp_path / "out"
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", str(PLOT_SCRIPT), str(csv_path), str(req_path), str(out_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    audit_svg(
        out_dir / "figure.svg",
        expected_width_cm=8.3,
        expected_chg_cycles=[1, 2, 5, 10],
        expected_dchg_cycles=[1, 2, 5, 10],
        expected_label_cycles=[1, 2, 5, 10],
        forbidden_cycles=[3, 50],
        expected_ret_count=10,
        expected_ce_count=10,
    )


def test_chinese_headers_and_steps(tmp_path: Path):
    """Chinese headers & step labels (恒流充电/恒压充电/恒流放电/静置), full-width unit parens, /mA.h."""
    step_map = {
        "Rest": "静置",
        "CC_Chg": "恒流充电",
        "CV_Chg": "恒压充电",
        "CC_DChg": "恒流放电",
    }
    all_rows = []
    for c in range(1, 8):
        all_rows.extend(_make_cycle_rows(c, q_chg_mah=0.50 - 0.01 * c, q_dchg_mah=0.48 - 0.01 * c, include_cv=True))

    df = pd.DataFrame(
        {
            "循环号": [r["cycle"] for r in all_rows],
            "工步状态": [step_map[r["step_type"]] for r in all_rows],
            "电压（mV）": [r["v"] * 1000.0 for r in all_rows],
            "电流(mA)": [r["i"] for r in all_rows],
            "容量/mA.h": [r["cap_single"] for r in all_rows],
        }
    )
    csv_path = tmp_path / "chinese.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8")

    req = {
        "active_mass": 2.5,
        "active_mass_unit": "mg",
        "cycles": [1, 2, 5],
        "retention_base_cycle": 1,
        "retention_of": "discharge",
        "coulombic_efficiency": "discharge/charge",
        "width_cm": 8.3,
    }
    cycles = plot_cycles.parse_battery_data(str(csv_path), 2.5e-3)
    assert math.isclose(cycles[1].charge.max_cap_mah, 0.49, rel_tol=1e-5)
    assert math.isclose(cycles[1].discharge.max_cap_mah, 0.47, rel_tol=1e-5)

    out_dir = tmp_path / "out_cn"
    plot_cycles.plot_battery_figure(str(csv_path), req, str(out_dir), save_png=False)
    audit_svg(
        out_dir / "figure.svg",
        expected_width_cm=8.3,
        expected_chg_cycles=[1, 2, 5],
        expected_dchg_cycles=[1, 2, 5],
        expected_label_cycles=[1, 2, 5],
        forbidden_cycles=[10, 50],
        expected_ret_count=7,
        expected_ce_count=7,
    )


def test_no_step_column_inferred_from_current_sign(tmp_path: Path):
    """Missing step column: infer charge (>0), discharge (<0), rest (0) from current sign + CC/CV reset."""
    all_rows = []
    for c in range(1, 11):
        all_rows.extend(
            _make_cycle_rows(
                c,
                q_chg_mah=0.60 - 0.005 * c,
                q_dchg_mah=0.58 - 0.005 * c,
                include_cv=True,
                signed_current=True,
            )
        )

    df = pd.DataFrame(
        {
            "cycle number": [r["cycle"] for r in all_rows],
            "Ewe/V": [r["v"] for r in all_rows],
            "I/mA": [r["i"] for r in all_rows],
            "Capacity/mAh": [r["cap_single"] for r in all_rows],
        }
    )
    csv_path = tmp_path / "no_step.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8")

    cycles = plot_cycles.parse_battery_data(str(csv_path), 3.0e-3)
    assert len(cycles) == 10
    # Rest excluded, CC+CV stitched even without Step Type or Step ID
    assert len(cycles[1].charge.spec_cap) == 30
    assert math.isclose(cycles[1].charge.max_cap_mah, 0.595, rel_tol=1e-5)
    assert math.isclose(cycles[1].discharge.max_cap_mah, 0.575, rel_tol=1e-5)

    req = {
        "active_mass": 3.0,
        "active_mass_unit": "mg",
        "cycles": [1, 5, 10],
        "retention_base_cycle": 1,
        "retention_of": "discharge",
        "coulombic_efficiency": "discharge/charge",
        "width_cm": 8.3,
    }
    out_dir = tmp_path / "out_nostep"
    plot_cycles.plot_battery_figure(str(csv_path), req, str(out_dir), save_png=False)
    audit_svg(
        out_dir / "figure.svg",
        expected_width_cm=8.3,
        expected_chg_cycles=[1, 5, 10],
        expected_dchg_cycles=[1, 5, 10],
        expected_label_cycles=[1, 5, 10],
        forbidden_cycles=[2, 20],
        expected_ret_count=10,
        expected_ce_count=10,
    )


def test_dual_charge_discharge_capacity_columns_and_ambiguous_cc(tmp_path: Path):
    """Dual Q charge/Q discharge columns (cumulative across CC+CV per cycle) + ambiguous 'CC'/'CV' step text."""
    all_rows = []
    for c in range(1, 9):
        all_rows.extend(
            _make_cycle_rows(
                c,
                q_chg_mah=0.90 - 0.01 * c,
                q_dchg_mah=0.86 - 0.01 * c,
                include_cv=True,
                signed_current=True,
            )
        )

    # Simulate BioLogic-like generic step text ("CC", "CV", "Rest") requiring current sign for polarity
    ambig_map = {"CC_Chg": "CC", "CV_Chg": "CV", "CC_DChg": "CC", "Rest": "Rest"}
    df = pd.DataFrame(
        {
            "Cycle": [r["cycle"] for r in all_rows],
            "Step Mode": [ambig_map[r["step_type"]] for r in all_rows],
            "Ecell/V": [r["v"] for r in all_rows],
            "<I>/mA": [r["i"] for r in all_rows],
            "Q charge/mA.h": [r["cap_chg"] for r in all_rows],
            "Q discharge/mA.h": [r["cap_dchg"] for r in all_rows],
            "Energy(mWh)": 0.123,
        }
    )
    csv_path = tmp_path / "dual_cap.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8")

    cycles = plot_cycles.parse_battery_data(str(csv_path), 4.0e-3)
    assert len(cycles) == 8
    # Cumulative dual column must NOT double-count CC capacity at CV transition
    assert math.isclose(cycles[1].charge.max_cap_mah, 0.89, rel_tol=1e-5)
    assert math.isclose(cycles[1].discharge.max_cap_mah, 0.85, rel_tol=1e-5)

    req = {
        "active_mass": 4.0,
        "active_mass_unit": "mg",
        "cycles": [1, 2, 5, 8],
        "retention_base_cycle": 1,
        "retention_of": "discharge",
        "coulombic_efficiency": "discharge/charge",
        "width_cm": 17.1,
    }
    out_dir = tmp_path / "out_dual"
    plot_cycles.plot_battery_figure(str(csv_path), req, str(out_dir), save_png=False)
    audit_svg(
        out_dir / "figure.svg",
        expected_width_cm=17.1,
        expected_chg_cycles=[1, 2, 5, 8],
        expected_dchg_cycles=[1, 2, 5, 8],
        expected_label_cycles=[1, 2, 5, 8],
        forbidden_cycles=[10, 50],
        expected_ret_count=8,
        expected_ce_count=8,
    )


def test_missing_cycle_and_half_cycles_charge_retention_and_inverse_ce(tmp_path: Path):
    """Discharge-only cycle 1, missing cycle 5, charge-only cycle 10, retention_of='charge', CE='charge/discharge'."""
    all_rows = []
    # Cycle 1: discharge ONLY (anode half-cell lithiation first)
    all_rows.extend(_make_cycle_rows(1, q_chg_mah=None, q_dchg_mah=1.20, v_low=0.01, v_high=1.5, signed_current=True))
    # Cycles 2, 3, 4, 6, 7, 8, 9: full cycles (cycle 5 MISSING!)
    for c in [2, 3, 4, 6, 7, 8, 9]:
        all_rows.extend(
            _make_cycle_rows(
                c,
                q_chg_mah=0.95 - 0.01 * c,
                q_dchg_mah=0.98 - 0.01 * c,
                v_low=0.01,
                v_high=1.5,
                signed_current=True,
            )
        )
    # Cycle 10: charge ONLY (interrupted before discharge)
    all_rows.extend(_make_cycle_rows(10, q_chg_mah=0.85, q_dchg_mah=None, v_low=0.01, v_high=1.5, signed_current=True))

    df = pd.DataFrame(
        {
            "Cycle ID": [r["cycle"] for r in all_rows],
            "Step Type": [r["step_type"] for r in all_rows],
            "Voltage(V)": [r["v"] for r in all_rows],
            "Current(mA)": [r["i"] for r in all_rows],
            "Charge_Capacity(Ah)": [r["cap_chg"] / 1000.0 for r in all_rows],
            "Discharge_Capacity(Ah)": [r["cap_dchg"] / 1000.0 for r in all_rows],
        }
    )
    csv_path = tmp_path / "incomplete.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8")

    cycles = plot_cycles.parse_battery_data(str(csv_path), 1.5e-3)
    assert 1 in cycles and cycles[1].charge is None and cycles[1].discharge is not None
    assert 5 not in cycles
    assert 10 in cycles and cycles[10].charge is not None and cycles[10].discharge is None

    req = {
        "active_mass": 1.5,
        "active_mass_unit": "mg",
        "cycles": [1, 2, 5, 10, 50],
        "retention_base_cycle": 2,
        "retention_of": "charge",
        "coulombic_efficiency": "charge/discharge",
        "width_cm": 17.1,
    }
    out_dir = tmp_path / "out_incomplete"
    plot_cycles.plot_battery_figure(str(csv_path), req, str(out_dir), save_png=False)

    # Retention of 'charge': present on cycles [2,3,4,6,7,8,9,10] -> 8 points (NOT cycle 1, NOT cycle 5!)
    # CE: present ONLY on complete cycles [2,3,4,6,7,8,9] -> 7 points (NOT 1, NOT 5, NOT 10!)
    audit_svg(
        out_dir / "figure.svg",
        expected_width_cm=17.1,
        expected_chg_cycles=[2, 10],
        expected_dchg_cycles=[1, 2],
        expected_label_cycles=[1, 2, 10],
        forbidden_cycles=[5, 50],
        expected_ret_count=8,
        expected_ce_count=7,
    )


def test_500_cycles_9_selected_high_capacity_and_activation(tmp_path: Path):
    """Stress test: 500 cycles (~25k rows), 9 selected cycles, >105% activation, fade to 35%, 2200 mAh/g."""
    rows_c, rows_st, rows_v, rows_i, rows_q = [], [], [], [], []
    n_pts = 24
    frac = np.linspace(0.0, 1.0, n_pts)
    for c in range(1, 501):
        if c == 123:
            continue  # missing cycle mid-run
        # Activation peak ~112% around cycle 10, then fade down to ~38% at cycle 500
        if c <= 10:
            scale = 1.0 + 0.012 * (c - 1)
        else:
            scale = 1.108 - 0.72 * ((c - 10) / 490.0)
        q_d = 1.10 * scale  # with 0.5 mg -> ~2200 mAh g^-1
        q_c = q_d * (1.18 if c == 1 else 1.003)

        # Charge
        rows_c.extend([c] * n_pts)
        rows_st.extend(["Charge"] * n_pts)
        rows_v.extend(0.2 + 1.0 * frac)
        rows_i.extend([0.5] * n_pts)
        rows_q.extend(q_c * frac)
        # Rest
        rows_c.extend([c, c])
        rows_st.extend(["Rest", "Rest"])
        rows_v.extend([1.1, 1.05])
        rows_i.extend([0.0, 0.0])
        rows_q.extend([0.0, 0.0])
        # Discharge
        rows_c.extend([c] * n_pts)
        rows_st.extend(["Discharge"] * n_pts)
        rows_v.extend(1.0 - 0.95 * frac)
        rows_i.extend([-0.5] * n_pts)
        rows_q.extend(q_d * frac)

    df = pd.DataFrame(
        {
            "Cycle": rows_c,
            "State": rows_st,
            "Voltage(V)": rows_v,
            "Current(mA)": rows_i,
            "Chg/DChg Capacity(mAh)": rows_q,
        }
    )
    csv_path = tmp_path / "stress500.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8")

    req = {
        "active_mass": 0.5,
        "active_mass_unit": "mg",
        "cycles": [1, 2, 5, 10, 20, 50, 100, 200, 500],
        "retention_base_cycle": 1,
        "retention_of": "discharge",
        "coulombic_efficiency": "discharge/charge",
        "width_cm": 8.3,
    }
    t0 = time.perf_counter()
    out_dir = tmp_path / "out_stress"
    plot_cycles.plot_battery_figure(str(csv_path), req, str(out_dir), save_png=False)
    elapsed = time.perf_counter() - t0
    assert elapsed < 30.0, f"500-cycle render too slow: {elapsed:.2f}s"

    audit_svg(
        out_dir / "figure.svg",
        expected_width_cm=8.3,
        expected_chg_cycles=[1, 2, 5, 10, 20, 50, 100, 200, 500],
        expected_dchg_cycles=[1, 2, 5, 10, 20, 50, 100, 200, 500],
        expected_label_cycles=[1, 2, 5, 10, 20, 50, 100, 200, 500],
        forbidden_cycles=[123, 600],
        expected_ret_count=499,
        expected_ce_count=499,
    )
