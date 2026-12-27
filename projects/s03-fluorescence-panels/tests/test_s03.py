"""Comprehensive deterministic tests for S03 Fluorescence Microscopy Panels."""

from __future__ import annotations

import base64
import io
import json
import math
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "skill" / "make_figure.py"

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"


def _run_cli(input_dir: Path, output_dir: Path) -> None:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPT_PATH), str(input_dir), str(output_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=60,
    )
    assert proc.returncode == 0, f"CLI failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "findfont:" not in proc.stderr, f"Unexpected font warnings in stderr:\n{proc.stderr}"


def _parse_pt(val: str) -> float:
    m = re.match(r"^\s*([0-9.eE+-]+)\s*(pt|px|cm|mm|in)?\s*$", val)
    assert m, f"Cannot parse SVG length: {val!r}"
    num = float(m.group(1))
    unit = (m.group(2) or "pt").lower()
    if unit in ("pt", "px"):
        return num
    if unit == "in":
        return num * 72.0
    if unit == "cm":
        return (num / 2.54) * 72.0
    if unit == "mm":
        return (num / 25.4) * 72.0
    raise AssertionError(f"Unexpected unit: {unit}")


def _parse_svg_matrix(transform: str | None) -> tuple[float, float, float, float, float, float]:
    """Parse SVG matrix/translate/scale transform into (a, b, c, d, e, f)."""
    a, b, c, d, e, f = 1.0, 0.0, 0.0, 1.0, 0.0, 0.0
    if not transform:
        return a, b, c, d, e, f
    for fn, args_str in re.findall(r"(\w+)\s*\(([^)]+)\)", transform):
        nums = [float(x) for x in re.findall(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", args_str)]
        if fn == "matrix" and len(nums) == 6:
            ma, mb, mc, md, me, mf = nums
        elif fn == "translate":
            tx = nums[0]
            ty = nums[1] if len(nums) > 1 else 0.0
            ma, mb, mc, md, me, mf = 1.0, 0.0, 0.0, 1.0, tx, ty
        elif fn == "scale":
            sx = nums[0]
            sy = nums[1] if len(nums) > 1 else sx
            ma, mb, mc, md, me, mf = sx, 0.0, 0.0, sy, 0.0, 0.0
        else:
            continue
        # Multiply current * next
        a, b, c, d, e, f = (
            a * ma + c * mb,
            b * ma + d * mb,
            a * mc + c * md,
            b * mc + d * md,
            a * me + c * mf + e,
            b * me + d * mf + f,
        )
    return a, b, c, d, e, f


def _image_bbox_and_pixels(el: ET.Element) -> tuple[tuple[float, float, float, float], np.ndarray]:
    """Return (x0, y0, x1, y1) in SVG pt and decoded RGB uint8 array for an <image> element."""
    img_el = el if el.tag.endswith("image") else next(x for x in el.iter() if x.tag.endswith("image"))
    w_attr = float(img_el.attrib["width"])
    h_attr = float(img_el.attrib["height"])
    x_attr = float(img_el.attrib.get("x", "0"))
    y_attr = float(img_el.attrib.get("y", "0"))
    a, b, c, d, e, f = _parse_svg_matrix(img_el.attrib.get("transform"))
    corners = [
        (a * cx + c * cy + e, b * cx + d * cy + f)
        for cx in (x_attr, x_attr + w_attr)
        for cy in (y_attr, y_attr + h_attr)
    ]
    xs = [p[0] for p in corners]
    ys = [p[1] for p in corners]
    bbox = (min(xs), min(ys), max(xs), max(ys))

    href = img_el.attrib.get(f"{{{XLINK_NS}}}href") or img_el.attrib.get("href") or ""
    assert href.startswith("data:image/png;base64,"), f"Unexpected href: {href[:40]}"
    raw_png = base64.b64decode(href.split(",", 1)[1])
    with Image.open(io.BytesIO(raw_png)) as pim:
        rgb = np.array(pim.convert("RGB"))
    return bbox, rgb


def _scalebar_bbox(el: ET.Element) -> tuple[float, float, float, float]:
    """Extract exact visible bounding box (including any stroke) for a scalebar <g>."""
    xs: list[float] = []
    ys: list[float] = []
    stroke_pad = 0.0
    for node in el.iter():
        tag = node.tag.split("}")[-1]
        style = node.attrib.get("style", "")
        has_stroke = ("stroke:" in style and "stroke: none" not in style) or (
            node.attrib.get("stroke") not in (None, "", "none")
        )
        if has_stroke:
            m_sw = re.search(r"stroke-width\s*:\s*([0-9.]+)", style)
            sw = float(m_sw.group(1)) if m_sw else float(node.attrib.get("stroke-width", "1.0"))
            stroke_pad = max(stroke_pad, sw)
        if tag == "path":
            d_str = node.attrib.get("d", "")
            coords = re.findall(r"[ML]\s*([+-]?[0-9.eE+-]+)\s+([+-]?[0-9.eE+-]+)", d_str)
            for x_s, y_s in coords:
                xs.append(float(x_s))
                ys.append(float(y_s))
        elif tag == "rect":
            x = float(node.attrib.get("x", "0"))
            y = float(node.attrib.get("y", "0"))
            w = float(node.attrib["width"])
            h = float(node.attrib["height"])
            xs.extend([x, x + w])
            ys.extend([y, y + h])
        elif tag == "line":
            xs.extend([float(node.attrib["x1"]), float(node.attrib["x2"])])
            ys.extend([float(node.attrib["y1"]), float(node.attrib["y2"])])
    assert xs and ys, f"No geometry found inside scalebar: {ET.tostring(el, encoding='unicode')}"
    return (min(xs) - stroke_pad / 2.0, min(ys) - stroke_pad / 2.0, max(xs) + stroke_pad / 2.0, max(ys) + stroke_pad / 2.0)


def _element_text(el: ET.Element) -> str:
    txts = [t for t in el.iter() if t.tag.endswith("text")]
    assert len(txts) == 1, f"Expected single verbatim <text> inside {el.attrib.get('id')}, got {len(txts)}"
    return (txts[0].text or "").strip()


def _text_pos_in_svg(t_el: ET.Element) -> tuple[float, float, bool]:
    """Return (x, y, is_rotated_90) from matplotlib SVG <text transform=...>."""
    tr = t_el.attrib.get("transform", "")
    is_rot90 = "rotate(-90)" in tr or "rotate(90)" in tr
    m_tr = re.search(r"translate\(([+-]?[0-9.eE+-]+)\s+([+-]?[0-9.eE+-]+)\)", tr)
    if m_tr:
        return float(m_tr.group(1)), float(m_tr.group(2)), is_rot90
    m_rot = re.search(r"rotate\([+-]?[0-9.eE+-]+\s+([+-]?[0-9.eE+-]+)\s+([+-]?[0-9.eE+-]+)\)", tr)
    if m_rot:
        return float(m_rot.group(1)), float(m_rot.group(2)), is_rot90
    return float(t_el.attrib.get("x", "0")), float(t_el.attrib.get("y", "0")), is_rot90


def _wavelength_rgb(em_nm: float) -> tuple[float, float, float]:
    if em_nm < 490.0:
        return (0.0, 0.0, 1.0)
    if em_nm < 560.0:
        return (0.0, 1.0, 0.0)
    if em_nm < 640.0:
        return (1.0, 0.0, 1.0)
    return (1.0, 1.0, 1.0)


def _is_125_pow10(val: int) -> bool:
    if val <= 0:
        return False
    while val % 10 == 0:
        val //= 10
    return val in (1, 2, 5)


def _verify_outputs(
    output_dir: Path,
    width_cm: float,
    expected_samples: list[dict[str, Any]],
    expected_channels: list[dict[str, Any]],
) -> dict[str, Any]:
    """Full deterministic verification mirroring every requirement in the official spec.

    expected_samples: list of {
        "name": str,
        "pixel_size_um": float,
        "bit_depth": int,
        "frames_by_name": dict[str, np.ndarray],
    }
    expected_channels: list sorted by ascending emission_nm:
        [{"name": str, "emission_nm": float}, ...]
    """
    svg_path = output_dir / "figure.svg"
    pdf_path = output_dir / "figure.pdf"
    png_path = output_dir / "figure.png"
    info_path = output_dir / "figure_info.json"

    for p in (svg_path, pdf_path, png_path, info_path):
        assert p.is_file() and p.stat().st_size > 0, f"Missing or empty output: {p}"

    # Verify PDF header & PNG 300 dpi size
    assert pdf_path.read_bytes().startswith(b"%PDF-")
    with Image.open(png_path) as pim:
        png_w, png_h = pim.size
        expected_png_w = (width_cm / 2.54) * 300.0
        assert abs(png_w - expected_png_w) <= 3.0, f"PNG width {png_w} != expected {expected_png_w:.1f}"
        assert png_h > 50

    # Verify figure_info.json
    info = json.loads(info_path.read_text(encoding="utf-8"))
    assert "samples" in info and len(info["samples"]) == len(expected_samples)

    n_samples = len(expected_samples)
    n_channels = len(expected_channels)
    has_merge = n_channels >= 2

    # Check pooled LUT bounds & cross-sample consistency
    lut_by_ch: dict[str, tuple[float, float]] = {}
    for ch in expected_channels:
        pooled = np.concatenate([s["frames_by_name"][ch["name"]].ravel() for s in expected_samples])
        med = float(np.median(pooled))
        p99 = float(np.percentile(pooled, 99.0))

        first_min = None
        first_max = None
        for s_idx, (s_info, s_exp) in enumerate(zip(info["samples"], expected_samples)):
            assert s_info["name"] == s_exp["name"]
            assert abs(s_info["pixel_size_um"] - s_exp["pixel_size_um"]) < 1e-9
            assert s_info["bit_depth"] == s_exp["bit_depth"]
            assert [c["name"] for c in s_info["channels"]] == [c["name"] for c in expected_channels]
            c_info = next(c for c in s_info["channels"] if c["name"] == ch["name"])
            dmin = float(c_info["display_min"])
            dmax = float(c_info["display_max"])
            if s_idx == 0:
                first_min, first_max = dmin, dmax
            else:
                assert dmin == first_min and dmax == first_max, f"LUT mismatch across samples for {ch['name']}"
            assert dmin <= med + 1e-9, f"{ch['name']} display_min={dmin} > median={med}"
            assert dmax >= p99 - 1e-9, f"{ch['name']} display_max={dmax} < p99={p99}"
            assert dmax > dmin
        assert first_min is not None and first_max is not None
        lut_by_ch[ch["name"]] = (first_min, first_max)

    # Parse SVG
    root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    svg_w_pt = _parse_pt(root.attrib["width"])
    svg_h_pt = _parse_pt(root.attrib["height"])
    expected_w_pt = (width_cm / 2.54) * 72.0
    assert abs(svg_w_pt - expected_w_pt) / expected_w_pt < 0.005, f"SVG width {svg_w_pt} != {expected_w_pt}"

    by_id: dict[str, ET.Element] = {}
    for el in root.iter():
        gid = el.attrib.get("id")
        if gid:
            assert gid not in by_id, f"Duplicate SVG id: {gid}"
            by_id[gid] = el

    # Verify all <text> elements have font-size strictly in [6.0, 8.0] pt and anchor inside canvas
    all_texts = [el for el in root.iter() if el.tag.endswith("text")]
    assert len(all_texts) >= n_samples * 2 + n_channels
    for t_el in all_texts:
        style = t_el.attrib.get("style", "")
        m_fs = re.search(r"font-size\s*:\s*([0-9.]+)\s*(?:px|pt)?", style)
        fs_val = float(m_fs.group(1)) if m_fs else float(re.sub(r"[a-zA-Z]+$", "", t_el.attrib["font-size"]))
        assert 6.0 <= fs_val <= 8.0, f"Text font size {fs_val} pt outside [6, 8] pt: {t_el.text!r}"
        tx, ty, _ = _text_pos_in_svg(t_el)
        assert 0.0 <= tx <= svg_w_pt, f"Text x={tx} outside canvas [0, {svg_w_pt}]: {t_el.text!r}"
        assert 0.0 <= ty <= svg_h_pt, f"Text y={ty} outside canvas [0, {svg_h_pt}]: {t_el.text!r}"

    # Verify headers and sample labels
    for k, ch in enumerate(expected_channels, start=1):
        assert f"chlabel-{k}" in by_id
        assert _element_text(by_id[f"chlabel-{k}"]) == ch["name"]
    if has_merge:
        assert "chlabel-merge" in by_id
        assert _element_text(by_id["chlabel-merge"]) == "Merge"
    else:
        assert "chlabel-merge" not in by_id

    for i, s_exp in enumerate(expected_samples, start=1):
        assert f"name-{i}" in by_id
        assert _element_text(by_id[f"name-{i}"]) == s_exp["name"]

    # Verify images: geometry, resolution, non-overlap, canvas bounds, exact LUT & Merge pixels
    panel_bboxes_all: list[tuple[str, tuple[float, float, float, float]]] = []
    sample_panel_bboxes: dict[int, list[tuple[float, float, float, float]]] = {}

    for i, s_exp in enumerate(expected_samples, start=1):
        sample_panel_bboxes[i] = []
        norm_list: list[np.ndarray] = []
        for k, ch in enumerate(expected_channels, start=1):
            gid = f"img-{i}-{k}"
            assert gid in by_id
            bbox, rgb = _image_bbox_and_pixels(by_id[gid])
            raw = s_exp["frames_by_name"][ch["name"]].astype(np.float64)
            h, w = raw.shape

            # No cropping, flip, or rotation; embedded PNG resolution >= min(native, 300 dpi finished)
            assert rgb.shape[:2] == (h, w), f"{gid} shape {rgb.shape[:2]} != native {(h, w)}"
            bw = bbox[2] - bbox[0]
            bh = bbox[3] - bbox[1]
            min_req_w = min(w, (bw / 72.0) * 300.0)
            min_req_h = min(h, (bh / 72.0) * 300.0)
            assert rgb.shape[1] >= min_req_w - 0.5
            assert rgb.shape[0] >= min_req_h - 0.5

            # Aspect ratio error < 1%
            disp_ar = bw / bh
            native_ar = w / h
            assert abs(disp_ar - native_ar) / native_ar < 0.01, f"{gid} aspect ratio distorted: {disp_ar} vs {native_ar}"

            # Inside canvas
            assert bbox[0] >= -0.5 and bbox[1] >= -0.5
            assert bbox[2] <= svg_w_pt + 0.5 and bbox[3] <= svg_h_pt + 0.5

            # Exact grayscale linear LUT match
            vmin, vmax = lut_by_ch[ch["name"]]
            norm = np.clip((raw - vmin) / (vmax - vmin), 0.0, 1.0)
            norm_list.append(norm)
            exp_u8 = np.rint(norm * 255.0).astype(np.uint8)
            assert np.array_equal(rgb[:, :, 0], rgb[:, :, 1])
            assert np.array_equal(rgb[:, :, 0], rgb[:, :, 2])
            max_diff = int(np.max(np.abs(rgb[:, :, 0].astype(np.int16) - exp_u8.astype(np.int16))))
            assert max_diff <= 1, f"{gid} grayscale LUT mismatch max_diff={max_diff}"

            panel_bboxes_all.append((gid, bbox))
            sample_panel_bboxes[i].append(bbox)

        if has_merge:
            mgid = f"merge-{i}"
            assert mgid in by_id
            mbbox, mrgb = _image_bbox_and_pixels(by_id[mgid])
            h, w = norm_list[0].shape
            assert mrgb.shape[:2] == (h, w)
            mbw = mbbox[2] - mbbox[0]
            mbh = mbbox[3] - mbbox[1]
            assert abs((mbw / mbh) - (w / h)) / (w / h) < 0.01
            assert mbbox[0] >= -0.5 and mbbox[1] >= -0.5
            assert mbbox[2] <= svg_w_pt + 0.5 and mbbox[3] <= svg_h_pt + 0.5

            acc = np.zeros((h, w, 3), dtype=np.float64)
            for norm, ch in zip(norm_list, expected_channels):
                r, g, b = _wavelength_rgb(ch["emission_nm"])
                acc[:, :, 0] += norm * r
                acc[:, :, 1] += norm * g
                acc[:, :, 2] += norm * b
            exp_merge = np.rint(np.clip(acc, 0.0, 1.0) * 255.0).astype(np.uint8)
            max_diff = int(np.max(np.abs(mrgb.astype(np.int16) - exp_merge.astype(np.int16))))
            assert max_diff <= 1, f"{mgid} merge pixel mismatch max_diff={max_diff}"

            panel_bboxes_all.append((mgid, mbbox))
            sample_panel_bboxes[i].append(mbbox)
        else:
            assert f"merge-{i}" not in by_id

    # Pairwise non-overlap across all panels
    for a_idx in range(len(panel_bboxes_all)):
        id_a, ba = panel_bboxes_all[a_idx]
        for b_idx in range(a_idx + 1, len(panel_bboxes_all)):
            id_b, bb = panel_bboxes_all[b_idx]
            overlap_x = min(ba[2], bb[2]) - max(ba[0], bb[0])
            overlap_y = min(ba[3], bb[3]) - max(ba[1], bb[1])
            assert not (overlap_x > 0.1 and overlap_y > 0.1), f"Panels {id_a} and {id_b} overlap!"

    # Verify per-sample scale bars & labels
    for i, s_exp in enumerate(expected_samples, start=1):
        sb_gid = f"scalebar-{i}"
        sl_gid = f"scalelabel-{i}"
        assert sb_gid in by_id and sl_gid in by_id

        lbl = _element_text(by_id[sl_gid])
        assert "um" not in lbl.lower(), f"Forbidden ASCII 'um' in scale label: {lbl!r}"
        m_lbl = re.match(r"^(\d+)\s*(\u00b5m|\u03bcm|nm)$", lbl)
        assert m_lbl, f"Invalid scale label format: {lbl!r}"
        lbl_val = int(m_lbl.group(1))
        lbl_unit = m_lbl.group(2)
        assert _is_125_pow10(lbl_val), f"Scale bar value {lbl_val} is not in {{1,2,5}}*10^n"
        lbl_um = lbl_val / 1000.0 if lbl_unit == "nm" else float(lbl_val)

        sb_box = _scalebar_bbox(by_id[sb_gid])
        # Find the host panel of sample i containing this scalebar
        host_bbox = None
        for pb in sample_panel_bboxes[i]:
            if sb_box[0] >= pb[0] - 0.5 and sb_box[2] <= pb[2] + 0.5 and sb_box[1] >= pb[1] - 0.5 and sb_box[3] <= pb[3] + 0.5:
                host_bbox = pb
                break
        assert host_bbox is not None, f"{sb_gid} ({sb_box}) not inside any panel of sample {i}"

        bar_svg_w = sb_box[2] - sb_box[0]
        panel_svg_w = host_bbox[2] - host_bbox[0]
        frac = bar_svg_w / panel_svg_w
        assert 0.08 <= frac <= 0.40, f"{sb_gid} fraction {frac:.4f} outside [0.08, 0.40]"

        sample_w_px = next(iter(s_exp["frames_by_name"].values())).shape[1]
        fov_um = sample_w_px * s_exp["pixel_size_um"]
        actual_bar_um = frac * fov_um
        rel_err = abs(actual_bar_um - lbl_um) / lbl_um
        assert rel_err < 0.01, f"{sb_gid} physical length {actual_bar_um:.6f} um != label {lbl_um} um (err={rel_err:.4%})"

        # Verify scalelabel anchor lies strictly inside host image panel
        sl_txt = next(t for t in by_id[sl_gid].iter() if t.tag.endswith("text"))
        lx, ly, _ = _text_pos_in_svg(sl_txt)
        assert host_bbox[0] <= lx <= host_bbox[2], f"{sl_gid} x={lx} outside host panel {host_bbox}"
        assert host_bbox[1] <= ly <= host_bbox[3], f"{sl_gid} y={ly} outside host panel {host_bbox}"

    return info


def _save_multipage_tiff(path: Path, frames: list[np.ndarray], description: str | None = None) -> None:
    pil_frames = [Image.fromarray(f.astype(np.uint16)) for f in frames]
    tiffinfo = {270: description} if description is not None else {}
    if len(pil_frames) == 1:
        pil_frames[0].save(path, format="TIFF", tiffinfo=tiffinfo)
    else:
        pil_frames[0].save(
            path,
            format="TIFF",
            save_all=True,
            append_images=pil_frames[1:],
            tiffinfo=tiffinfo,
        )


def _make_synthetic_frame(h: int, w: int, seed: int, peak: int, bg: int = 100) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = rng.normal(loc=bg, scale=12.0, size=(h, w))
    yy, xx = np.mgrid[0:h, 0:w]
    for _ in range(6):
        cy = rng.uniform(h * 0.15, h * 0.85)
        cx = rng.uniform(w * 0.15, w * 0.85)
        rad = rng.uniform(min(h, w) * 0.05, min(h, w) * 0.12)
        blob = np.exp(-((yy - cy) ** 2 + (xx - cx) ** 2) / (2.0 * rad**2))
        img += blob * rng.uniform(peak * 0.5, peak)
    # Add asymmetric orientation marker at top-left to catch any accidental flip/rotation
    img[8:24, 12:36] = peak
    return np.clip(np.rint(img), 0, 65535).astype(np.uint16)


def test_single_channel_no_merge_and_nm_unit(tmp_path: Path) -> None:
    """1 channel -> NO Merge column, pixel size in nm, omitted SignificantBits -> 16."""
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()

    f1 = _make_synthetic_frame(320, 480, seed=11, peak=25000)
    f2 = _make_synthetic_frame(400, 300, seed=12, peak=12000)
    _save_multipage_tiff(in_dir / "s1.tif", [f1])
    _save_multipage_tiff(in_dir / "s2.ome.tif", [f2], description=(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06">'
        '<Image ID="Image:0"><Pixels ID="Pixels:0" PhysicalSizeX="250" PhysicalSizeXUnit="nm" '
        'SizeX="300" SizeY="400" SizeC="1">'
        '<Channel ID="Channel:0:0" Name="GFP" EmissionWavelength="509"/>'
        '</Pixels></Image></OME>'
    ))

    # Case-insensitive JSON keys, omitted SignificantBits -> default 16, unit in nm
    (in_dir / "s1.json").write_text(json.dumps({
        "physicalsizex": 120,
        "PHYSICALSIZEXUNIT": "nm",
        "cHaNnElS": [{"nAmE": "GFP", "eMiSsIoNwAvElEnGtH": 509}],
    }), encoding="utf-8")

    (in_dir / "figure.json").write_text(json.dumps({
        "width_cm": 8.3,
        "samples": [
            {"name": "Wildtype", "file": "s1.tif"},
            {"name": "Mutant", "file": "s2.ome.tif"},
        ],
    }), encoding="utf-8")

    _run_cli(in_dir, out_dir)
    _verify_outputs(
        out_dir,
        width_cm=8.3,
        expected_samples=[
            {"name": "Wildtype", "pixel_size_um": 0.12, "bit_depth": 16, "frames_by_name": {"GFP": f1}},
            {"name": "Mutant", "pixel_size_um": 0.25, "bit_depth": 16, "frames_by_name": {"GFP": f2}},
        ],
        expected_channels=[{"name": "GFP", "emission_nm": 509.0}],
    )


@pytest.mark.parametrize("width_cm", [8.3, 17.1])
def test_four_channels_swapped_pages_and_white_band(tmp_path: Path, width_cm: float) -> None:
    """4 channels including >=640nm white, swapped page orders, mixed OME/JSON, mixed units."""
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()

    # Sample 1 (OME-TIFF with &#181;m and TiffData remapping, 384x512)
    s1_dapi = _make_synthetic_frame(384, 512, seed=21, peak=3000)
    s1_gfp = _make_synthetic_frame(384, 512, seed=22, peak=2800)
    s1_mch = _make_synthetic_frame(384, 512, seed=23, peak=3200)
    s1_cy5 = _make_synthetic_frame(384, 512, seed=24, peak=2600)
    # Store pages in scrambled order [cy5, dapi, mch, gfp] and map via TiffData!
    ome_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2015-01">'
        '<Image ID="Image:0"><Pixels ID="Pixels:0" PhysicalSizeX="0.065" PhysicalSizeXUnit="&#181;m" '
        'SignificantBits="12" SizeX="512" SizeY="384" SizeC="4">'
        '<Channel ID="C:0" Name="AF647" EmissionWavelength="665"/>'
        '<Channel ID="C:1" Name="DAPI" EmissionWavelength="461"/>'
        '<Channel ID="C:2" Name="AF568" EmissionWavelength="603"/>'
        '<Channel ID="C:3" Name="AF488" EmissionWavelength="519"/>'
        '<TiffData FirstC="0" IFD="0" PlaneCount="1"/>'
        '<TiffData FirstC="1" IFD="1" PlaneCount="1"/>'
        '<TiffData FirstC="2" IFD="2" PlaneCount="1"/>'
        '<TiffData FirstC="3" IFD="3" PlaneCount="1"/>'
        '</Pixels></Image></OME>'
    )
    _save_multipage_tiff(in_dir / "drug_a.ome.tif", [s1_cy5, s1_dapi, s1_mch, s1_gfp], description=ome_xml)

    # Sample 2 (plain TIFF + companion JSON with different page order [mch, gfp, cy5, dapi], 512x320, 'um' unit)
    s2_dapi = _make_synthetic_frame(512, 320, seed=31, peak=2900)
    s2_gfp = _make_synthetic_frame(512, 320, seed=32, peak=900)
    s2_mch = _make_synthetic_frame(512, 320, seed=33, peak=3500)
    s2_cy5 = _make_synthetic_frame(512, 320, seed=34, peak=1500)
    _save_multipage_tiff(in_dir / "drug_b.tif", [s2_mch, s2_gfp, s2_cy5, s2_dapi], description="ImageJ=1.54f\n")
    (in_dir / "drug_b.json").write_text(json.dumps({
        "PHYSICALSIZEX": 0.45,
        "physicalSizeXUnit": "um",
        "significantbits": 14,
        "CHANNELS": [
            {"NAME": "AF568", "EMISSIONWAVELENGTH": 603},
            {"NAME": "AF488", "EMISSIONWAVELENGTH": 519},
            {"NAME": "AF647", "EMISSIONWAVELENGTH": 665},
            {"NAME": "DAPI", "EMISSIONWAVELENGTH": 461},
        ],
    }), encoding="utf-8")

    # Sample 3 (OME-TIFF with omitted PhysicalSizeXUnit -> default µm, 256x256)
    s3_dapi = _make_synthetic_frame(256, 256, seed=41, peak=2400)
    s3_gfp = _make_synthetic_frame(256, 256, seed=42, peak=2100)
    s3_mch = _make_synthetic_frame(256, 256, seed=43, peak=1800)
    s3_cy5 = _make_synthetic_frame(256, 256, seed=44, peak=2700)
    ome_xml_3 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06">'
        '<Image ID="Image:0"><Pixels ID="Pixels:0" PhysicalSizeX="0.2" SizeX="256" SizeY="256" SizeC="4">'
        '<Channel ID="C:0" Name="DAPI" EmissionWavelength="461"/>'
        '<Channel ID="C:1" Name="AF488" EmissionWavelength="519"/>'
        '<Channel ID="C:2" Name="AF568" EmissionWavelength="603"/>'
        '<Channel ID="C:3" Name="AF647" EmissionWavelength="665"/>'
        '</Pixels></Image></OME>'
    )
    _save_multipage_tiff(in_dir / "ctrl.ome.tif", [s3_dapi, s3_gfp, s3_mch, s3_cy5], description=ome_xml_3)

    (in_dir / "figure.json").write_text(json.dumps({
        "width_cm": width_cm,
        "samples": [
            {"name": "Drug A", "file": "drug_a.ome.tif"},
            {"name": "Drug B", "file": "drug_b.tif"},
            {"name": "Vehicle", "file": "ctrl.ome.tif"},
        ],
    }), encoding="utf-8")

    _run_cli(in_dir, out_dir)
    _verify_outputs(
        out_dir,
        width_cm=width_cm,
        expected_samples=[
            {
                "name": "Drug A",
                "pixel_size_um": 0.065,
                "bit_depth": 12,
                "frames_by_name": {"DAPI": s1_dapi, "AF488": s1_gfp, "AF568": s1_mch, "AF647": s1_cy5},
            },
            {
                "name": "Drug B",
                "pixel_size_um": 0.45,
                "bit_depth": 14,
                "frames_by_name": {"DAPI": s2_dapi, "AF488": s2_gfp, "AF568": s2_mch, "AF647": s2_cy5},
            },
            {
                "name": "Vehicle",
                "pixel_size_um": 0.2,
                "bit_depth": 16,
                "frames_by_name": {"DAPI": s3_dapi, "AF488": s3_gfp, "AF568": s3_mch, "AF647": s3_cy5},
            },
        ],
        expected_channels=[
            {"name": "DAPI", "emission_nm": 461.0},
            {"name": "AF488", "emission_nm": 519.0},
            {"name": "AF568", "emission_nm": 603.0},
            {"name": "AF647", "emission_nm": 665.0},
        ],
    )


def test_sub_micron_nm_scalebar_label(tmp_path: Path) -> None:
    """Verify sub-micron FOV produces integer nm scalebar label (e.g. 500 nm)."""
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()

    f1 = _make_synthetic_frame(256, 256, seed=51, peak=4000)
    f2 = _make_synthetic_frame(256, 256, seed=52, peak=3000)
    _save_multipage_tiff(in_dir / "superres.tif", [f1, f2])
    (in_dir / "superres.json").write_text(json.dumps({
        "PhysicalSizeX": 10,
        "PhysicalSizeXUnit": "nm",
        "SignificantBits": 12,
        "Channels": [
            {"Name": "Ch488", "EmissionWavelength": 515},
            {"Name": "Ch561", "EmissionWavelength": 590},
        ],
    }), encoding="utf-8")
    (in_dir / "figure.json").write_text(json.dumps({
        "width_cm": 8.3,
        "samples": [{"name": "SIM", "file": "superres.tif"}],
    }), encoding="utf-8")

    _run_cli(in_dir, out_dir)
    _verify_outputs(
        out_dir,
        width_cm=8.3,
        expected_samples=[
            {
                "name": "SIM",
                "pixel_size_um": 0.01,
                "bit_depth": 12,
                "frames_by_name": {"Ch488": f1, "Ch561": f2},
            }
        ],
        expected_channels=[
            {"name": "Ch488", "emission_nm": 515.0},
            {"name": "Ch561", "emission_nm": 590.0},
        ],
    )
    root = ET.fromstring((out_dir / "figure.svg").read_text(encoding="utf-8"))
    lbl_el = next(el for el in root.iter() if el.attrib.get("id") == "scalelabel-1")
    assert _element_text(lbl_el).endswith(" nm")


def test_narrow_four_samples_long_names_and_tiffdata_remap(tmp_path: Path) -> None:
    """Stress test: 4 samples x 4 channels (5 cols) at 8.3 cm with long names & TiffData IFD != FirstC."""
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()

    # Sample 1: OME-TIFF where TiffData maps FirstC=0 -> IFD=3, FirstC=1 -> IFD=2, FirstC=2 -> IFD=1, FirstC=3 -> IFD=0
    frames_s1 = [
        _make_synthetic_frame(256, 256, seed=61 + c, peak=2500 + c * 300)
        for c in range(4)
    ]
    # Write reversed order into IFDs [3, 2, 1, 0] so FirstC=0 is at IFD=3
    ome_remap = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06">'
        '<Image ID="Image:0"><Pixels ID="Pixels:0" PhysicalSizeX="0.11" PhysicalSizeXUnit="&#181;m" '
        'SignificantBits="12" SizeX="256" SizeY="256" SizeC="4">'
        '<Channel ID="C:0" Name="DAPI" EmissionWavelength="461"/>'
        '<Channel ID="C:1" Name="Alexa Fluor 488" EmissionWavelength="519"/>'
        '<Channel ID="C:2" Name="Alexa Fluor 568" EmissionWavelength="603"/>'
        '<Channel ID="C:3" Name="Alexa Fluor 647" EmissionWavelength="665"/>'
        '<TiffData FirstC="0" IFD="3" PlaneCount="1"/>'
        '<TiffData FirstC="1" IFD="2" PlaneCount="1"/>'
        '<TiffData FirstC="2" IFD="1" PlaneCount="1"/>'
        '<TiffData FirstC="3" IFD="0" PlaneCount="1"/>'
        '</Pixels></Image></OME>'
    )
    _save_multipage_tiff(in_dir / "s1.ome.tif", list(reversed(frames_s1)), description=ome_remap)

    sample_specs = [{"name": "Control Group", "file": "s1.ome.tif"}]
    expected_samples = [
        {
            "name": "Control Group",
            "pixel_size_um": 0.11,
            "bit_depth": 12,
            "frames_by_name": {
                "DAPI": frames_s1[0],
                "Alexa Fluor 488": frames_s1[1],
                "Alexa Fluor 568": frames_s1[2],
                "Alexa Fluor 647": frames_s1[3],
            },
        }
    ]

    for idx, (sname, px_um) in enumerate([("Treatment 1", 0.15), ("Treatment 2", 0.30), ("Rescue Line", 0.50)], start=2):
        fs = [_make_synthetic_frame(256, 320, seed=70 + idx * 10 + c, peak=2000 + c * 400) for c in range(4)]
        _save_multipage_tiff(in_dir / f"s{idx}.tif", fs)
        (in_dir / f"s{idx}.json").write_text(json.dumps({
            "PhysicalSizeX": px_um,
            "PhysicalSizeXUnit": "\u03bcm",
            "SignificantBits": 16,
            "Channels": [
                {"Name": "DAPI", "EmissionWavelength": 461},
                {"Name": "Alexa Fluor 488", "EmissionWavelength": 519},
                {"Name": "Alexa Fluor 568", "EmissionWavelength": 603},
                {"Name": "Alexa Fluor 647", "EmissionWavelength": 665},
            ],
        }), encoding="utf-8")
        sample_specs.append({"name": sname, "file": f"s{idx}.tif"})
        expected_samples.append({
            "name": sname,
            "pixel_size_um": px_um,
            "bit_depth": 16,
            "frames_by_name": {
                "DAPI": fs[0],
                "Alexa Fluor 488": fs[1],
                "Alexa Fluor 568": fs[2],
                "Alexa Fluor 647": fs[3],
            },
        })

    (in_dir / "figure.json").write_text(json.dumps({"width_cm": 8.3, "samples": sample_specs}), encoding="utf-8")

    _run_cli(in_dir, out_dir)
    _verify_outputs(
        out_dir,
        width_cm=8.3,
        expected_samples=expected_samples,
        expected_channels=[
            {"name": "DAPI", "emission_nm": 461.0},
            {"name": "Alexa Fluor 488", "emission_nm": 519.0},
            {"name": "Alexa Fluor 568", "emission_nm": 603.0},
            {"name": "Alexa Fluor 647", "emission_nm": 665.0},
        ],
    )


def test_extreme_aspect_ratios_narrow_5col_and_metadata_edge_cases(tmp_path: Path) -> None:
    """Test 1024x256 + 256x1024 at 8.3cm 5-col, hex entity &#xB5;m, incomplete OME fallback, sparse channel."""
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()

    # Sample 1: 256x1024 (1:4 wide!) with &#xB5;m hex entity and sparse channel where p99 == median
    s1_ch1 = _make_synthetic_frame(256, 1024, seed=91, peak=3000)
    s1_ch2 = np.full((256, 1024), 100, dtype=np.uint16)
    s1_ch2[10:20, 10:20] = 2500  # ultra-sparse (< 0.1% signal, so p99 == median == 100)
    s1_ch3 = _make_synthetic_frame(256, 1024, seed=93, peak=2800)
    s1_ch4 = _make_synthetic_frame(256, 1024, seed=94, peak=3200)
    ome_hex = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06">'
        '<Image ID="Image:0"><Pixels ID="Pixels:0" PhysicalSizeX="0.065" PhysicalSizeXUnit="&#xB5;m" '
        'SignificantBits="12" SizeX="1024" SizeY="256" SizeC="4">'
        '<Channel ID="C:0" Name="DAPI" EmissionWavelength="461"/>'
        '<Channel ID="C:1" Name="Alexa Fluor 488" EmissionWavelength="519"/>'
        '<Channel ID="C:2" Name="Alexa Fluor 568" EmissionWavelength="603"/>'
        '<Channel ID="C:3" Name="Alexa Fluor 647" EmissionWavelength="665"/>'
        '</Pixels></Image></OME>'
    )
    _save_multipage_tiff(in_dir / "wide.ome.tif", [s1_ch1, s1_ch2, s1_ch3, s1_ch4], description=ome_hex)

    # Sample 2: 1024x256 (4:1 tall!) with incomplete OME-XML falling back to companion JSON + null SignificantBits
    s2_ch1 = _make_synthetic_frame(1024, 256, seed=95, peak=2900)
    s2_ch2 = np.full((1024, 256), 100, dtype=np.uint16)
    s2_ch2[20:35, 20:35] = 1800
    s2_ch3 = _make_synthetic_frame(1024, 256, seed=97, peak=2400)
    s2_ch4 = _make_synthetic_frame(1024, 256, seed=98, peak=3100)
    incomplete_ome = '<OME><Image><Pixels SizeX="256" SizeY="1024"/></Image></OME>'
    _save_multipage_tiff(in_dir / "tall.ome.tif", [s2_ch1, s2_ch2, s2_ch3, s2_ch4], description=incomplete_ome)
    (in_dir / "tall.json").write_text(json.dumps({
        "physical_size_x": "500 nm",
        "SignificantBits": None,
        "channels": [
            {"name": "DAPI", "emission_wavelength": "461 nm"},
            {"name": "Alexa Fluor 488", "emission_wavelength": 519},
            {"name": "Alexa Fluor 568", "emission_wavelength": 603},
            {"name": "Alexa Fluor 647", "emission_wavelength": 665},
        ],
    }), encoding="utf-8")

    (in_dir / "figure.json").write_text(json.dumps({
        "width_cm": 8.3,
        "samples": [
            {"name": "Control-LongSampleName", "file": "wide.ome.tif"},
            {"name": "siRNA-Treatment-24h", "file": "tall.ome.tif"},
        ],
    }), encoding="utf-8")

    _run_cli(in_dir, out_dir)
    _verify_outputs(
        out_dir,
        width_cm=8.3,
        expected_samples=[
            {
                "name": "Control-LongSampleName",
                "pixel_size_um": 0.065,
                "bit_depth": 12,
                "frames_by_name": {
                    "DAPI": s1_ch1,
                    "Alexa Fluor 488": s1_ch2,
                    "Alexa Fluor 568": s1_ch3,
                    "Alexa Fluor 647": s1_ch4,
                },
            },
            {
                "name": "siRNA-Treatment-24h",
                "pixel_size_um": 0.5,
                "bit_depth": 16,
                "frames_by_name": {
                    "DAPI": s2_ch1,
                    "Alexa Fluor 488": s2_ch2,
                    "Alexa Fluor 568": s2_ch3,
                    "Alexa Fluor 647": s2_ch4,
                },
            },
        ],
        expected_channels=[
            {"name": "DAPI", "emission_nm": 461.0},
            {"name": "Alexa Fluor 488", "emission_nm": 519.0},
            {"name": "Alexa Fluor 568", "emission_nm": 603.0},
            {"name": "Alexa Fluor 647", "emission_nm": 665.0},
        ],
    )


def test_single_channel_1024px_native_resolution_svg_and_pdf(tmp_path: Path) -> None:
    """Verify 1024x1024 at 17.1cm embeds full 1024px bitmap in both SVG and PDF."""
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()

    f1 = _make_synthetic_frame(1024, 1024, seed=101, peak=40000)
    _save_multipage_tiff(in_dir / "big.tif", [f1])
    (in_dir / "big.json").write_text(json.dumps({
        "PhysicalSizeX": 0.1,
        "PhysicalSizeXUnit": "\u00b5m",
        "SignificantBits": 16,
        "Channels": [{"Name": "DAPI", "EmissionWavelength": 461}],
    }), encoding="utf-8")
    (in_dir / "figure.json").write_text(json.dumps({
        "width_cm": 17.1,
        "samples": [{"name": "Control", "file": "big.tif"}],
    }), encoding="utf-8")

    _run_cli(in_dir, out_dir)
    _verify_outputs(
        out_dir,
        width_cm=17.1,
        expected_samples=[{"name": "Control", "pixel_size_um": 0.1, "bit_depth": 16, "frames_by_name": {"DAPI": f1}}],
        expected_channels=[{"name": "DAPI", "emission_nm": 461.0}],
    )
    pdf_bytes = (out_dir / "figure.pdf").read_bytes()
    assert b"/Width 1024" in pdf_bytes and b"/Height 1024" in pdf_bytes


def test_official_sample_when_env_provided(tmp_path: Path) -> None:
    """Run full deterministic checks on the official sample directory when S03_OFFICIAL_SAMPLE_DIR is set."""
    sample_env = os.environ.get("S03_OFFICIAL_SAMPLE_DIR")
    if not sample_env or not os.path.isdir(sample_env):
        pytest.skip("S03_OFFICIAL_SAMPLE_DIR not set")

    in_dir = Path(sample_env)
    out_dir = tmp_path / "official_out"
    _run_cli(in_dir, out_dir)

    def read_pages(p: Path) -> list[np.ndarray]:
        out = []
        with Image.open(p) as im:
            for idx in range(getattr(im, "n_frames", 1)):
                im.seek(idx)
                out.append(np.array(im))
        return out

    ctrl_pages = read_pages(in_dir / "ctrl.ome.tif")
    sirna_pages = read_pages(in_dir / "sirna.tif")
    ch_names = ["DAPI", "Alexa Fluor 488", "Alexa Fluor 568"]

    _verify_outputs(
        out_dir,
        width_cm=17.1,
        expected_samples=[
            {
                "name": "Control",
                "pixel_size_um": 0.108,
                "bit_depth": 12,
                "frames_by_name": dict(zip(ch_names, ctrl_pages)),
            },
            {
                "name": "siRNA",
                "pixel_size_um": 0.108,
                "bit_depth": 12,
                "frames_by_name": dict(zip(ch_names, sirna_pages)),
            },
        ],
        expected_channels=[
            {"name": "DAPI", "emission_nm": 461.0},
            {"name": "Alexa Fluor 488", "emission_nm": 519.0},
            {"name": "Alexa Fluor 568", "emission_nm": 603.0},
        ],
    )
