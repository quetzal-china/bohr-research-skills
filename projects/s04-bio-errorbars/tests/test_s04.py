"""Comprehensive deterministic verification suite for s04-bio-errorbars."""

from __future__ import annotations

import json
import math
import os
import re
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pytest
from scipy import stats

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = PROJECT_ROOT / "skill" / "make_plot.py"
SVG_NS = "{http://www.w3.org/2000/svg}"

# Official public example dataset (ELISA IL-6, 3 groups, 6 mice/group, 3 wells/mouse)
EXAMPLE_DESIGN = {
    "columns": {"group": "treatment", "unit": "mouse", "technical": "well", "value": "IL6_pg_mL"},
    "groups": ["Vehicle", "LPS", "LPS + Dex"],
    "paired": False,
    "error_bar": "SEM",
    "scale": "linear",
    "y_label": "Serum IL-6 (pg/mL)",
    "unit_name": "mice",
    "width_cm": 8.3,
}

EXAMPLE_CSV = """\
plate,treatment,mouse,well,IL6_pg_mL
P1,Vehicle,M01,1,53.37
P1,Vehicle,M01,2,46.66
P1,Vehicle,M01,3,54.54
P1,Vehicle,M02,1,52.15
P1,Vehicle,M02,2,50.27
P1,Vehicle,M02,3,51.29
P1,Vehicle,M03,1,36.7
P1,Vehicle,M03,2,37.64
P1,Vehicle,M03,3,40.92
P1,Vehicle,M04,1,52.9
P1,Vehicle,M04,2,53.36
P1,Vehicle,M04,3,50.2
P1,Vehicle,M05,1,32.7
P1,Vehicle,M05,2,32.13
P1,Vehicle,M05,3,35.25
P1,Vehicle,M06,1,34.33
P1,Vehicle,M06,2,34.05
P1,Vehicle,M06,3,32.17
P1,LPS,M07,1,958.1
P1,LPS,M07,2,1070
P1,LPS,M07,3,1075
P1,LPS,M08,1,994.2
P1,LPS,M08,2,923.3
P1,LPS,M08,3,959.8
P1,LPS,M09,1,1111
P1,LPS,M09,2,977.7
P1,LPS,M09,3,1073
P2,LPS,M10,1,827.5
P2,LPS,M10,2,885.9
P2,LPS,M10,3,906.3
P2,LPS,M11,1,661
P2,LPS,M11,2,677.8
P2,LPS,M11,3,676.9
P2,LPS,M12,1,970.9
P2,LPS,M12,2,1030
P2,LPS,M12,3,1049
P2,LPS + Dex,M13,1,420.6
P2,LPS + Dex,M13,2,400.2
P2,LPS + Dex,M13,3,468.9
P2,LPS + Dex,M14,1,331.8
P2,LPS + Dex,M14,2,361.1
P2,LPS + Dex,M14,3,338.4
P2,LPS + Dex,M15,1,310.1
P2,LPS + Dex,M15,2,276.3
P2,LPS + Dex,M15,3,279.3
P2,LPS + Dex,M16,1,376.9
P2,LPS + Dex,M16,2,362.4
P2,LPS + Dex,M16,3,343.5
P2,LPS + Dex,M17,1,360.3
P2,LPS + Dex,M17,2,337.1
P2,LPS + Dex,M17,3,349.5
P2,LPS + Dex,M18,1,188.5
P2,LPS + Dex,M18,2,172.2
P2,LPS + Dex,M18,3,175.3
"""


def run_cli(csv_path: Path, design_path: Path, out_dir: Path) -> None:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPT_PATH), str(csv_path), str(design_path), str(out_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=60,
    )
    assert proc.returncode == 0, f"CLI failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"


def parse_png_info(png_path: Path) -> Tuple[int, int, float, float]:
    """Return (width_px, height_px, dpi_x, dpi_y) directly from PNG binary chunks."""
    raw = png_path.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    width = height = 0
    dpi_x = dpi_y = 0.0
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8]
        cdata = raw[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height = struct.unpack(">II", cdata[:8])
        elif ctype == b"pHYs":
            ppux, ppuy, unit = struct.unpack(">IIB", cdata)
            assert unit == 1, "PNG pHYs unit must be meters"
            dpi_x = ppux * 0.0254
            dpi_y = ppuy * 0.0254
    return width, height, dpi_x, dpi_y


def _parse_pt(val: str) -> float:
    m = re.match(r"([0-9.+-eE]+)\s*pt$", val.strip())
    assert m, f"Expected pt dimension, got {val!r}"
    return float(m.group(1))


def _parse_path_vertices(d_attr: str) -> List[Tuple[float, float]]:
    tokens = re.findall(r"[MLHVZmlhvz]|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", d_attr)
    verts: List[Tuple[float, float]] = []
    i = 0
    cmd = ""
    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
            continue
        if cmd in ("M", "L"):
            verts.append((float(tokens[i]), float(tokens[i + 1])))
            i += 2
        else:
            i += 1
    return verts


def _parse_ytick_value(g_el: ET.Element) -> float:
    text_el = g_el.find(f".//{SVG_NS}text")
    assert text_el is not None, f"Missing text in {g_el.attrib.get('id')}"
    tspans = list(text_el.findall(f"{SVG_NS}tspan"))
    if tspans:
        # Handle log scientific notation 10^{exp} rendered as tspans: '1','0','exp' (with smaller font-size for exp)
        base_parts = []
        sup_parts = []
        sizes = []
        for ts in tspans:
            st = ts.attrib.get("style", "")
            m_fs = re.search(r"font-size:\s*([0-9.]+)px", st)
            fs = float(m_fs.group(1)) if m_fs else 7.0
            sizes.append(fs)
        max_fs = max(sizes)
        for ts, fs in zip(tspans, sizes):
            txt = (ts.text or "").replace("\u2212", "-")
            if fs < max_fs * 0.85:
                sup_parts.append(txt)
            else:
                base_parts.append(txt)
        base_str = "".join(base_parts).strip()
        sup_str = "".join(sup_parts).strip()
        if sup_str:
            return float(base_str) ** float(sup_str)
        return float(base_str)
    txt = "".join(text_el.itertext()).strip().replace("\u2212", "-")
    return float(txt)


def inspect_svg(svg_path: Path, design: dict) -> dict:
    """Parse figure.svg independently and reconstruct data coordinates from axis ticks."""
    root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    width_pt = _parse_pt(root.attrib["width"])
    height_pt = _parse_pt(root.attrib["height"])
    width_cm = width_pt * 2.54 / 72.0
    height_cm = height_pt * 2.54 / 72.0

    assert abs(width_cm - float(design["width_cm"])) <= 0.05, (
        f"SVG width {width_cm:.3f} cm != {design['width_cm']} cm"
    )
    assert height_cm <= 8.0 + 1e-6, f"SVG height {height_cm:.3f} cm exceeds 8.0 cm"

    # Verify svg.fonttype == 'none' (editable text nodes exist) and Arial font & 6-8 pt sizes
    svg_raw = svg_path.read_text(encoding="utf-8")
    for ff_match in re.finditer(r"font-family:\s*([^;\"]+)", svg_raw):
        assert "arial" in ff_match.group(1).lower(), (
            f"Every CSS font-family in figure.svg must include Arial, got: {ff_match.group(0)!r}"
        )

    text_els = root.findall(f".//{SVG_NS}text")
    assert len(text_els) >= len(design["groups"]) + 3, "Too few <text> elements (svg.fonttype='none' broken?)"

    all_text_strings: List[str] = []
    for te in text_els:
        txt = "".join(te.itertext()).strip()
        all_text_strings.append(txt)
        tspans = list(te.findall(f"{SVG_NS}tspan"))
        if tspans:
            fs_list = []
            for ts in tspans:
                st = ts.attrib.get("style", "")
                assert "Arial" in st, f"Expected Arial in tspan style: {st!r}"
                m_fs = re.search(r"font-size:\s*([0-9.]+)px", st)
                if m_fs:
                    fs_list.append(float(m_fs.group(1)))
            if fs_list:
                body_fs = max(fs_list)
                assert 6.0 - 1e-3 <= body_fs <= 8.0 + 1e-3, f"Body font size {body_fs} outside [6, 8]"
        else:
            st = te.attrib.get("style", "")
            assert "Arial" in st, f"Expected Arial in text style: {st!r}"
            m_fs = re.search(r"font-size:\s*([0-9.]+)px", st)
            assert m_fs, f"Missing font-size in text style: {st!r}"
            fs = float(m_fs.group(1))
            assert 6.0 - 1e-3 <= fs <= 8.0 + 1e-3, f"Font size {fs} outside [6, 8] for text {txt!r}"

    # Extract axes clipPath rect for strict containment checks
    clip_rect = None
    for cp in root.findall(f".//{SVG_NS}clipPath"):
        rect = cp.find(f"{SVG_NS}rect")
        if rect is not None:
            rx = float(rect.attrib["x"])
            ry = float(rect.attrib["y"])
            rw = float(rect.attrib["width"])
            rh = float(rect.attrib["height"])
            clip_rect = (rx, ry, rx + rw, ry + rh)
            break
    assert clip_rect is not None, "Axes clipPath rect not found"

    # Extract X ticks
    xtick_xs: List[float] = []
    xtick_labels: List[str] = []
    for g in root.findall(f".//{SVG_NS}g"):
        gid = g.attrib.get("id", "")
        if re.fullmatch(r"xtick_\d+", gid):
            use_el = g.find(f".//{SVG_NS}use")
            assert use_el is not None
            xtick_xs.append(float(use_el.attrib["x"]))
            te = g.find(f".//{SVG_NS}text")
            assert te is not None
            xtick_labels.append("".join(te.itertext()).strip())

    assert len(xtick_xs) == len(design["groups"]), (
        f"Expected {len(design['groups'])} xticks, got {len(xtick_xs)}"
    )
    # Verify left-to-right ordering of x-ticks
    assert xtick_xs == sorted(xtick_xs), "X-ticks not strictly left-to-right"

    # Extract Y ticks and fit linear/log calibration: y_svg = a * trans(y_data) + b
    ytick_svg_ys: List[float] = []
    ytick_vals: List[float] = []
    for g in root.findall(f".//{SVG_NS}g"):
        gid = g.attrib.get("id", "")
        if re.fullmatch(r"ytick_\d+", gid):
            # Major ticks have non-empty <text>
            te = g.find(f".//{SVG_NS}text")
            if te is None or not "".join(te.itertext()).strip():
                continue
            use_el = g.find(f".//{SVG_NS}use")
            assert use_el is not None
            ytick_svg_ys.append(float(use_el.attrib["y"]))
            ytick_vals.append(_parse_ytick_value(g))

    assert len(ytick_vals) >= 3, f"Need >=3 labeled major yticks to calibrate and verify scale, got {len(ytick_vals)}: {ytick_vals}"
    assert len(set(ytick_vals)) == len(ytick_vals), f"Duplicate ytick values: {ytick_vals}"
    is_log = design["scale"].strip().lower() == "log"
    y_trans = np.log10(np.asarray(ytick_vals, dtype=float)) if is_log else np.asarray(ytick_vals, dtype=float)
    y_svg_arr = np.asarray(ytick_svg_ys, dtype=float)
    slope, intercept = np.polyfit(y_trans, y_svg_arr, 1)
    assert slope < 0, "SVG y-axis should decrease as data value increases"
    pred = slope * y_trans + intercept
    ss_res = float(np.sum((y_svg_arr - pred) ** 2))
    ss_tot = float(np.sum((y_svg_arr - np.mean(y_svg_arr)) ** 2))
    r2 = 1.0 - ss_res / max(ss_tot, 1e-12)
    assert r2 > 0.9999, f"Y-axis calibration R^2 too low ({r2:.6f}) for scale={design['scale']}"

    def svg_y_to_data(y_svg: float) -> float:
        t = (y_svg - intercept) / slope
        return float(10.0 ** t) if is_log else float(t)

    # Extract marked artists by gid prefix
    pts_groups: Dict[str, List[Tuple[float, float]]] = {}
    means: Dict[str, List[Tuple[float, float]]] = {}
    errs: Dict[str, List[Tuple[float, float]]] = {}
    pairs: Dict[str, List[Tuple[float, float]]] = {}

    for g in root.findall(f".//{SVG_NS}g"):
        gid = g.attrib.get("id", "")
        if gid.startswith("pts"):
            coords = [(float(u.attrib["x"]), float(u.attrib["y"])) for u in g.findall(f".//{SVG_NS}use")]
            assert coords, f"No scatter points found inside {gid}"
            pts_groups[gid] = coords
        elif gid.startswith("mean"):
            path = g.find(f".//{SVG_NS}path")
            assert path is not None
            means[gid] = _parse_path_vertices(path.attrib["d"])
        elif gid.startswith("err"):
            path = g.find(f".//{SVG_NS}path")
            assert path is not None
            errs[gid] = _parse_path_vertices(path.attrib["d"])
        elif gid.startswith("pair"):
            path = g.find(f".//{SVG_NS}path")
            assert path is not None
            pairs[gid] = _parse_path_vertices(path.attrib["d"])

    # Verify all data marks are strictly inside axes clip rect
    cx0, cy0, cx1, cy1 = clip_rect
    for gid, coords in list(pts_groups.items()) + list(means.items()) + list(errs.items()) + list(pairs.items()):
        for px, py in coords:
            assert cx0 - 0.5 <= px <= cx1 + 0.5, f"{gid} x={px} outside clip [{cx0}, {cx1}]"
            assert cy0 - 0.5 <= py <= cy1 + 0.5, f"{gid} y={py} outside clip [{cy0}, {cy1}]"

    return {
        "width_cm": width_cm,
        "height_cm": height_cm,
        "xtick_xs": xtick_xs,
        "xtick_labels": xtick_labels,
        "svg_y_to_data": svg_y_to_data,
        "pts_groups": pts_groups,
        "means": means,
        "errs": errs,
        "pairs": pairs,
        "all_texts": all_text_strings,
    }


def verify_caption(caption: str, design: dict, expected_ns: Dict[str, int]) -> None:
    low = caption.lower()
    # Center metric
    if design["scale"] == "log":
        assert "geometric mean" in low, f"Log caption must state geometric mean: {caption}"
    else:
        assert "mean" in low and "geometric mean" not in low, f"Linear caption center mismatch: {caption}"

    # Unique error bar term
    eb = design["error_bar"].upper()
    if eb == "SD":
        assert re.search(r"\bSD\b", caption), f"Caption must state SD: {caption}"
        assert not re.search(r"\bSEM\b|standard error|\bCI\b|confidence interval", caption, re.I), (
            f"SD caption must not mention SEM or CI: {caption}"
        )
    elif eb == "SEM":
        assert re.search(r"\bSEM\b", caption), f"Caption must state SEM: {caption}"
        assert not re.search(r"\bSD\b|standard deviation|\bCI\b|confidence interval", caption, re.I), (
            f"SEM caption must not mention SD or CI: {caption}"
        )
    elif eb == "CI95":
        assert re.search(r"95%\s*CI", caption), f"Caption must state 95% CI: {caption}"
        assert not re.search(r"\bSD\b|standard deviation|\bSEM\b|standard error", caption, re.I), (
            f"CI95 caption must not mention SD or SEM: {caption}"
        )

    # Biological unit name & exact per-group n
    assert design["unit_name"] in caption, f"Caption missing unit_name {design['unit_name']!r}"
    for g, n_val in expected_ns.items():
        assert f"n = {n_val}" in caption, f"Caption missing n = {n_val} for {g}"

    # Technical replicates mention iff technical != null
    has_tech = design["columns"].get("technical") is not None
    if has_tech:
        assert "technical replicate" in low, f"Caption must mention technical replicates: {caption}"
    else:
        assert "technical replicate" not in low, f"Caption should not mention technical replicates when null: {caption}"

    # Paired mention iff paired == True
    if design["paired"]:
        assert "line" in low and "pair" in low and ("exclud" in low or "missing" in low), (
            f"Paired caption must describe connecting paired lines and exclusion rule: {caption}"
        )
    else:
        assert "listwise" not in low and "lines connect" not in low and "paired" not in low, (
            f"Unpaired caption should not mention pairing lines: {caption}"
        )


def verify_case_end_to_end(
    tmp_path: Path,
    csv_text: str,
    design: dict,
    expected_group_stats: Dict[str, dict],
    bom: bool = False,
) -> None:
    tmp_path.mkdir(parents=True, exist_ok=True)
    csv_path = tmp_path / "raw.csv"
    design_path = tmp_path / "design.json"
    out_dir = tmp_path / "out"

    raw_bytes = ("\ufeff" + csv_text if bom else csv_text).encode("utf-8")
    csv_path.write_bytes(raw_bytes)
    design_path.write_text(json.dumps(design, indent=2), encoding="utf-8")

    run_cli(csv_path, design_path, out_dir)

    svg_path = out_dir / "figure.svg"
    png_path = out_dir / "figure.png"
    cap_path = out_dir / "caption.txt"
    assert svg_path.exists() and png_path.exists() and cap_path.exists()

    # Check PNG 600 dpi and dimensions
    w_px, h_px, dpi_x, dpi_y = parse_png_info(png_path)
    assert abs(dpi_x - 600.0) <= 2.0 and abs(dpi_y - 600.0) <= 2.0, f"PNG DPI not 600: ({dpi_x}, {dpi_y})"
    expected_w_px = design["width_cm"] / 2.54 * 600.0
    assert abs(w_px - expected_w_px) <= 15, f"PNG width_px {w_px} != expected {expected_w_px:.1f}"
    assert h_px <= 8.0 / 2.54 * 600.0 + 15, f"PNG height_px {h_px} exceeds 8 cm at 600 dpi"

    # Inspect SVG geometry and reverse-calibrate every value
    info = inspect_svg(svg_path, design)
    svg_y_to_data = info["svg_y_to_data"]
    xtick_xs = info["xtick_xs"]

    # Check n = <int> present on plot for every group
    n_labels = [t for t in info["all_texts"] if re.fullmatch(r"n\s*=\s*\d+", t)]
    assert len(n_labels) == len(design["groups"]), f"Expected n-label per group, found {n_labels}"
    expected_n_strings = [f"n = {expected_group_stats[g]['n']}" for g in design["groups"]]
    assert sorted(n_labels) == sorted(expected_n_strings)

    # Map pts, mean, err by nearest xtick
    def nearest_group_idx(x_val: float) -> int:
        dists = [abs(x_val - tx) for tx in xtick_xs]
        return int(np.argmin(dists))

    pts_by_g: Dict[int, List[Tuple[float, float]]] = {i: [] for i in range(len(design["groups"]))}
    for coords in info["pts_groups"].values():
        for px, py in coords:
            pts_by_g[nearest_group_idx(px)].append((px, py))

    mean_by_g: Dict[int, float] = {}
    for verts in info["means"].values():
        mx = float(np.mean([v[0] for v in verts]))
        my = float(np.mean([v[1] for v in verts]))
        mean_by_g[nearest_group_idx(mx)] = svg_y_to_data(my)

    err_by_g: Dict[int, Tuple[float, float]] = {}
    for verts in info["errs"].values():
        ex = float(np.mean([v[0] for v in verts]))
        ys_data = sorted([svg_y_to_data(v[1]) for v in verts])
        err_by_g[nearest_group_idx(ex)] = (ys_data[0], ys_data[-1])

    rtol = 1.5e-2
    for g_idx, g_name in enumerate(design["groups"]):
        exp = expected_group_stats[g_name]
        # Points count and values
        g_pts = pts_by_g[g_idx]
        assert len(g_pts) == exp["n"], f"Group {g_name}: expected {exp['n']} points, got {len(g_pts)}"
        got_vals = sorted([svg_y_to_data(py) for _, py in g_pts])
        exp_vals = sorted(exp["unit_vals"])
        for gv, ev in zip(got_vals, exp_vals):
            assert math.isclose(gv, ev, rel_tol=rtol, abs_tol=1e-6), (
                f"Group {g_name} point mismatch: SVG={gv}, expected={ev}"
            )

        # Mean
        assert g_idx in mean_by_g
        assert math.isclose(mean_by_g[g_idx], exp["center"], rel_tol=rtol, abs_tol=1e-6), (
            f"Group {g_name} mean mismatch: SVG={mean_by_g[g_idx]}, expected={exp['center']}"
        )

        # Error bar low & high
        assert g_idx in err_by_g
        lo, hi = err_by_g[g_idx]
        assert math.isclose(lo, exp["err_low"], rel_tol=rtol, abs_tol=1e-6), (
            f"Group {g_name} err_low mismatch: SVG={lo}, expected={exp['err_low']}"
        )
        assert math.isclose(hi, exp["err_high"], rel_tol=rtol, abs_tol=1e-6), (
            f"Group {g_name} err_high mismatch: SVG={hi}, expected={exp['err_high']}"
        )

    # Check paired lines
    if design["paired"]:
        expected_n_pairs = expected_group_stats[design["groups"][0]]["n"]
        assert len(info["pairs"]) == expected_n_pairs, (
            f"Expected {expected_n_pairs} pair lines, got {len(info['pairs'])}"
        )
        all_pts_flat = [pt for lst in pts_by_g.values() for pt in lst]
        for pid, verts in info["pairs"].items():
            assert len(verts) == len(design["groups"]), f"{pid} has {len(verts)} vertices"
            for vx, vy in verts:
                min_d = min(math.hypot(vx - px, vy - py) for px, py in all_pts_flat)
                assert min_d <= 0.05, f"{pid} vertex ({vx},{vy}) not on a scatter point (min_d={min_d})"
    else:
        assert len(info["pairs"]) == 0, f"Unpaired plot must have no pair lines, found {list(info['pairs'])}"

    # Verify caption
    caption = cap_path.read_text(encoding="utf-8").strip()
    verify_caption(caption, design, {g: expected_group_stats[g]["n"] for g in design["groups"]})


def _independent_stats(unit_lists: Dict[str, List[float]], scale: str, error_bar: str) -> Dict[str, dict]:
    out = {}
    for g, uvals in unit_lists.items():
        n = len(uvals)
        arr = np.log10(np.asarray(uvals, dtype=float)) if scale == "log" else np.asarray(uvals, dtype=float)
        mu = float(np.mean(arr))
        sd = float(np.std(arr, ddof=1))
        sem = sd / math.sqrt(n)
        hw = sd if error_bar == "SD" else (sem if error_bar == "SEM" else float(stats.t.ppf(0.975, df=n - 1)) * sem)
        if scale == "log":
            out[g] = {
                "n": n,
                "unit_vals": list(uvals),
                "center": 10.0 ** mu,
                "err_low": 10.0 ** (mu - hw),
                "err_high": 10.0 ** (mu + hw),
            }
        else:
            out[g] = {
                "n": n,
                "unit_vals": list(uvals),
                "center": mu,
                "err_low": mu - hw,
                "err_high": mu + hw,
            }
    return out


def test_official_example_unpaired_linear_sem(tmp_path: Path) -> None:
    unit_lists = {
        "Vehicle": [
            np.mean([53.37, 46.66, 54.54]),
            np.mean([52.15, 50.27, 51.29]),
            np.mean([36.7, 37.64, 40.92]),
            np.mean([52.9, 53.36, 50.2]),
            np.mean([32.7, 32.13, 35.25]),
            np.mean([34.33, 34.05, 32.17]),
        ],
        "LPS": [
            np.mean([958.1, 1070, 1075]),
            np.mean([994.2, 923.3, 959.8]),
            np.mean([1111, 977.7, 1073]),
            np.mean([827.5, 885.9, 906.3]),
            np.mean([661, 677.8, 676.9]),
            np.mean([970.9, 1030, 1049]),
        ],
        "LPS + Dex": [
            np.mean([420.6, 400.2, 468.9]),
            np.mean([331.8, 361.1, 338.4]),
            np.mean([310.1, 276.3, 279.3]),
            np.mean([376.9, 362.4, 343.5]),
            np.mean([360.3, 337.1, 349.5]),
            np.mean([188.5, 172.2, 175.3]),
        ],
    }
    expected = _independent_stats(unit_lists, "linear", "SEM")
    verify_case_end_to_end(tmp_path, EXAMPLE_CSV, EXAMPLE_DESIGN, expected)


def test_dirty_csv_bom_whitespace_na_scinot_extra_groups_reused_unit_ids_sd(tmp_path: Path) -> None:
    """BOM, whitespace around groups/units, NA/nan/blank rows, sci-notation, extra QC group, per-group IDs 1..4."""
    design = {
        "columns": {"group": "arm", "unit": "id", "technical": "rep", "value": "score"},
        "groups": ["Ctrl", "Drug B", "Drug A"],
        "paired": False,
        "error_bar": "SD",
        "scale": "linear",
        "y_label": "Viability (%)",
        "unit_name": "independent cultures",
        "width_cm": 8.0,
    }
    csv_text = """\
note,value_unused,arm,id,rep,score
x,0,QC_blank,1,1,999
x,0, Drug A , 1 ,1,8.0e1
x,0,Drug A,1,2,8.4e1
x,0,Drug A,2,1,7.5e1
x,0,Drug A,2,2,NA
x,0,Drug A,3,1,9.0e1
x,0,Drug A,3,2,9.2e1
x,0,Drug A,4,1,nan
x,0,Drug A,4,2,
,,,,
x,0,  Ctrl  ,1,1,100
x,0,Ctrl,1,2,102
x,0,Ctrl,2,1,96
x,0,Ctrl,2,2,98
x,0,Ctrl,3,1,105
x,0,Ctrl,3,2,103
x,0,Ctrl,4,1,94
x,0,Ctrl,4,2,92
x,0,Drug B,1,1,50
x,0,Drug B,1,2,54
x,0,Drug B,2,1,60
x,0,Drug B,2,2,62
x,0,Drug B,3,1,45
x,0,Drug B,3,2,49
"""
    unit_lists = {
        "Ctrl": [101.0, 97.0, 104.0, 93.0],
        "Drug B": [52.0, 61.0, 47.0],
        "Drug A": [82.0, 75.0, 91.0],
    }
    expected = _independent_stats(unit_lists, "linear", "SD")
    verify_case_end_to_end(tmp_path, csv_text, design, expected, bom=True)


def test_unpaired_linear_ci95_no_technical(tmp_path: Path) -> None:
    design = {
        "columns": {"group": "grp", "unit": "animal", "technical": None, "value": "area"},
        "groups": ["Sham", "Model"],
        "paired": False,
        "error_bar": "CI95",
        "scale": "linear",
        "y_label": "Lesion area (mm^2)",
        "unit_name": "rats",
        "width_cm": 6.5,
    }
    csv_text = """\
grp,animal,area
Sham,R1,1.2
Sham,R2,1.5
Sham,R3,1.1
Sham,R4,1.4
Model,R5,4.8
Model,R6,5.3
Model,R7,4.5
Model,R8,5.9
Model,R9,5.1
"""
    unit_lists = {
        "Sham": [1.2, 1.5, 1.1, 1.4],
        "Model": [4.8, 5.3, 4.5, 5.9, 5.1],
    }
    expected = _independent_stats(unit_lists, "linear", "CI95")
    verify_case_end_to_end(tmp_path, csv_text, design, expected)


def test_paired_linear_sem_with_incomplete_subject_dropped(tmp_path: Path) -> None:
    design = {
        "columns": {"group": "timepoint", "unit": "subject", "technical": "assay", "value": "marker"},
        "groups": ["Baseline", "Week 4", "Week 12"],
        "paired": True,
        "error_bar": "SEM",
        "scale": "linear",
        "y_label": "Plasma marker (ng/mL)",
        "unit_name": "donors",
        "width_cm": 8.5,
    }
    # S04 misses Week 12 completely -> must be dropped from ALL 3 timepoints!
    # S05 has all NA in Week 4 -> must be dropped from ALL 3 timepoints!
    csv_text = """\
subject,timepoint,assay,marker
S01,Baseline,1,20
S01,Baseline,2,22
S01,Week 4,1,35
S01,Week 4,2,37
S01,Week 12,1,50
S01,Week 12,2,54
S02,Baseline,1,15
S02,Baseline,2,17
S02,Week 4,1,28
S02,Week 4,2,30
S02,Week 12,1,42
S02,Week 12,2,46
S03,Baseline,1,25
S03,Baseline,2,27
S03,Week 4,1,40
S03,Week 4,2,44
S03,Week 12,1,58
S03,Week 12,2,62
S04,Baseline,1,30
S04,Week 4,1,45
S05,Baseline,1,18
S05,Week 4,1,NA
S05,Week 12,1,48
S06,Baseline,1,22
S06,Baseline,2,24
S06,Week 4,1,31
S06,Week 4,2,33
S06,Week 12,1,49
S06,Week 12,2,51
"""
    unit_lists = {
        "Baseline": [21.0, 16.0, 26.0, 23.0],
        "Week 4": [36.0, 29.0, 42.0, 32.0],
        "Week 12": [52.0, 44.0, 60.0, 50.0],
    }
    expected = _independent_stats(unit_lists, "linear", "SEM")
    verify_case_end_to_end(tmp_path, csv_text, design, expected)


def test_unpaired_log_sd_multidecade(tmp_path: Path) -> None:
    design = {
        "columns": {"group": "tx", "unit": "sample", "technical": "plate", "value": "cfu"},
        "groups": ["Untreated", "Low Dose", "High Dose"],
        "paired": False,
        "error_bar": "SD",
        "scale": "log",
        "y_label": "Bacterial load (CFU/mL)",
        "unit_name": "mice",
        "width_cm": 8.4,
    }
    # Deliberately test technical replicate log10-first averaging:
    # geom_mean(100, 10000) = 1000 != arithmetic mean 5050!
    csv_text = """\
tx,sample,plate,cfu
Untreated,1,A,1e5
Untreated,1,B,1e7
Untreated,2,A,3e5
Untreated,2,B,3e6
Untreated,3,A,2e6
Untreated,3,B,8e6
Untreated,4,A,5e5
Untreated,4,B,2e6
Low Dose,1,A,1e3
Low Dose,1,B,1e5
Low Dose,2,A,5e3
Low Dose,2,B,2e4
Low Dose,3,A,8e3
Low Dose,3,B,3.2e4
High Dose,1,A,1e1
High Dose,1,B,1e3
High Dose,2,A,4e1
High Dose,2,B,1.6e2
High Dose,3,A,2e1
High Dose,3,B,8e1
High Dose,4,A,5e1
High Dose,4,B,2e2
"""
    gmean = lambda a, b: 10.0 ** np.mean([math.log10(a), math.log10(b)])
    unit_lists = {
        "Untreated": [gmean(1e5, 1e7), gmean(3e5, 3e6), gmean(2e6, 8e6), gmean(5e5, 2e6)],
        "Low Dose": [gmean(1e3, 1e5), gmean(5e3, 2e4), gmean(8e3, 3.2e4)],
        "High Dose": [gmean(1e1, 1e3), gmean(4e1, 1.6e2), gmean(2e1, 8e1), gmean(5e1, 2e2)],
    }
    expected = _independent_stats(unit_lists, "log", "SD")
    verify_case_end_to_end(tmp_path, csv_text, design, expected)


def test_paired_log_ci95_nonpositive_exclusion(tmp_path: Path) -> None:
    """In log paired mode, a <= 0 measurement in any group drops that unit listwise."""
    design = {
        "columns": {"group": "visit", "unit": "patient", "technical": "dup", "value": "titer"},
        "groups": ["Pre", "Day 14", "Day 28"],
        "paired": True,
        "error_bar": "CI95",
        "scale": "log",
        "y_label": "Neutralizing titer (ID50)",
        "unit_name": "participants",
        "width_cm": 7.8,
    }
    # P5 has titer=0 at Pre -> invalid in log scale -> excluded from all 3 visits!
    csv_text = """\
patient,visit,dup,titer
P1,Pre,1,20
P1,Pre,2,40
P1,Day 14,1,320
P1,Day 14,2,640
P1,Day 28,1,1280
P1,Day 28,2,2560
P2,Pre,1,10
P2,Pre,2,20
P2,Day 14,1,160
P2,Day 14,2,320
P2,Day 28,1,640
P2,Day 28,2,1280
P3,Pre,1,40
P3,Pre,2,80
P3,Day 14,1,640
P3,Day 14,2,1280
P3,Day 28,1,2560
P3,Day 28,2,5120
P4,Pre,1,15
P4,Pre,2,30
P4,Day 14,1,240
P4,Day 14,2,480
P4,Day 28,1,960
P4,Day 28,2,1920
P5,Pre,1,0
P5,Pre,2,-5
P5,Day 14,1,500
P5,Day 28,1,1000
"""
    gmean = lambda a, b: 10.0 ** np.mean([math.log10(a), math.log10(b)])
    unit_lists = {
        "Pre": [gmean(20, 40), gmean(10, 20), gmean(40, 80), gmean(15, 30)],
        "Day 14": [gmean(320, 640), gmean(160, 320), gmean(640, 1280), gmean(240, 480)],
        "Day 28": [gmean(1280, 2560), gmean(640, 1280), gmean(2560, 5120), gmean(960, 1920)],
    }
    expected = _independent_stats(unit_lists, "log", "CI95")
    verify_case_end_to_end(tmp_path, csv_text, design, expected)


def test_narrow_5_5cm_six_long_groups_narrow_log_range(tmp_path: Path) -> None:
    """Stress test: 5.5 cm narrow figure, 6 groups with long names, n from 3 to 10, <1 decade log range."""
    groups = [
        "Vehicle Control",
        "Low Dose Compound",
        "Medium Dose Compound",
        "High Dose Compound",
        "Positive Reference",
        "Combination Therapy",
    ]
    design = {
        "columns": {"group": "group", "unit": "unit", "technical": None, "value": "val"},
        "groups": groups,
        "paired": False,
        "error_bar": "SEM",
        "scale": "log",
        "y_label": "Normalized metabolic readout (relative units)",
        "unit_name": "biological replicates",
        "width_cm": 5.5,
    }
    rng = np.random.default_rng(42)
    ns = [10, 8, 6, 5, 4, 3]
    rows = ["group,unit,val"]
    unit_lists: Dict[str, List[float]] = {}
    for g_idx, (g, n_g) in enumerate(zip(groups, ns)):
        vals = (20.0 + g_idx * 8.0) * np.exp(rng.normal(0.0, 0.12, size=n_g))
        unit_lists[g] = [float(v) for v in vals]
        for u_idx, v in enumerate(vals):
            rows.append(f"{g},U{u_idx + 1},{v:.6f}")

    expected = _independent_stats(unit_lists, "log", "SEM")
    verify_case_end_to_end(tmp_path, "\n".join(rows) + "\n", design, expected)


def test_paired_collinear_and_partial_na_replicates_exact_vertices(tmp_path: Path) -> None:
    """Collinear 3-timepoint paired subjects keep all 3 vertices; partial-NA wells kept; identical-y jitter matches."""
    design = {
        "columns": {"group": "t", "unit": "subj", "technical": "well", "value": "val"},
        "groups": ["T0", "T1", "T2"],
        "paired": True,
        "error_bar": "SD",
        "scale": "linear",
        "y_label": "Biomarker level (U/mL)",
        "unit_name": "subjects",
        "width_cm": 7.5,
    }
    # U1 and U2 have identical values at T0 (triggers paired jitter) and strictly collinear T0->T1->T2!
    # U3 has 1 valid well + 2 NA wells at T1 -> MUST be kept!
    # U4 has all NA at T2 -> MUST be dropped from all 3 groups!
    csv_text = """\
 subj , t , well , val
U1,T0,1,10
U1,T0,2,10
U1,T1,1,20
U1,T1,2,20
U1,T2,1,30
U1,T2,2,30
U2,T0,1,10
U2,T0,2,10
U2,T1,1,15
U2,T1,2,15
U2,T2,1,20
U2,T2,2,20
U3,T0,1,14
U3,T0,2,16
U3,T1,1,NA
U3,T1,2,25
U3,T1,3,-
U3,T2,1,34
U3,T2,2,36
U4,T0,1,12
U4,T1,1,22
U4,T2,1,NA
U4,T2,2,nan
"""
    unit_lists = {
        "T0": [10.0, 10.0, 15.0],
        "T1": [20.0, 15.0, 25.0],
        "T2": [30.0, 20.0, 35.0],
    }
    expected = _independent_stats(unit_lists, "linear", "SD")
    verify_case_end_to_end(tmp_path, csv_text, design, expected)


def test_log_negative_exponents_and_two_decade_range(tmp_path: Path) -> None:
    """Log scale with negative exponents (1e-4..1e-1) AND medium 1.8-decade range both get >=3 major yticks."""
    d_neg = {
        "columns": {"group": "g", "unit": "u", "technical": "w", "value": "v"},
        "groups": ["Vehicle", "Inhibitor"],
        "paired": False,
        "error_bar": "SEM",
        "scale": "log",
        "y_label": "IC50 (uM)",
        "unit_name": "assays",
        "width_cm": 6.2,
    }
    c_neg = """\
g,u,w,v
Vehicle,A1,1,0.0002
Vehicle,A1,2,0.0008
Vehicle,A2,1,0.0005
Vehicle,A2,2,0.0010
Vehicle,A3,1,0.0003
Vehicle,A3,2,0.0006
Inhibitor,B1,1,0.04
Inhibitor,B1,2,0.16
Inhibitor,B2,1,0.08
Inhibitor,B2,2,0.12
Inhibitor,B3,1,0.05
Inhibitor,B3,2,0.10
"""
    gmean = lambda a, b: 10.0 ** np.mean([math.log10(a), math.log10(b)])
    exp_neg = _independent_stats(
        {
            "Vehicle": [gmean(0.0002, 0.0008), gmean(0.0005, 0.0010), gmean(0.0003, 0.0006)],
            "Inhibitor": [gmean(0.04, 0.16), gmean(0.08, 0.12), gmean(0.05, 0.10)],
        },
        "log",
        "SEM",
    )
    verify_case_end_to_end(tmp_path / "neg", c_neg, d_neg, exp_neg)

    # Medium 1.8-decade log range (previously only 2 power-of-10 ticks, now >=3 clean ticks)
    d_med = {
        "columns": {"group": "g", "unit": "u", "technical": None, "value": "v"},
        "groups": ["Low", "Mid", "High"],
        "paired": False,
        "error_bar": "SD",
        "scale": "log",
        "y_label": "Expression (TPM)",
        "unit_name": "samples",
        "width_cm": 7.2,
    }
    c_med = """\
g,u,v
Low,1,18
Low,2,25
Low,3,32
Mid,1,80
Mid,2,110
Mid,3,140
High,1,240
High,2,310
High,3,420
"""
    exp_med = _independent_stats(
        {"Low": [18.0, 25.0, 32.0], "Mid": [80.0, 110.0, 140.0], "High": [240.0, 310.0, 420.0]},
        "log",
        "SD",
    )
    verify_case_end_to_end(tmp_path / "med", c_med, d_med, exp_med)


def test_linear_high_floor_and_negative_n3_ci95(tmp_path: Path) -> None:
    """High-floor viability (ghost yticks filtered) and negative linear n=3 CI95 (large t_crit)."""
    d_hi = {
        "columns": {"group": "g", "unit": "u", "technical": None, "value": "v"},
        "groups": ["Control", "Dose 1", "Dose 2"],
        "paired": False,
        "error_bar": "CI95",
        "scale": "linear",
        "y_label": "Cell viability (%)",
        "unit_name": "independent cultures",
        "width_cm": 7.6,
    }
    c_hi = """\
g,u,v
Control,1,98
Control,2,102
Control,3,100
Dose 1,1,82
Dose 1,2,88
Dose 1,3,85
Dose 2,1,61
Dose 2,2,69
Dose 2,3,65
"""
    exp_hi = _independent_stats(
        {"Control": [98.0, 102.0, 100.0], "Dose 1": [82.0, 88.0, 85.0], "Dose 2": [61.0, 69.0, 65.0]},
        "linear",
        "CI95",
    )
    verify_case_end_to_end(tmp_path / "hi", c_hi, d_hi, exp_hi)

    d_neg = {
        "columns": {"group": "g", "unit": "u", "technical": None, "value": "v"},
        "groups": ["Placebo", "Treated"],
        "paired": False,
        "error_bar": "CI95",
        "scale": "linear",
        "y_label": "Weight change (%)",
        "unit_name": "mice",
        "width_cm": 6.0,
    }
    c_neg = """\
g,u,v
Placebo,1,1.5
Placebo,2,3.0
Placebo,3,-0.5
Treated,1,-6.0
Treated,2,-9.5
Treated,3,-12.0
"""
    exp_neg = _independent_stats(
        {"Placebo": [1.5, 3.0, -0.5], "Treated": [-6.0, -9.5, -12.0]},
        "linear",
        "CI95",
    )
    verify_case_end_to_end(tmp_path / "neg", c_neg, d_neg, exp_neg)


def test_narrow_5_5cm_six_groups_n10_wide_yticks_verbatim_ylabel(tmp_path: Path) -> None:
    """5.5cm figure with 6 groups, n=10 each, large 5-digit y-ticks, and 44-char verbatim y_label."""
    groups = ["Grp 1", "Grp 2", "Grp 3", "Grp 4", "Grp 5", "Grp 6"]
    ylabel = "Serum enzyme activity normalized (U/L total)"
    design = {
        "columns": {"group": "g", "unit": "u", "technical": "w", "value": "v"},
        "groups": groups,
        "paired": False,
        "error_bar": "SD",
        "scale": "linear",
        "y_label": ylabel,
        "unit_name": "samples",
        "width_cm": 5.5,
    }
    rows = ["g,u,w,v"]
    unit_lists: Dict[str, List[float]] = {}
    for gi, g in enumerate(groups):
        uvals = []
        for ui in range(1, 11):
            v1 = 10000.0 + gi * 3000.0 + ui * 240.0
            v2 = v1 + 60.0
            rows.append(f"{g},S{ui},1,{v1}")
            rows.append(f"{g},S{ui},2,{v2}")
            uvals.append((v1 + v2) / 2.0)
        unit_lists[g] = uvals
    expected = _independent_stats(unit_lists, "linear", "SD")
    verify_case_end_to_end(tmp_path, "\n".join(rows) + "\n", design, expected)
    # Confirm y_label appears verbatim without being split across multiple <text> nodes
    svg_txt = (tmp_path / "out" / "figure.svg").read_text(encoding="utf-8")
    assert ylabel in svg_txt, "y_label should remain verbatim in a single <text> element"


def _assert_zero_text_aabb_overlap(csv_path: Path, design_path: Path) -> None:
    """Independently build the layout figure and assert strict pad=0 AABB non-overlap across ALL visible texts."""
    import importlib.util
    import matplotlib.pyplot as plt

    spec = importlib.util.spec_from_file_location("_s04_make_plot_mod", str(SCRIPT_PATH))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_s04_make_plot_mod"] = mod
    spec.loader.exec_module(mod)

    data = mod.load_and_prepare(str(csv_path), str(design_path))
    fig = mod._build_and_layout_figure(data)
    try:
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        ax = fig.axes[0]
        y_lo, y_hi = ax.get_ylim()
        xt = [t for t in ax.get_xticklabels() if t.get_text()]
        yt = mod._visible_ytick_artists(ax, y_lo, y_hi)
        n_texts = [t for t in ax.texts if t.get_text()]
        yl = [ax.yaxis.label] if ax.yaxis.label.get_text() else []
        all_t = xt + yt + n_texts + yl
        bbs = [(t.get_text(), t.get_window_extent(renderer=renderer)) for t in all_t]

        fig_w_px = fig.get_figwidth() * fig.dpi
        fig_h_px = fig.get_figheight() * fig.dpi
        for lbl, bb in bbs:
            assert bb.x0 >= 0.0 and bb.y0 >= 0.0 and bb.x1 <= fig_w_px and bb.y1 <= fig_h_px, (
                f"Text {lbl!r} clipped outside canvas: {bb} vs ({fig_w_px}, {fig_h_px})"
            )

        for i in range(len(bbs)):
            for j in range(i + 1, len(bbs)):
                lbl_i, bi = bbs[i]
                lbl_j, bj = bbs[j]
                assert not mod._bboxes_overlap(bi, bj, pad=0.0), (
                    f"Strict AABB overlap (pad=0) between {lbl_i!r} ({bi}) and {lbl_j!r} ({bj})"
                )
    finally:
        plt.close(fig)


def test_narrow_5_5cm_six_long_groups_multidecade_log_fast_and_zero_aabb_overlap(tmp_path: Path) -> None:
    """5.5 cm 6 long-name groups on multi-decade log scale: <5s runtime, zero AABB overlap, Arial everywhere."""
    import time

    groups = [
        "Vehicle Control",
        "Low Dose Compound",
        "Medium Dose Compound",
        "High Dose Compound",
        "Positive Reference",
        "Combination Therapy",
    ]
    design = {
        "columns": {"group": "group", "unit": "unit", "technical": "well", "value": "val"},
        "groups": groups,
        "paired": False,
        "error_bar": "95% CI",  # Also verify error_bar alias normalization
        "scale": "log",
        "y_label": "Bacterial titer (CFU/mL)",
        "unit_name": "mice",
        "width_cm": 5.5,
    }
    rng = np.random.default_rng(123)
    ns = [10, 9, 8, 7, 6, 5]
    rows = ["group,unit,well,val"]
    unit_lists: Dict[str, List[float]] = {}
    for g_idx, (g, n_g) in enumerate(zip(groups, ns)):
        base = 10.0 ** (2.0 + g_idx * 0.8)
        uvals = []
        for u_idx in range(n_g):
            v1 = float(base * (10.0 ** rng.normal(0.0, 0.15)))
            v2 = float(v1 * (10.0 ** rng.normal(0.0, 0.08)))
            rows.append(f"{g},U{u_idx + 1},1,{v1:.6e}")
            rows.append(f"{g},U{u_idx + 1},2,{v2:.6e}")
            uvals.append(10.0 ** float(np.mean([math.log10(v1), math.log10(v2)])))
        unit_lists[g] = uvals

    t0 = time.perf_counter()
    expected = _independent_stats(unit_lists, "log", "CI95")
    verify_case_end_to_end(tmp_path, "\n".join(rows) + "\n", dict(design, error_bar="CI95"), expected)
    # Re-run in-process to verify fast layout (<2.5s) and CLI with "95% CI" alias
    import importlib.util
    csv_path = tmp_path / "raw.csv"
    design_alias_path = tmp_path / "design_alias.json"
    design_alias_path.write_text(json.dumps(design, indent=2), encoding="utf-8")

    spec = importlib.util.spec_from_file_location("_s04_make_plot_mod", str(SCRIPT_PATH))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_s04_make_plot_mod"] = mod
    spec.loader.exec_module(mod)

    t1 = time.perf_counter()
    mod.generate_outputs(str(csv_path), str(design_alias_path), str(tmp_path / "out_alias"))
    elapsed = time.perf_counter() - t1
    assert elapsed < 3.5, f"5.5 cm 6-group multi-decade log generate_outputs took {elapsed:.2f}s (expected <3.5s)"
    assert (time.perf_counter() - t0) < 25.0

    # Verify verbatim group names stay in single <text> nodes and strict AABB non-overlap
    info = inspect_svg(tmp_path / "out_alias" / "figure.svg", dict(design, error_bar="CI95"))
    assert info["xtick_labels"] == groups
    _assert_zero_text_aabb_overlap(csv_path, design_alias_path)


def test_linear_near_zero_floor_no_post_layout_collision(tmp_path: Path) -> None:
    """Linear scale with y_min at ~4% of span should pad below 0 pre-layout with zero AABB overlap."""
    design = {
        "columns": {"group": "g", "unit": "u", "technical": None, "value": "v"},
        "groups": ["Baseline", "Low", "Medium", "High"],
        "paired": True,
        "error_bar": "sd",  # lowercase alias
        "scale": "linear",
        "y_label": "Normalized fluorescence intensity (a.u.)",
        "unit_name": "donors",
        "width_cm": 6.0,
    }
    csv_text = """\
g,u,v
Baseline,D1,4.0
Baseline,D2,4.5
Baseline,D3,5.0
Baseline,D4,4.2
Low,D1,30.0
Low,D2,35.0
Low,D3,32.0
Low,D4,28.0
Medium,D1,65.0
Medium,D2,70.0
Medium,D3,68.0
Medium,D4,62.0
High,D1,98.0
High,D2,102.0
High,D3,105.0
High,D4,95.0
"""
    unit_lists = {
        "Baseline": [4.0, 4.5, 5.0, 4.2],
        "Low": [30.0, 35.0, 32.0, 28.0],
        "Medium": [65.0, 70.0, 68.0, 62.0],
        "High": [98.0, 102.0, 105.0, 95.0],
    }
    expected = _independent_stats(unit_lists, "linear", "SD")
    verify_case_end_to_end(tmp_path, csv_text, design, expected)
    _assert_zero_text_aabb_overlap(tmp_path / "raw.csv", tmp_path / "design.json")
