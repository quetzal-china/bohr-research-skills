#!/usr/bin/env python3
"""XRD figure self-checking and repair CLI.

Usage:
    python fix_figure.py <input_pack_dir> <output_dir>

Reads ``data.json``, ``figure.svg``, and (if present) ``figure.png`` from
``<input_pack_dir>``, detects and repairs journal-compliance and data-consistency
defects in-place on the SVG while preserving all valid elements, exports a
high-resolution PNG (>= 300 dpi with exact physical width metadata), and writes
``figure.svg``, ``figure.png``, and ``issues.json`` into ``<output_dir>``.
"""

from __future__ import annotations

import copy
import json
import math
import pathlib
import re
import shutil
import statistics
import sys
import warnings
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

warnings.simplefilter("ignore")

import numpy as np
from lxml import etree
from matplotlib import colors as mpl_colors
from PIL import Image
import pymupdf

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
SVG_TAG = f"{{{SVG_NS}}}"

# Full 118-element periodic table (case-sensitive).
ELEMENTS: set[str] = {
    "H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne",
    "Na", "Mg", "Al", "Si", "P", "S", "Cl", "Ar", "K", "Ca",
    "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn",
    "Ga", "Ge", "As", "Se", "Br", "Kr", "Rb", "Sr", "Y", "Zr",
    "Nb", "Mo", "Tc", "Ru", "Rh", "Pd", "Ag", "Cd", "In", "Sn",
    "Sb", "Te", "I", "Xe", "Cs", "Ba", "La", "Ce", "Pr", "Nd",
    "Pm", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb",
    "Lu", "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt", "Au", "Hg",
    "Tl", "Pb", "Bi", "Po", "At", "Rn", "Fr", "Ra", "Ac", "Th",
    "Pa", "U", "Np", "Pu", "Am", "Cm", "Bk", "Cf", "Es", "Fm",
    "Md", "No", "Lr", "Rf", "Db", "Sg", "Bh", "Hs", "Mt", "Ds",
    "Rg", "Cn", "Nh", "Fl", "Mc", "Lv", "Ts", "Og",
}

SINGLE_ELEMENT_SPECIES: set[str] = {
    "H2", "N2", "O2", "O3", "S8", "C60", "C70",
}

ORGANIC_CATION_PREFIXES: tuple[str, ...] = ("MA", "FA")

GREEK_PHASE_PREFIXES: str = "αβγδεθκλμω"

UNICODE_SUB_MAP: dict[str, str] = {
    "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4",
    "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9",
    "․": ".",
}

CARD_ID_PREFIX_RE = re.compile(
    r"^(?:PDF|JCPDS|ICDD|COD|CSD|AMCSD|NO\.?|CARD)(?:[#:\-\s]|$)",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Chemical formula subscript analysis
# ---------------------------------------------------------------------------

def normalize_plain_text(text: str) -> str:
    """Normalize non-breaking spaces and Unicode subscript digits to ASCII."""
    out = text.replace("\xa0", " ").replace("\u2009", " ").replace("\u202f", " ")
    out = "".join(UNICODE_SUB_MAP.get(ch, ch) for ch in out)
    return out


def _match_formula_token(token: str) -> list[bool] | None:
    """Return per-char subscript mask if *token* is a valid chemical formula.

    Returns ``None`` if *token* is not a valid chemical formula with at least
    one numeric stoichiometric subscript.
    """
    if not token or CARD_ID_PREFIX_RE.match(token):
        return None

    n = len(token)
    mask = [False] * n
    i = 0

    # Optional leading Greek phase prefix (e.g. "αFe2O3", "γAl2O3")
    if i < n and token[i] in GREEK_PHASE_PREFIXES:
        i += 1

    # Optional leading stoichiometric multiplier (e.g. "5" in "5H2O" from "CuSO4·5H2O")
    m_lead = re.match(r"^\d+(?:\.\d+)?(?=[A-Z(\[])", token[i:])
    if m_lead:
        i += m_lead.end()

    # Optional organic cation prefix for halide perovskites (e.g. "MAPbI3", "FAPbI3")
    had_organic_cation = False
    for pref in ORGANIC_CATION_PREFIXES:
        if token[i:].startswith(pref) and i + len(pref) < n and token[i + len(pref)].isupper():
            i += len(pref)
            had_organic_cation = True
            break

    start_idx = i
    elem_count = 1 if had_organic_cation else 0
    has_sub = False
    stack: list[str] = []
    pair_map = {")": "(", "]": "["}

    def _valid_stoich(num_str: str) -> bool:
        if num_str == "1":
            return False
        if "." not in num_str and int(num_str) >= 100:
            return False
        return True

    while i < n:
        ch = token[i]
        if ch in "([":
            stack.append(ch)
            i += 1
            continue
        if ch in ")]":
            if not stack or stack[-1] != pair_map[ch]:
                return None
            stack.pop()
            i += 1
            m_num = re.match(r"\d+(?:\.\d+)?", token[i:])
            if m_num:
                if not _valid_stoich(m_num.group(0)):
                    return None
                for k in range(i, i + m_num.end()):
                    mask[k] = True
                has_sub = True
                i += m_num.end()
            continue

        if ch.isupper():
            # Case-sensitive periodic table parse: if followed by lowercase, must be 2-char symbol
            if i + 1 < n and token[i + 1].islower():
                sym = token[i : i + 2]
                if sym not in ELEMENTS:
                    return None
                i += 2
            else:
                sym = ch
                if sym not in ELEMENTS:
                    return None
                i += 1
            elem_count += 1
            m_num = re.match(r"\d+(?:\.\d+)?", token[i:])
            if m_num:
                if not _valid_stoich(m_num.group(0)):
                    return None
                for k in range(i, i + m_num.end()):
                    mask[k] = True
                has_sub = True
                i += m_num.end()
            continue

        return None

    if stack or not has_sub:
        return None

    core = token[start_idx:]
    if elem_count >= 2:
        return mask
    if elem_count == 1 and core in SINGLE_ELEMENT_SPECIES:
        return mask
    return None


def expected_subscript_mask(text: str) -> list[bool]:
    """Compute exact per-character expected subscript boolean mask for *text*."""
    norm = normalize_plain_text(text)
    mask = [False] * len(norm)
    if not norm:
        return mask

    # Split into whitespace-delimited words first so "PDF 71-2194" or "PDF#71-2194" is skipped cleanly
    prev_was_card_kw = False
    for wm in re.finditer(r"\S+", norm):
        w_start, w_end = wm.start(), wm.end()
        word = wm.group(0)
        word_stripped = word.lstrip("([")
        if CARD_ID_PREFIX_RE.match(word_stripped):
            prev_was_card_kw = True
            continue
        if prev_was_card_kw:
            prev_was_card_kw = False
            # Token right after "PDF" / "JCPDS" / "No." is a card ID, not a formula
            if re.match(r"^[#:\-\d()\[\]]+$", word):
                continue

        # Split compound words on common separators (preserving offsets)
        for sm in re.finditer(r"[^/@+,;:=·•~–—|\-_%]+", word):
            sub_tok = sm.group(0)
            abs_start = w_start + sm.start()
            sub_mask = _match_formula_token(sub_tok)
            if sub_mask is None and sub_tok.startswith("(") and sub_tok.endswith(")") and len(sub_tok) > 2:
                inner = _match_formula_token(sub_tok[1:-1])
                if inner is not None:
                    sub_mask = [False] + inner + [False]
            elif sub_mask is None and "(" in sub_tok and sub_tok.endswith(")"):
                # Handle e.g. "In2O3(cubic)" or "Fe2O3(α)" where parenthetical is not a formula
                p_idx = sub_tok.index("(")
                pre = _match_formula_token(sub_tok[:p_idx])
                if pre is not None:
                    sub_mask = pre + [False] * (len(sub_tok) - p_idx)
            if sub_mask is not None:
                for k, flag in enumerate(sub_mask):
                    if flag:
                        mask[abs_start + k] = True
    return mask


def text_to_runs(text: str, sub_mask: list[bool]) -> list[tuple[str, bool]]:
    """Group characters of *text* into contiguous (segment, is_sub) runs."""
    if not text:
        return []
    runs: list[tuple[str, bool]] = []
    cur_chars = [text[0]]
    cur_sub = sub_mask[0]
    for ch, fl in zip(text[1:], sub_mask[1:]):
        if fl == cur_sub:
            cur_chars.append(ch)
        else:
            runs.append(("".join(cur_chars), cur_sub))
            cur_chars = [ch]
            cur_sub = fl
    runs.append(("".join(cur_chars), cur_sub))
    return runs


# ---------------------------------------------------------------------------
# SVG parsing utilities
# ---------------------------------------------------------------------------

def _localname(node: etree._Element) -> str:
    """Safely return local XML tag name, returning '' for comments/PIs."""
    if not isinstance(node.tag, str):
        return ""
    return etree.QName(node).localname


def parse_style(style_str: str | None) -> dict[str, str]:
    out: dict[str, str] = {}
    if not style_str:
        return out
    for part in style_str.split(";"):
        part = part.strip()
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def format_style(style_dict: dict[str, str]) -> str:
    return "; ".join(f"{k}: {v}" for k, v in style_dict.items() if v is not None and v != "")


def parse_length_pt(val: str | None) -> float | None:
    if not val:
        return None
    m = re.match(r"^\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*([a-z%]*)\s*$", val)
    if not m:
        return None
    num = float(m.group(1))
    unit = m.group(2).lower()
    if unit in ("", "pt"):
        return num
    if unit == "px":
        return num * 0.75
    if unit == "in":
        return num * 72.0
    if unit == "cm":
        return num * 72.0 / 2.54
    if unit == "mm":
        return num * 72.0 / 25.4
    return num


def _fmt_num(val: float) -> str:
    """Format SVG coordinate with up to 6 decimal places, stripping trailing zeros."""
    s = f"{val:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def parse_font_size_val(val: str | None, parent_fs: float | None = None) -> float | None:
    """Parse numeric CSS font-size in SVG user units (px/pt/%/em/unitless)."""
    if not val:
        return None
    m = re.match(r"^\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*([a-z%]*)\s*$", val)
    if not m:
        return None
    num = float(m.group(1))
    unit = m.group(2).lower()
    if unit in ("", "px", "pt"):
        return num
    if unit == "%":
        return (num / 100.0) * (parent_fs if parent_fs is not None else 7.0)
    if unit == "em":
        return num * (parent_fs if parent_fs is not None else 7.0)
    return num


def extract_font_size_from_prop(
    elem: etree._Element,
    stop_at: etree._Element,
    parent_fs: float | None = None,
) -> float | None:
    """Resolve font-size including CSS `font:` shorthand."""
    fs_str = get_effective_prop(elem, stop_at, "font-size")
    if fs_str:
        return parse_font_size_val(fs_str, parent_fs=parent_fs)
    font_sh = get_effective_prop(elem, stop_at, "font")
    if font_sh:
        m = re.search(r"(\d+(?:\.\d+)?(?:px|pt|%|em))", font_sh, re.IGNORECASE)
        if m:
            return parse_font_size_val(m.group(1), parent_fs=parent_fs)
    return None


def normalize_color(color_str: str | None) -> str | None:
    """Normalize CSS color string to lowercase #rrggbb, or None if none/transparent."""
    if not color_str:
        return None
    c = color_str.strip().lower()
    if c in ("none", "transparent", "inherit", ""):
        return None
    m_rgb = re.match(r"^rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$", c)
    if m_rgb:
        r, g, b = (int(m_rgb.group(k)) for k in (1, 2, 3))
        return f"#{r:02x}{g:02x}{b:02x}"
    try:
        return mpl_colors.to_hex(c).lower()
    except ValueError:
        return c


def is_black_or_default(color_hex: str | None) -> bool:
    return color_hex is None or color_hex in ("#000000", "#000", "black")


def parse_path_points(d_str: str | None) -> list[tuple[float, float]]:
    """Parse M/L/H/V SVG path commands into a list of (x, y) points."""
    if not d_str:
        return []
    tokens = re.findall(r"[MLHVZmlhvz]|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", d_str)
    pts: list[tuple[float, float]] = []
    i = 0
    cmd = None
    cx, cy = 0.0, 0.0
    while i < len(tokens):
        tok = tokens[i]
        if tok in "MLHVZmlhvz":
            cmd = tok
            i += 1
            if cmd in "Zz":
                continue
            continue
        if cmd in ("M", "L"):
            cx, cy = float(tokens[i]), float(tokens[i + 1])
            pts.append((cx, cy))
            i += 2
            if cmd == "M":
                cmd = "L"
        elif cmd in ("m", "l"):
            cx += float(tokens[i])
            cy += float(tokens[i + 1])
            pts.append((cx, cy))
            i += 2
            if cmd == "m":
                cmd = "l"
        elif cmd == "H":
            cx = float(tokens[i])
            pts.append((cx, cy))
            i += 1
        elif cmd == "h":
            cx += float(tokens[i])
            pts.append((cx, cy))
            i += 1
        elif cmd == "V":
            cy = float(tokens[i])
            pts.append((cx, cy))
            i += 1
        elif cmd == "v":
            cy += float(tokens[i])
            pts.append((cx, cy))
            i += 1
        else:
            i += 1
    return pts


def shift_path_d(d_str: str, dx: float, dy: float) -> str:
    """Translate all absolute M/L coordinates in an SVG path string by (dx, dy)."""
    tokens = re.findall(r"[MLZmlz]|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", d_str)
    out: list[str] = []
    i = 0
    cmd = None
    while i < len(tokens):
        tok = tokens[i]
        if tok in "MLZmlz":
            cmd = tok
            out.append(tok)
            i += 1
            continue
        if cmd in ("M", "L"):
            x = float(tokens[i]) + dx
            y = float(tokens[i + 1]) + dy
            out.append(f"{x:.6g}")
            out.append(f"{y:.6g}")
            i += 2
        else:
            out.append(tok)
            i += 1
    return " ".join(out)


def parse_transform(tr: str | None) -> tuple[float, float, float, float, float]:
    """Return (tx, ty, rot_deg, sx, sy) from common matplotlib SVG transforms."""
    tx, ty, rot, sx, sy = 0.0, 0.0, 0.0, 1.0, 1.0
    if not tr:
        return tx, ty, rot, sx, sy
    for m in re.finditer(r"(translate|rotate|scale)\s*\(([^)]*)\)", tr):
        kind = m.group(1)
        nums = [float(v) for v in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", m.group(2))]
        if kind == "translate" and len(nums) >= 1:
            tx += nums[0]
            ty += nums[1] if len(nums) >= 2 else 0.0
        elif kind == "rotate" and len(nums) >= 1:
            rot += nums[0]
        elif kind == "scale" and len(nums) >= 1:
            sx *= nums[0]
            sy *= nums[1] if len(nums) >= 2 else nums[0]
    return tx, ty, rot, sx, sy


def get_effective_prop(elem: etree._Element, stop_at: etree._Element, prop: str) -> str | None:
    """Resolve CSS property from *elem* up to *stop_at* (inclusive)."""
    cur: etree._Element | None = elem
    while cur is not None:
        st = parse_style(cur.get("style"))
        if prop in st:
            return st[prop]
        if cur.get(prop) is not None:
            return cur.get(prop)
        if cur is stop_at:
            break
        cur = cur.getparent()
    return None


# ---------------------------------------------------------------------------
# Geometry & PyMuPDF measurement helpers
# ---------------------------------------------------------------------------

def segment_intersects_rect(
    x1: float, y1: float, x2: float, y2: float,
    rx0: float, ry0: float, rx1: float, ry1: float,
) -> bool:
    """Exact Liang-Barsky test: does segment (x1,y1)-(x2,y2) intersect [rx0,rx1]x[ry0,ry1]?"""
    if max(x1, x2) < rx0 or min(x1, x2) > rx1 or max(y1, y2) < ry0 or min(y1, y2) > ry1:
        return False
    dx = x2 - x1
    dy = y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x1 - rx0),
        (dx, rx1 - x1),
        (-dy, y1 - ry0),
        (dy, ry1 - y1),
    ):
        if p == 0.0:
            if q < 0.0:
                return False
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def rects_overlap(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
    tol: float = 0.2,
) -> bool:
    return (min(a[2], b[2]) - max(a[0], b[0]) > tol) and (min(a[3], b[3]) - max(a[1], b[1]) > tol)


def _normalize_relative_font_sizes_for_mupdf(svg_root: etree._Element) -> None:
    """Resolve relative % / em font-size and dy on <tspan> into absolute px for PyMuPDF."""
    for text_el in svg_root.iter(f"{SVG_TAG}text"):
        parent_fs = extract_font_size_from_prop(text_el, svg_root)
        if not parent_fs or parent_fs <= 0:
            continue
        for ts in text_el.iter(f"{SVG_TAG}tspan"):
            # Resolve font-size in style or attribute
            st = parse_style(ts.get("style"))
            for key_src in ("style", "attr"):
                raw_fs = st.get("font-size") if key_src == "style" else ts.get("font-size")
                if not raw_fs:
                    continue
                s = raw_fs.strip().lower()
                abs_fs = None
                if s.endswith("%"):
                    try:
                        abs_fs = parent_fs * float(s[:-1]) / 100.0
                    except ValueError:
                        pass
                elif s.endswith("em") and not s.endswith("rem"):
                    try:
                        abs_fs = parent_fs * float(s[:-2])
                    except ValueError:
                        pass
                if abs_fs is not None:
                    if key_src == "style":
                        st["font-size"] = f"{abs_fs:.4g}px"
                    else:
                        ts.set("font-size", f"{abs_fs:.4g}px")
            if st:
                ts.set("style", format_style(st))
            raw_dy = ts.get("dy")
            if raw_dy and raw_dy.strip().lower().endswith("em") and not raw_dy.strip().lower().endswith("rem"):
                try:
                    ts.set("dy", f"{float(raw_dy.strip()[:-2]) * parent_fs:.4g}")
                except ValueError:
                    pass


def measure_text_bboxes(
    root: etree._Element,
    text_gids: list[str],
) -> dict[str, dict[str, Any]]:
    """Measure exact tight ink bboxes and baselines for every named text <g> in one PyMuPDF pass.

    Expands the cloned SVG's viewBox by +/-500 pt on all sides so PyMuPDF never
    clips or drops text elements placed partially or completely outside the canvas.
    """
    clone = copy.deepcopy(root)
    _normalize_relative_font_sizes_for_mupdf(clone)
    pad_vb = 500.0
    vb_parts = [float(v) for v in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", clone.get("viewBox", ""))]
    if len(vb_parts) == 4:
        vx, vy, vw, vh = vb_parts
    else:
        vx, vy = 0.0, 0.0
        vw = parse_length_pt(clone.get("width")) or 300.0
        vh = parse_length_pt(clone.get("height")) or 400.0
    clone.set("viewBox", f"{vx - pad_vb:g} {vy - pad_vb:g} {vw + 2 * pad_vb:g} {vh + 2 * pad_vb:g}")
    clone.set("width", f"{vw + 2 * pad_vb:g}pt")
    clone.set("height", f"{vh + 2 * pad_vb:g}pt")
    shift_x = pad_vb - vx
    shift_y = pad_vb - vy

    idx_to_gid: dict[int, str] = {}
    gid_set = set(text_gids)

    # First ensure non-target text won't collide with our color IDs (IDs start at 0x000001)
    next_id = 1
    for elem in clone.iter(f"{SVG_TAG}g"):
        gid = elem.get("id")
        if gid in gid_set:
            r = ((next_id >> 16) & 0xFF)
            g_col = ((next_id >> 8) & 0xFF)
            b = (next_id & 0xFF)
            if r == 0 and g_col == 0 and b == 0:
                next_id += 1
                b = 1
            color_int = (r << 16) | (g_col << 8) | b
            hex_col = f"#{color_int:06x}"
            idx_to_gid[color_int] = gid
            next_id += 1

            for node in elem.iter():
                local = _localname(node)
                if local in ("g", "text", "tspan"):
                    st = parse_style(node.get("style"))
                    st["fill"] = hex_col
                    node.set("style", format_style(st))
                    if "fill" in node.attrib:
                        node.set("fill", hex_col)

    svg_bytes = etree.tostring(clone, encoding="utf-8", xml_declaration=True)
    doc = pymupdf.open(stream=svg_bytes, filetype="svg")
    page = doc[0]
    td = page.get_text("dict")

    spans_by_gid: dict[str, list[dict[str, Any]]] = {gid: [] for gid in text_gids}
    for blk in td.get("blocks", []):
        for ln in blk.get("lines", []):
            ldir = ln.get("dir", (1.0, 0.0))
            for sp in ln.get("spans", []):
                col = sp.get("color")
                gid = idx_to_gid.get(col)
                if gid is not None and sp.get("text", "") != "":
                    sp_copy = dict(sp)
                    sx0, sy0, sx1, sy1 = sp["bbox"]
                    ox, oy = sp["origin"]
                    sp_copy["bbox"] = (sx0 - shift_x, sy0 - shift_y, sx1 - shift_x, sy1 - shift_y)
                    sp_copy["origin"] = (ox - shift_x, oy - shift_y)
                    sp_copy["dir"] = ldir
                    spans_by_gid[gid].append(sp_copy)
    doc.close()

    result: dict[str, dict[str, Any]] = {}
    for gid, spans in spans_by_gid.items():
        if not spans:
            continue
        tx0, ty0, tx1, ty1 = math.inf, math.inf, -math.inf, -math.inf
        bx0, by0, bx1, by1 = math.inf, math.inf, -math.inf, -math.inf
        main_fs = max(sp["size"] for sp in spans)
        main_origins_y = [sp["origin"][1] for sp in spans if sp["size"] >= 0.9 * main_fs]
        base_y = statistics.median(main_origins_y) if main_origins_y else spans[0]["origin"][1]

        for sp in spans:
            sx0, sy0, sx1, sy1 = sp["bbox"]
            ox, oy = sp["origin"]
            fs = sp["size"]
            txt = sp["text"]
            dx_d, dy_d = sp["dir"]
            bx0, by0, bx1, by1 = min(bx0, sx0), min(by0, sy0), max(bx1, sx1), max(by1, sy1)

            if abs(dx_d) >= abs(dy_d):
                has_tall = any(c.isupper() or c.isdigit() or c in "bdfhklt()[]|#°θ%/" for c in txt)
                top_h = (0.72 if has_tall else 0.54) * fs
                has_desc = any(c in "gjpqy(),;_" for c in txt)
                bot_h = (0.21 if has_desc else 0.02) * fs
                ix0, iy0, ix1, iy1 = sx0, oy - top_h, sx1, oy + bot_h
            else:
                has_desc = any(c in "gjpqy(),;_" for c in txt)
                ix0 = ox - 0.72 * fs
                ix1 = ox + (0.21 if has_desc else 0.02) * fs
                iy0, iy1 = sy0, sy1

            tx0, ty0, tx1, ty1 = min(tx0, ix0), min(ty0, iy0), max(tx1, ix1), max(ty1, iy1)

        result[gid] = {
            "tight": (tx0, ty0, tx1, ty1),
            "raw": (bx0, by0, bx1, by1),
            "base_y": base_y,
            "main_fs": main_fs,
            "spans": spans,
        }
    return result


def measure_runs_width(
    runs: list[tuple[str, bool]],
    main_fs: float,
    font_family: str = "Arial",
) -> float:
    """Measure exact rendered advance width of a formatted run list via PyMuPDF."""
    sub_fs = round(main_fs * 0.7, 4)
    sub_dy = round(main_fs * 0.15, 4)
    t_elem = etree.Element(f"{SVG_TAG}text")
    t_elem.set("x", "10")
    t_elem.set("y", "50")
    t_elem.set("style", f"font-size: {main_fs:g}px; font-family: '{font_family}'; text-anchor: start")
    _populate_text_runs(t_elem, runs, main_fs, sub_fs, sub_dy)

    svg = etree.Element(f"{SVG_TAG}svg", width="400pt", height="100pt", viewBox="0 0 400 100")
    svg.append(t_elem)
    doc = pymupdf.open(stream=etree.tostring(svg, encoding="utf-8"), filetype="svg")
    td = doc[0].get_text("dict")
    doc.close()

    min_x, max_x = math.inf, -math.inf
    for blk in td.get("blocks", []):
        for ln in blk.get("lines", []):
            for sp in ln.get("spans", []):
                if sp.get("text"):
                    min_x = min(min_x, sp["bbox"][0])
                    max_x = max(max_x, sp["bbox"][2])
    if max_x > min_x:
        return max_x - 10.0
    return sum(len(seg) * (sub_fs if is_sub else main_fs) * 0.56 for seg, is_sub in runs)


def _populate_text_runs(
    t_elem: etree._Element,
    runs: list[tuple[str, bool]],
    main_fs: float,
    sub_fs: float,
    sub_dy: float,
    fill_hex: str | None = None,
) -> None:
    """Populate *t_elem* with clean reading-order text and <tspan> subscript runs."""
    t_elem.text = None
    for ch in list(t_elem):
        t_elem.remove(ch)

    if not runs:
        t_elem.text = ""
        return

    if all(not is_sub for _, is_sub in runs):
        t_elem.text = "".join(seg for seg, _ in runs)
        return

    cur_sub = False
    for idx, (seg, is_sub) in enumerate(runs):
        if idx == 0 and not is_sub:
            t_elem.text = seg
            cur_sub = False
            continue
        ts = etree.SubElement(t_elem, f"{SVG_TAG}tspan")
        if is_sub and not cur_sub:
            ts.set("dy", f"{sub_dy:g}")
            st = f"font-size: {sub_fs:g}px"
        elif not is_sub and cur_sub:
            ts.set("dy", f"{-sub_dy:g}")
            st = f"font-size: {main_fs:g}px"
        elif is_sub:
            st = f"font-size: {sub_fs:g}px"
        else:
            st = f"font-size: {main_fs:g}px"
        if fill_hex:
            st = f"{st}; fill: {fill_hex}"
        ts.set("style", st)
        ts.text = seg
        cur_sub = is_sub


# ---------------------------------------------------------------------------
# Text group inspection & modification
# ---------------------------------------------------------------------------

@dataclass
class TextInfo:
    gid: str
    g_elem: etree._Element
    text_elem: etree._Element
    plain_text: str
    sub_mask: list[bool]
    main_fs_px: float
    main_fs_pt: float
    fill_hex: str | None
    font_family: str
    anchor: str
    x: float
    y: float
    rotation_deg: float
    is_mathtext: bool
    font_weight: str | None = None
    font_style: str | None = None


def inspect_text_group(
    g_elem: etree._Element,
    gid: str,
    pt_per_unit: float,
    measured: dict[str, Any] | None = None,
) -> TextInfo | None:
    """Inspect a named <g id='gid'> containing a <text> element."""
    text_elems = g_elem.findall(f".//{SVG_TAG}text")
    if not text_elems:
        return None
    t_elem = text_elems[0]

    # Collect inherited transform from any intermediate <g> between g_elem and t_elem
    anc_tx, anc_ty, anc_rot, anc_sx, anc_sy = 0.0, 0.0, 0.0, 1.0, 1.0
    chain: list[etree._Element] = []
    cur: etree._Element | None = t_elem
    while cur is not None:
        chain.append(cur)
        if cur is g_elem:
            break
        cur = cur.getparent()
    chain.reverse()
    for node in chain:
        tx, ty, rot, sx, sy = parse_transform(node.get("transform"))
        anc_tx += tx
        anc_ty += ty
        anc_rot += rot
        anc_sx *= sx
        anc_sy *= sy

    base_fs = extract_font_size_from_prop(t_elem, g_elem) or 7.0
    ff_raw = get_effective_prop(t_elem, g_elem, "font-family") or "Arial"
    font_family = ff_raw.strip().strip("'\"")
    font_weight = get_effective_prop(t_elem, g_elem, "font-weight")
    font_style = get_effective_prop(t_elem, g_elem, "font-style")
    anchor_raw = get_effective_prop(t_elem, g_elem, "text-anchor") or "start"
    fill_raw = get_effective_prop(t_elem, g_elem, "fill")

    tspans = t_elem.findall(f"{SVG_TAG}tspan")
    has_abs_x = len(tspans) >= 2 and sum(1 for ts in tspans if ts.get("x") is not None) >= 2

    chars: list[str] = []
    sub_mask: list[bool] = []
    fs_samples: list[float] = []
    fill_candidates: list[str] = []
    if normalize_color(fill_raw):
        fill_candidates.append(normalize_color(fill_raw))  # type: ignore[arg-type]

    is_mathtext = False
    if has_abs_x:
        is_mathtext = True
        entries: list[tuple[float, int, float, float, str, str | None]] = []
        for idx, ts in enumerate(tspans):
            txt = ts.text or ""
            if not txt:
                continue
            tx_v = float(ts.get("x", "0"))
            ty_v = float(ts.get("y", "0"))
            ts_fs = extract_font_size_from_prop(ts, g_elem, parent_fs=base_fs) or base_fs
            ts_fill = normalize_color(get_effective_prop(ts, g_elem, "fill"))
            if ts_fill:
                fill_candidates.append(ts_fill)
            entries.append((tx_v, idx, ty_v, ts_fs, txt, ts_fill))

        entries.sort(key=lambda e: (e[0], e[1]))
        if entries:
            main_fs_px = max(e[3] for e in entries)
            main_ys = [e[2] for e in entries if e[3] >= 0.9 * main_fs_px]
            main_y = statistics.median(main_ys) if main_ys else entries[0][2]
            for _, _, ty_v, ts_fs, txt, _ in entries:
                norm_txt = normalize_plain_text(txt)
                is_sub = (ts_fs < 0.88 * main_fs_px) or (ty_v - main_y > 0.08 * main_fs_px)
                for raw_ch, norm_ch in zip(txt, norm_txt):
                    chars.append(norm_ch)
                    sub_mask.append(is_sub or (raw_ch in UNICODE_SUB_MAP))
                if not is_sub:
                    fs_samples.append(ts_fs)
        else:
            main_fs_px = base_fs
    elif tspans:
        # Sequential <tspan> (dy / y / baseline-shift)
        raw_runs: list[tuple[str, float, float, str | None]] = []
        base_y_attr = float(t_elem.get("y", "0"))
        cur_y = base_y_attr
        if t_elem.text:
            raw_runs.append((t_elem.text, cur_y, base_fs, None))
        for ts in tspans:
            if ts.get("y") is not None:
                cur_y = float(ts.get("y", str(cur_y)))
            if ts.get("dy") is not None:
                dy_str = ts.get("dy", "0").strip()
                if dy_str.endswith("em"):
                    cur_y += float(dy_str[:-2]) * base_fs
                elif dy_str.endswith("%"):
                    cur_y += (float(dy_str[:-1]) / 100.0) * base_fs
                else:
                    cur_y += float(re.sub(r"[^0-9eE.+\-]", "", dy_str) or "0")
            ts_fs = extract_font_size_from_prop(ts, g_elem, parent_fs=base_fs) or base_fs
            ts_bs = get_effective_prop(ts, g_elem, "baseline-shift")
            ts_fill = normalize_color(get_effective_prop(ts, g_elem, "fill"))
            if ts_fill:
                fill_candidates.append(ts_fill)
            if ts.text:
                raw_runs.append((ts.text, cur_y, ts_fs, ts_bs))
            if ts.tail:
                raw_runs.append((ts.tail, cur_y, base_fs, None))

        main_fs_px = max((r[2] for r in raw_runs), default=base_fs)
        main_ys = [r[1] for r in raw_runs if r[2] >= 0.9 * main_fs_px and r[3] != "sub"]
        main_y = statistics.median(main_ys) if main_ys else base_y_attr
        for txt, ry, rfs, rbs in raw_runs:
            norm_txt = normalize_plain_text(txt)
            is_sub = (rfs < 0.88 * main_fs_px) or (ry - main_y > 0.08 * main_fs_px) or (rbs == "sub")
            for raw_ch, norm_ch in zip(txt, norm_txt):
                chars.append(norm_ch)
                sub_mask.append(is_sub or (raw_ch in UNICODE_SUB_MAP))
            if not is_sub:
                fs_samples.append(rfs)
    else:
        txt = t_elem.text or ""
        norm_txt = normalize_plain_text(txt)
        main_fs_px = base_fs
        fs_samples.append(base_fs)
        for raw_ch, norm_ch in zip(txt, norm_txt):
            chars.append(norm_ch)
            sub_mask.append(raw_ch in UNICODE_SUB_MAP)

    if fs_samples:
        main_fs_px = max(fs_samples)
    main_fs_pt = main_fs_px * pt_per_unit * abs(anc_sy)

    # Determine effective fill color (non-black if explicitly colored)
    fill_hex = Counter(fill_candidates).most_common(1)[0][0] if fill_candidates else None

    # Determine anchor point (x, y) in SVG user space
    if t_elem.get("x") is not None and t_elem.get("y") is not None:
        pos_x = float(t_elem.get("x")) + anc_tx
        pos_y = float(t_elem.get("y")) + anc_ty
    elif measured is not None:
        bx0, by0, bx1, by1 = measured["tight"]
        if gid.startswith("name-"):
            anchor_raw = "end"
            pos_x = bx1
        elif gid.startswith(("plabel-", "xtick-", "xlabel-", "ylabel-")):
            anchor_raw = "middle"
            pos_x = 0.5 * (bx0 + bx1)
        else:
            anchor_raw = "start"
            pos_x = bx0
        pos_y = measured["base_y"]
    else:
        pos_x, pos_y = anc_tx, anc_ty

    # Prefer Arial if mathtext fell back to DejaVu Sans
    if font_family == "DejaVu Sans" and is_mathtext:
        font_family = "Arial"

    return TextInfo(
        gid=gid,
        g_elem=g_elem,
        text_elem=t_elem,
        plain_text="".join(chars),
        sub_mask=sub_mask,
        main_fs_px=main_fs_px,
        main_fs_pt=main_fs_pt,
        fill_hex=fill_hex,
        font_family=font_family,
        anchor=anchor_raw,
        x=pos_x,
        y=pos_y,
        rotation_deg=anc_rot,
        is_mathtext=is_mathtext,
        font_weight=font_weight,
        font_style=font_style,
    )


def set_group_fill_color(g_elem: etree._Element, color_hex: str) -> None:
    """Update fill color on a text group without altering coordinates or text."""
    inner_gs = [ch for ch in g_elem if _localname(ch) == "g"]
    for ig in inner_gs:
        st = parse_style(ig.get("style"))
        if "fill" in st or ig.get("fill") is not None:
            st["fill"] = color_hex
            ig.set("style", format_style(st))
            ig.attrib.pop("fill", None)

    for node in g_elem.iter():
        local = _localname(node)
        if local == "text":
            st = parse_style(node.get("style"))
            st["fill"] = color_hex
            node.set("style", format_style(st))
            node.attrib.pop("fill", None)
        elif local == "tspan":
            st = parse_style(node.get("style"))
            if "fill" in st or node.get("fill") is not None:
                st["fill"] = color_hex
                node.set("style", format_style(st))
                node.attrib.pop("fill", None)


def set_group_stroke_color(g_elem: etree._Element, color_hex: str) -> None:
    """Update stroke color on all <path> elements inside a curve/sticks/leghandle group."""
    st_g = parse_style(g_elem.get("style"))
    if "stroke" in st_g or g_elem.get("stroke") is not None:
        st_g["stroke"] = color_hex
        g_elem.set("style", format_style(st_g))
        g_elem.attrib.pop("stroke", None)
    for p in g_elem.iter(f"{SVG_TAG}path"):
        st = parse_style(p.get("style"))
        st["stroke"] = color_hex
        p.set("style", format_style(st))
        p.attrib.pop("stroke", None)


def get_group_stroke_colors(g_elem: etree._Element) -> list[str]:
    colors: list[str] = []
    for p in g_elem.iter(f"{SVG_TAG}path"):
        c = normalize_color(get_effective_prop(p, g_elem, "stroke"))
        if c:
            colors.append(c)
    return colors


def get_group_stroke_color(g_elem: etree._Element) -> str | None:
    colors = get_group_stroke_colors(g_elem)
    if not colors:
        return None
    return Counter(colors).most_common(1)[0][0]


def rebuild_text_group(
    info: TextInfo,
    new_text: str,
    new_sub_mask: list[bool],
    new_fs_px: float,
    new_fill: str | None,
    anchor_x: float,
    anchor_y: float,
    anchor_mode: str,
    rotation_deg: float = 0.0,
) -> None:
    """Rewrite <g id='...'> contents cleanly with optional subscripts, safe in PyMuPDF."""
    g = info.g_elem
    for ch in list(g):
        g.remove(ch)

    runs = text_to_runs(new_text, new_sub_mask)
    has_sub = any(is_sub for _, is_sub in runs)
    sub_fs = round(new_fs_px * 0.7, 4)
    sub_dy = round(new_fs_px * 0.15, 4)

    # PyMuPDF misaligns text-anchor="end"/"middle" when <tspan>s are present;
    # convert to exact text-anchor="start" using measured width.
    if has_sub and anchor_mode in ("end", "middle"):
        w = measure_runs_width(runs, new_fs_px, info.font_family)
        draw_x = anchor_x - w if anchor_mode == "end" else anchor_x - 0.5 * w
        draw_anchor = "start"
    else:
        draw_x = anchor_x
        draw_anchor = anchor_mode

    style_parts = [
        f"font-size: {new_fs_px:g}px",
        f"font-family: '{info.font_family}'",
    ]
    if info.font_weight and info.font_weight not in ("normal", "400"):
        style_parts.append(f"font-weight: {info.font_weight}")
    if info.font_style and info.font_style != "normal":
        style_parts.append(f"font-style: {info.font_style}")
    style_parts.append(f"text-anchor: {draw_anchor}")
    if new_fill and not is_black_or_default(new_fill):
        style_parts.append(f"fill: {new_fill}")

    t_elem = etree.SubElement(g, f"{SVG_TAG}text")
    t_elem.set("style", "; ".join(style_parts))
    x_s, y_s = _fmt_num(draw_x), _fmt_num(anchor_y)
    t_elem.set("x", x_s)
    t_elem.set("y", y_s)
    rot_str = f"{rotation_deg:g}" if abs(rotation_deg) > 1e-6 else "-0"
    t_elem.set("transform", f"rotate({rot_str} {x_s} {y_s})")

    _populate_text_runs(
        t_elem,
        runs,
        new_fs_px,
        sub_fs,
        sub_dy,
        fill_hex=new_fill if (new_fill and not is_black_or_default(new_fill)) else None,
    )

    # Update info in place
    info.text_elem = t_elem
    info.plain_text = new_text
    info.sub_mask = list(new_sub_mask)
    info.main_fs_px = new_fs_px
    info.fill_hex = new_fill
    info.x = anchor_x
    info.y = anchor_y
    info.anchor = anchor_mode
    info.is_mathtext = False


def shift_text_group(g_elem: etree._Element, dx: float, dy: float) -> None:
    """Translate a text group by (dx, dy) without altering font, text, or subscripts."""
    inner_gs = [ch for ch in g_elem if _localname(ch) == "g"]
    if inner_gs and inner_gs[0].get("transform") and "translate" in inner_gs[0].get("transform", ""):
        ig = inner_gs[0]
        tr = ig.get("transform", "")
        def _rep(m: re.Match[str]) -> str:
            nums = [float(v) for v in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", m.group(1))]
            nx = nums[0] + dx
            ny = (nums[1] if len(nums) >= 2 else 0.0) + dy
            return f"translate({_fmt_num(nx)} {_fmt_num(ny)})"
        ig.set("transform", re.sub(r"translate\s*\(([^)]*)\)", _rep, tr, count=1))
        return

    for t in g_elem.findall(f".//{SVG_TAG}text"):
        if t.get("x") is not None and t.get("y") is not None:
            nx = float(t.get("x")) + dx
            ny = float(t.get("y")) + dy
            x_s, y_s = _fmt_num(nx), _fmt_num(ny)
            t.set("x", x_s)
            t.set("y", y_s)
            tr = t.get("transform", "")
            if "rotate(" in tr:
                def _rot_rep(m: re.Match[str]) -> str:
                    ang = m.group(1)
                    return f"rotate({ang} {x_s} {y_s})"
                t.set("transform", re.sub(r"rotate\(\s*([^\s,)]+)[^)]*\)", _rot_rep, tr, count=1))
        else:
            tr = t.get("transform", "")
            t.set("transform", f"translate({_fmt_num(dx)} {_fmt_num(dy)}) {tr}".strip())


def set_simple_font_size(info: TextInfo, new_fs_px: float, pt_per_unit: float) -> None:
    """Update font size on a text group; minimal edit for plain <text>, clean rebuild if tspans."""
    if not info.is_mathtext and not info.text_elem.findall(f"{SVG_TAG}tspan"):
        st = parse_style(info.text_elem.get("style"))
        if "font" in st:
            st.pop("font", None)
            st.setdefault("font-family", f"'{info.font_family}'")
        st["font-size"] = f"{new_fs_px:g}px"
        info.text_elem.set("style", format_style(st))
        info.text_elem.attrib.pop("font-size", None)
        info.main_fs_px = new_fs_px
        info.main_fs_pt = new_fs_px * pt_per_unit
    else:
        rebuild_text_group(
            info=info,
            new_text=info.plain_text,
            new_sub_mask=info.sub_mask,
            new_fs_px=new_fs_px,
            new_fill=info.fill_hex,
            anchor_x=info.x,
            anchor_y=info.y,
            anchor_mode=info.anchor,
            rotation_deg=info.rotation_deg,
        )
        info.main_fs_pt = new_fs_px * pt_per_unit


# ---------------------------------------------------------------------------
# Panel & coordinate-mapping discovery
# ---------------------------------------------------------------------------

@dataclass
class PanelGeom:
    name: str
    ax_box: tuple[float, float, float, float]  # (x0, y0, x1, y1)
    x_scale: float  # x_svg = x_scale * two_theta + x_offset
    x_offset: float
    curves: dict[int, list[tuple[float, float]]] = field(default_factory=dict)
    sticks: dict[int, list[tuple[float, float, float]]] = field(default_factory=dict)

    def tt2x(self, tt: float) -> float:
        return self.x_scale * tt + self.x_offset

    def x2tt(self, x: float) -> float:
        return (x - self.x_offset) / self.x_scale


def find_panel_geometry(
    root: etree._Element,
    by_id: dict[str, etree._Element],
    data: dict[str, Any],
    panel: str,
) -> PanelGeom:
    """Discover panel axes box and exact SVG-x <-> 2theta mapping from curves & clipPath."""
    samples = data["samples"]
    x_range = data["panels"][panel]["x_range"]
    r0, r1 = float(x_range[0]), float(x_range[1])

    curves: dict[int, list[tuple[float, float]]] = {}
    clip_id: str | None = None
    for i in range(1, len(samples) + 1):
        g = by_id.get(f"curve-{panel}{i}")
        if g is None:
            continue
        p = g.find(f".//{SVG_TAG}path")
        if p is not None:
            pts = parse_path_points(p.get("d"))
            curves[i] = pts
            if clip_id is None and p.get("clip-path"):
                m = re.search(r"url\(#([^)]+)\)", p.get("clip-path", ""))
                if m:
                    clip_id = m.group(1)

    ax_box: tuple[float, float, float, float] | None = None
    if clip_id:
        cp = root.xpath(f".//*[@id='{clip_id}']")
        if cp:
            rect = cp[0].find(f".//{SVG_TAG}rect")
            if rect is not None:
                rx = float(rect.get("x", "0"))
                ry = float(rect.get("y", "0"))
                rw = float(rect.get("width", "1"))
                rh = float(rect.get("height", "1"))
                ax_box = (rx, ry, rx + rw, ry + rh)

    if ax_box is None:
        # Fallback: infer from parent axes group patches/curves
        g1 = by_id.get(f"curve-{panel}1")
        if g1 is not None and g1.getparent() is not None:
            parent = g1.getparent()
            for child in parent:
                cid = child.get("id", "")
                if cid.startswith("patch_"):
                    p = child.find(f"{SVG_TAG}path")
                    pts = parse_path_points(p.get("d") if p is not None else None)
                    if len(pts) >= 4:
                        xs = [q[0] for q in pts]
                        ys = [q[1] for q in pts]
                        ax_box = (min(xs), min(ys), max(xs), max(ys))
                        break
    if ax_box is None:
        all_pts = [pt for pts in curves.values() for pt in pts]
        xs = [q[0] for q in all_pts] or [0.0, 100.0]
        ys = [q[1] for q in all_pts] or [0.0, 100.0]
        ax_box = (min(xs), min(ys), max(xs), max(ys))

    # Fit exact linear mapping x_svg = m * two_theta + c directly from curve points vs data.json
    x_scale = (ax_box[2] - ax_box[0]) / (r1 - r0)
    x_offset = ax_box[0] - x_scale * r0
    fitted_from_curve = False

    for i, pts in curves.items():
        if len(pts) < 2:
            continue
        tts_all = [float(v) for v in samples[i - 1]["two_theta"]]
        tts_sub = [v for v in tts_all if r0 - 1e-9 <= v <= r1 + 1e-9]
        tts_sub_strict = [v for v in tts_all if r0 + 1e-9 < v < r1 - 1e-9]
        matched_tts: list[float] | None = None
        if len(pts) == len(tts_all):
            matched_tts = tts_all
        elif len(pts) == len(tts_sub):
            matched_tts = tts_sub
        elif len(pts) == len(tts_sub_strict):
            matched_tts = tts_sub_strict
        elif len(pts) < len(tts_all) and "intensity" in samples[i - 1]:
            # Sliding-window correlation fallback for shifted/cropped windows
            intens = np.asarray(samples[i - 1]["intensity"], dtype=float)
            ys_neg = -np.asarray([q[1] for q in pts], dtype=float)
            ys_std = float(np.std(ys_neg))
            m_len = len(pts)
            if ys_std > 1e-9 and m_len >= 10:
                ys_norm = (ys_neg - float(np.mean(ys_neg))) / ys_std
                best_corr = -1.0
                best_idx = -1
                for start in range(0, len(tts_all) - m_len + 1):
                    seg = intens[start : start + m_len]
                    s_std = float(np.std(seg))
                    if s_std < 1e-9:
                        continue
                    corr = float(np.dot((seg - float(np.mean(seg))) / s_std, ys_norm)) / m_len
                    if corr > best_corr:
                        best_corr = corr
                        best_idx = start
                if best_corr > 0.995 and best_idx >= 0:
                    matched_tts = tts_all[best_idx : best_idx + m_len]
        if matched_tts is not None:
            arr_t = np.asarray(matched_tts, dtype=float)
            arr_x = np.asarray([q[0] for q in pts], dtype=float)
            if np.ptp(arr_t) > 1e-6:
                m_fit, c_fit = np.polyfit(arr_t, arr_x, 1)
                resid = float(np.max(np.abs(arr_x - (m_fit * arr_t + c_fit))))
                if resid < 0.05:
                    x_scale = float(m_fit)
                    x_offset = float(c_fit)
                    fitted_from_curve = True
                    break

    sticks: dict[int, list[tuple[float, float, float]]] = {}
    if panel == "a":
        for i in range(1, len(samples) + 1):
            gs = by_id.get(f"sticks-{i}")
            if gs is None:
                continue
            segs: list[tuple[float, float, float]] = []
            for p in gs.findall(f".//{SVG_TAG}path"):
                pts = parse_path_points(p.get("d"))
                if len(pts) >= 2:
                    sx = pts[0][0]
                    sy0 = min(q[1] for q in pts)
                    sy1 = max(q[1] for q in pts)
                    segs.append((sx, sy0, sy1))
            sticks[i] = segs
            # If curves were path-simplified, calibrate x_svg <-> 2theta from stick positions
            if not fitted_from_curve and samples[i - 1].get("card") and len(segs) >= 2:
                card_tts = [float(v) for v in samples[i - 1]["card"]["two_theta"]]
                if len(card_tts) == len(segs):
                    arr_t = np.asarray(card_tts, dtype=float)
                    arr_x = np.asarray([s[0] for s in segs], dtype=float)
                    if np.ptp(arr_t) > 1e-6:
                        m_fit, c_fit = np.polyfit(arr_t, arr_x, 1)
                        if float(np.max(np.abs(arr_x - (m_fit * arr_t + c_fit)))) < 0.05:
                            x_scale = float(m_fit)
                            x_offset = float(c_fit)
                            fitted_from_curve = True

    return PanelGeom(
        name=panel,
        ax_box=ax_box,
        x_scale=x_scale,
        x_offset=x_offset,
        curves=curves,
        sticks=sticks,
    )


# ---------------------------------------------------------------------------
# PNG rendering & verification
# ---------------------------------------------------------------------------

def render_svg_to_png_pixmap(svg_text: str, dpi: int) -> pymupdf.Pixmap:
    if "%" in svg_text or "em\"" in svg_text or "em;" in svg_text:
        try:
            tmp_root = etree.fromstring(svg_text.encode("utf-8"))
            _normalize_relative_font_sizes_for_mupdf(tmp_root)
            svg_text = etree.tostring(tmp_root, encoding="unicode")
        except Exception:
            pass
    patched = svg_text.replace("<svg ", '<svg stroke-linejoin="round" ', 1)
    doc = pymupdf.open(stream=patched.encode("utf-8"), filetype="svg")
    pm = doc[0].get_pixmap(dpi=dpi, alpha=False)
    pm.set_dpi(dpi, dpi)
    doc.close()
    return pm


def check_input_png(
    png_path: pathlib.Path,
    orig_svg_text: str,
    expected_width_cm: float,
    svg_aspect: float | None = None,
) -> tuple[bool, str, str]:
    """Check whether input figure.png has any independent defect.

    Returns ``(has_defect, problem_desc, fix_desc)``.
    """
    if not png_path.exists():
        return True, "缺少 figure.png 文件", "从修正后的 figure.svg 以 600 dpi 重新导出 figure.png"

    try:
        with Image.open(png_path) as im:
            px_w, px_h = im.size
            dpi_info = im.info.get("dpi")
            rgb = im.convert("RGB")
            arr_png = np.asarray(rgb, dtype=np.int16)
    except Exception as exc:
        return True, f"figure.png 无法读取（{exc}）", "从修正后的 figure.svg 以 600 dpi 重新导出 figure.png"

    problems: list[str] = []
    if not dpi_info or dpi_info[0] <= 0 or dpi_info[1] <= 0:
        problems.append("缺少 dpi 元数据标记")
        eff_dpi = None
    else:
        eff_dpi = float(dpi_info[0])
        if eff_dpi < 299.0 or float(dpi_info[1]) < 299.0:
            problems.append(f"分辨率为 {round(eff_dpi)} dpi，低于 300 dpi 要求")
        actual_w_cm = px_w / eff_dpi * 2.54
        if abs(actual_w_cm - expected_width_cm) > 0.08:
            problems.append(
                f"按 dpi 换算的物理宽度为 {actual_w_cm:.2f} cm，与要求 {expected_width_cm:.1f} cm 不符"
            )
    if svg_aspect and px_h > 0:
        png_aspect = px_w / px_h
        if abs(png_aspect - svg_aspect) / max(svg_aspect, 1e-6) > 0.03:
            problems.append(
                f"figure.png 宽高比（{png_aspect:.3f}）与 figure.svg（{svg_aspect:.3f}）不一致"
            )

    # Check visual consistency against the INPUT figure.svg with conservative thresholds
    # so cross-renderer/font-hinting differences never false-positive, while blank/wrong PNGs are caught.
    if not problems and eff_dpi is not None:
        render_dpi = max(72, min(300, int(round(eff_dpi))))
        pm = render_svg_to_png_pixmap(orig_svg_text, render_dpi)
        ref_im = Image.frombytes("RGB", [pm.width, pm.height], pm.samples)
        small_w = min(px_w, pm.width)
        small_h = min(px_h, pm.height)
        im_p = Image.fromarray(arr_png.astype(np.uint8)).resize((small_w, small_h), Image.Resampling.AREA if hasattr(Image.Resampling, "AREA") else Image.Resampling.BILINEAR)
        im_r = ref_im.resize((small_w, small_h), Image.Resampling.BILINEAR)
        ap = np.asarray(im_p, dtype=np.int16)
        ar = np.asarray(im_r, dtype=np.int16)
        bh = max(1, small_h // 8)
        bw = max(1, small_w // 8)
        p_blk = ap[: bh * 8, : bw * 8].reshape(bh, 8, bw, 8, 3).mean(axis=(1, 3))
        r_blk = ar[: bh * 8, : bw * 8].reshape(bh, 8, bw, 8, 3).mean(axis=(1, 3))
        blk_diff = np.max(np.abs(p_blk - r_blk), axis=2)
        # Ink-mask dilated recall/precision reliably catches blank or stale PNGs without false-alarming on AA/hinting
        from scipy.ndimage import binary_dilation
        r_ink = ar.min(axis=2) < 235
        p_ink = ap.min(axis=2) < 235
        r_cnt = int(r_ink.sum())
        p_cnt = int(p_ink.sum())
        ink_mismatch = False
        if r_cnt > 20:
            struct = np.ones((7, 7), dtype=bool)
            r_dil = binary_dilation(r_ink, structure=struct)
            p_dil = binary_dilation(p_ink, structure=struct)
            recall = float((r_ink & p_dil).sum()) / max(1, r_cnt)
            precision = float((p_ink & r_dil).sum()) / max(1, p_cnt) if p_cnt > 0 else 0.0
            if recall < 0.70 or precision < 0.70:
                ink_mismatch = True
        if ink_mismatch or (float((blk_diff > 45.0).mean()) > 0.035 and float(np.abs(ap - ar).mean()) > 8.0):
            problems.append("figure.png 图像内容与 figure.svg 不一致")

    if problems:
        return (
            True,
            "；".join(problems),
            f"从修正后的 figure.svg 按 {expected_width_cm:.1f} cm 成图宽度以 600 dpi 重新导出并写入 dpi 标记",
        )
    return False, "", ""


# ---------------------------------------------------------------------------
# Overlap / placement repair engine
# ---------------------------------------------------------------------------

def _box_collides_panel_geometry(
    box: tuple[float, float, float, float],
    panel: PanelGeom,
    pad: float = 0.15,
    check_axes_bounds: bool = True,
    border_tol: float | None = None,
) -> tuple[bool, str]:
    """Check if *box* intersects any curve, stick, or (optionally) exits panel axes bounds.

    *border_tol*: positive requires staying inside axes by *border_tol* (used for
    repair placement); negative allows being right up to the axes spine and only
    flags when text actually crosses outside the spine (used for detection).
    """
    bx0, by0, bx1, by1 = box
    ax0, ay0, ax1, ay1 = panel.ax_box
    if check_axes_bounds:
        bt = pad if border_tol is None else border_tol
        if bx0 < ax0 + bt or bx1 > ax1 - bt or by0 < ay0 + bt or by1 > ay1 - bt:
            return True, "axes_border"

    rx0, ry0, rx1, ry1 = bx0 - pad, by0 - pad, bx1 + pad, by1 + pad

    for i, pts in panel.curves.items():
        if len(pts) < 2:
            continue
        # Quick x-window filter (curves are sorted in x)
        for k in range(len(pts) - 1):
            p0, p1 = pts[k], pts[k + 1]
            if max(p0[0], p1[0]) < rx0:
                continue
            if min(p0[0], p1[0]) > rx1:
                continue
            if segment_intersects_rect(p0[0], p0[1], p1[0], p1[1], rx0, ry0, rx1, ry1):
                return True, f"curve-{panel.name}{i}"

    for i, segs in panel.sticks.items():
        for sx, sy0, sy1 in segs:
            if rx0 <= sx <= rx1 and max(ry0, sy0) <= min(ry1, sy1):
                return True, f"sticks-{i}"

    return False, ""


def _box_in_canvas(
    box: tuple[float, float, float, float],
    svg_w: float,
    svg_h: float,
    pad: float = 0.3,
) -> bool:
    return box[0] >= -pad and box[1] >= -pad and box[2] <= svg_w + pad and box[3] <= svg_h + pad


def _find_peak_top_y(pts: list[tuple[float, float]], pk_x: float, half_win: float = 4.0) -> float | None:
    near = [p for p in pts if abs(p[0] - pk_x) <= half_win]
    if not near:
        if not pts:
            return None
        nearest = min(pts, key=lambda p: abs(p[0] - pk_x))
        return nearest[1]
    return min(p[1] for p in near)


def _find_curve_right_y(pts: list[tuple[float, float]], ax1: float, span: float = 15.0) -> float | None:
    near = [p[1] for p in pts if p[0] >= ax1 - span]
    if near:
        return min(near)
    if pts:
        return pts[-1][1]
    return None


def _shift_box(box: tuple[float, float, float, float], dx: float, dy: float) -> tuple[float, float, float, float]:
    return (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)


def _score_candidate(
    cand_box: tuple[float, float, float, float],
    panel: PanelGeom | None,
    other_boxes: dict[str, tuple[float, float, float, float]],
    svg_w: float,
    svg_h: float,
    dist_penalty: float,
    pad: float = 1.0,
) -> tuple[int, float]:
    """Return (collision_count, penalty) for ranking candidate placements (lower is better)."""
    collisions = 0
    if not _box_in_canvas(cand_box, svg_w, svg_h, pad=-0.8):
        collisions += 10

    if panel is not None:
        hit, _ = _box_collides_panel_geometry(cand_box, panel, pad=pad, check_axes_bounds=True)
        if hit:
            # Also check strict 0.15 pad to separate slight touch from hard hit
            hit_hard, _ = _box_collides_panel_geometry(cand_box, panel, pad=0.15, check_axes_bounds=True)
            collisions += 5 if hit_hard else 1

    for _, obox in other_boxes.items():
        if rects_overlap(cand_box, obox, tol=-pad * 0.5):
            collisions += 5 if rects_overlap(cand_box, obox, tol=0.1) else 1

    return (collisions, dist_penalty)


# ---------------------------------------------------------------------------
# Main audit & repair pipeline
# ---------------------------------------------------------------------------

def format_tick_value(val: float, sibling_texts: list[str]) -> str:
    """Format a corrected x-tick numeric value matching sibling tick precision."""
    if abs(val - round(val)) < 1e-3:
        # Check if siblings consistently use .1f even for integers
        if sibling_texts and all("." in s for s in sibling_texts):
            dec = max(len(s.split(".")[1]) for s in sibling_texts if "." in s)
            return f"{val:.{dec}f}"
        return str(int(round(val)))
    s = f"{val:.2f}".rstrip("0").rstrip(".")
    return s


def fix_pack(pack_dir: pathlib.Path, out_dir: pathlib.Path) -> list[dict[str, str]]:
    """Audit and repair an XRD figure pack, writing figure.svg, figure.png, issues.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    data_path = pack_dir / "data.json"
    svg_path = pack_dir / "figure.svg"
    png_path = pack_dir / "figure.png"

    data = json.loads(data_path.read_text(encoding="utf-8"))
    orig_svg_text = svg_path.read_text(encoding="utf-8")

    parser = etree.XMLParser(remove_blank_text=False)
    tree = etree.parse(str(svg_path), parser)
    root = tree.getroot()

    issues: list[dict[str, str]] = []
    svg_modified = False

    # 1. Canvas physical dimensions & pt_per_unit
    expected_width_cm = float(
        data.get("width_cm", 8.3 if data.get("column", "single") == "single" else 17.1)
    )
    vb_parts = [float(v) for v in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", root.get("viewBox", ""))]
    svg_w_pt = parse_length_pt(root.get("width")) or (vb_parts[2] if len(vb_parts) == 4 else 235.275591)
    svg_h_pt = parse_length_pt(root.get("height")) or (vb_parts[3] if len(vb_parts) == 4 else 365.9)
    svg_vb_w = vb_parts[2] if len(vb_parts) == 4 else svg_w_pt
    svg_vb_h = vb_parts[3] if len(vb_parts) == 4 else svg_h_pt
    pt_per_unit = svg_w_pt / svg_vb_w if svg_vb_w > 0 else 1.0

    # Index all named <g id="...">
    by_id: dict[str, etree._Element] = {}
    for g in root.iter(f"{SVG_TAG}g"):
        gid = g.get("id")
        if gid:
            by_id[gid] = g

    # Discover panel geometries & curve/stick coordinates
    panel_a = find_panel_geometry(root, by_id, data, "a")
    panel_b = find_panel_geometry(root, by_id, data, "b")

    # Collect all template text group IDs
    text_gids: list[str] = []
    for gid, g in by_id.items():
        if g.find(f".//{SVG_TAG}text") is not None:
            if re.match(
                r"^(?:name-\d+|plabel-\d+-\d+|card-\d+|legend-\d+|xtick-[ab]\d+|xlabel-[ab]|ylabel-[ab]|panel-[ab])$",
                gid,
            ):
                text_gids.append(gid)

    # Initial 1-pass PyMuPDF tight-bbox measurement (before any edits)
    orig_measured = measure_text_bboxes(root, text_gids)

    # Record which elements originally had overlap / out-of-bounds issues
    orig_overlap_gids: dict[str, str] = {}
    for gid in text_gids:
        m = orig_measured.get(gid)
        if m is None:
            continue
        box = m["tight"]
        if not _box_in_canvas(box, svg_vb_w, svg_vb_h, pad=0.3):
            orig_overlap_gids[gid] = "超出画布范围"
            continue
        if gid.startswith(("name-", "plabel-", "card-")):
            hit, target = _box_collides_panel_geometry(
                box, panel_a, pad=0.15, check_axes_bounds=True, border_tol=-0.5
            )
            if hit:
                orig_overlap_gids[gid] = f"与 {target} 重叠" if target != "axes_border" else "超出分图 (a) 边框"
        elif gid.startswith("legend-"):
            hit, target = _box_collides_panel_geometry(
                box, panel_b, pad=0.15, check_axes_bounds=True, border_tol=-0.5
            )
            if hit:
                orig_overlap_gids[gid] = f"与 {target} 重叠" if target != "axes_border" else "超出分图 (b) 边框"
    for i_idx in range(len(text_gids)):
        ga = text_gids[i_idx]
        ma = orig_measured.get(ga)
        if ma is None:
            continue
        for j_idx in range(i_idx + 1, len(text_gids)):
            gb = text_gids[j_idx]
            mb = orig_measured.get(gb)
            if mb is None:
                continue
            if rects_overlap(ma["tight"], mb["tight"], tol=0.25):
                orig_overlap_gids.setdefault(ga, f"与 {gb} 文字重叠")
                orig_overlap_gids.setdefault(gb, f"与 {ga} 文字重叠")

    # Inspect every text group
    text_infos: dict[str, TextInfo] = {}
    for gid in text_gids:
        ti = inspect_text_group(by_id[gid], gid, pt_per_unit, orig_measured.get(gid))
        if ti is not None:
            text_infos[gid] = ti

    samples = data["samples"]
    n_samples = len(samples)

    # -----------------------------------------------------------------------
    # Pass 1: Text content & chemical formula subscript checks
    # -----------------------------------------------------------------------
    def check_and_fix_text_and_sub(
        gid: str,
        expected_text: str,
        role_label: str,
        check_chem_sub: bool = True,
    ) -> None:
        nonlocal svg_modified
        info = text_infos.get(gid)
        if info is None:
            return
        actual_text = info.plain_text.strip()
        exp_clean = normalize_plain_text(expected_text).strip()
        exp_sub = expected_subscript_mask(exp_clean) if check_chem_sub else [False] * len(exp_clean)

        # Trim leading/trailing spaces from info.sub_mask to match stripped actual_text
        l_strip = len(info.plain_text) - len(info.plain_text.lstrip())
        r_strip = len(info.plain_text.rstrip())
        actual_sub = info.sub_mask[l_strip:r_strip]

        text_wrong = actual_text != exp_clean
        sub_wrong = (not text_wrong) and check_chem_sub and (actual_sub != exp_sub)

        if text_wrong or sub_wrong:
            if text_wrong:
                prob = f"{role_label}写成了 {actual_text}，应为 {exp_clean}"
                fix_s = f"改为 {exp_clean}" + ("（并按化学式规范设置下标）" if any(exp_sub) else "")
            else:
                if any(exp_sub) and not any(actual_sub):
                    prob = f"{role_label}（{exp_clean}）中的化学式计量数未写成下标"
                elif any(actual_sub) and not any(exp_sub):
                    prob = f"{role_label}（{exp_clean}）存在不应写成下标的数字"
                else:
                    prob = f"{role_label}（{exp_clean}）化学式下标排版不规范"
                fix_s = f"按化学式规范修正 {exp_clean} 的下标格式"

            rebuild_text_group(
                info=info,
                new_text=exp_clean,
                new_sub_mask=exp_sub,
                new_fs_px=info.main_fs_px,
                new_fill=info.fill_hex,
                anchor_x=info.x,
                anchor_y=info.y,
                anchor_mode=info.anchor,
                rotation_deg=info.rotation_deg,
            )
            issues.append({"element": gid, "problem": prob, "fix": fix_s})
            svg_modified = True

    # 1a. Panel labels: (a), (b) text + check for swapped physical positions
    for p_key in ("a", "b"):
        check_and_fix_text_and_sub(f"panel-{p_key}", f"({p_key})", "分图编号", check_chem_sub=False)

    if "panel-a" in text_infos and "panel-b" in text_infos:
        pa_info, pb_info = text_infos["panel-a"], text_infos["panel-b"]
        a_tl = (panel_a.ax_box[0], panel_a.ax_box[1])
        b_tl = (panel_b.ax_box[0], panel_b.ax_box[1])
        d_aa = math.hypot(pa_info.x - a_tl[0], pa_info.y - a_tl[1])
        d_ab = math.hypot(pa_info.x - b_tl[0], pa_info.y - b_tl[1])
        d_bb = math.hypot(pb_info.x - b_tl[0], pb_info.y - b_tl[1])
        d_ba = math.hypot(pb_info.x - a_tl[0], pb_info.y - a_tl[1])
        if d_ab + 15.0 < d_aa and d_ba + 15.0 < d_bb:
            dx_a, dy_a = pb_info.x - pa_info.x, pb_info.y - pa_info.y
            shift_text_group(pa_info.g_elem, dx_a, dy_a)
            shift_text_group(pb_info.g_elem, -dx_a, -dy_a)
            pa_info.x, pb_info.x = pb_info.x, pa_info.x
            pa_info.y, pb_info.y = pb_info.y, pa_info.y
            issues.append({
                "element": "panel-a, panel-b",
                "problem": "分图编号 (a) 与 (b) 位置互换",
                "fix": "将 (a) 与 (b) 对调回各自分图左上角位置",
            })
            svg_modified = True

    # 1b. Axis labels
    for p_key in ("a", "b"):
        xgid = f"xlabel-{p_key}"
        if xgid in text_infos:
            xtxt = text_infos[xgid].plain_text.strip()
            other_x = text_infos.get(f"xlabel-{'b' if p_key == 'a' else 'a'}")
            other_xtxt = other_x.plain_text.strip() if other_x else "2θ (°)"
            # Standard template uses "2θ (°)"
            valid_x = ("2θ" in xtxt or "2\u03b8" in xtxt) and ("°" in xtxt or "deg" in xtxt.lower()) and ("intensity" not in xtxt.lower())
            if not valid_x or (xtxt != other_xtxt and other_xtxt == "2θ (°)"):
                target_x = "2θ (°)"
                check_and_fix_text_and_sub(xgid, target_x, "横轴标题", check_chem_sub=False)

        ygid = f"ylabel-{p_key}"
        if ygid in text_infos:
            ytxt = text_infos[ygid].plain_text.strip()
            other_y = text_infos.get(f"ylabel-{'b' if p_key == 'a' else 'a'}")
            other_ytxt = other_y.plain_text.strip() if other_y else "Intensity (a.u.)"
            valid_y = ("intensity" in ytxt.lower()) and ("2θ" not in ytxt) and ("°" not in ytxt)
            if not valid_y or (ytxt != other_ytxt and other_ytxt == "Intensity (a.u.)"):
                target_y = "Intensity (a.u.)"
                check_and_fix_text_and_sub(ygid, target_y, "纵轴标题", check_chem_sub=False)

    # 1c. Sample names (name-{i}, legend-{i}), card names (card-{i}), peak labels (plabel-{i}-{j})
    for i, sample in enumerate(samples, 1):
        sname = str(sample["name"])
        check_and_fix_text_and_sub(f"name-{i}", sname, "样品名", check_chem_sub=True)
        check_and_fix_text_and_sub(f"legend-{i}", sname, "图例样品名", check_chem_sub=True)

        card = sample.get("card")
        if card and f"card-{i}" in text_infos:
            cname = str(card["name"])
            check_and_fix_text_and_sub(f"card-{i}", cname, "参考卡片名", check_chem_sub=True)

        for j, pk in enumerate(sample.get("peaks", []), 1):
            pgid = f"plabel-{i}-{j}"
            info = text_infos.get(pgid)
            if info is None:
                continue
            pk_val = float(pk)
            exp_str = f"{pk_val:.1f}"
            actual_str = info.plain_text.strip()
            ok_fmt = bool(re.match(r"^\d+\.\d$", actual_str))
            ok_val = False
            if ok_fmt:
                try:
                    ok_val = abs(float(actual_str) - pk_val) <= 0.0501
                except ValueError:
                    ok_val = False
            if not (ok_fmt and ok_val):
                rebuild_text_group(
                    info=info,
                    new_text=exp_str,
                    new_sub_mask=[False] * len(exp_str),
                    new_fs_px=info.main_fs_px,
                    new_fill=info.fill_hex,
                    anchor_x=info.x,
                    anchor_y=info.y,
                    anchor_mode=info.anchor,
                    rotation_deg=info.rotation_deg,
                )
                issues.append({
                    "element": pgid,
                    "problem": f"峰位标注写成了 {actual_str}，与 data.json 中的 {pk_val}（应标为 {exp_str}）不符",
                    "fix": f"改为 {exp_str}",
                })
                svg_modified = True

    # -----------------------------------------------------------------------
    # Pass 2: X-axis tick alignment with curves
    # -----------------------------------------------------------------------
    for p_key, p_geom in (("a", panel_a), ("b", panel_b)):
        tick_gids = sorted(
            [gid for gid in text_infos if gid.startswith(f"xtick-{p_key}")],
            key=lambda s: int(s.split(f"xtick-{p_key}")[1]),
        )
        # Collect valid sibling tick strings for formatting style consistency
        valid_sibling_strs: list[str] = []
        tick_records: list[tuple[str, float, float, float]] = []
        for tgid in tick_gids:
            info = text_infos[tgid]
            # Find tick mark <use x="..."> in parent <g id="xtick_...">
            parent = info.g_elem.getparent()
            tick_mark_x = info.x
            if parent is not None and parent.get("id", "").startswith("xtick"):
                use_el = parent.find(f".//{SVG_TAG}use")
                if use_el is not None and use_el.get("x") is not None:
                    tick_mark_x = float(use_el.get("x"))
            exp_tt = p_geom.x2tt(tick_mark_x)
            tick_records.append((tgid, tick_mark_x, info.x, exp_tt))
            try:
                cur_val = float(info.plain_text.strip().replace("\u2212", "-"))
                if abs(cur_val - exp_tt) <= 0.05:
                    valid_sibling_strs.append(info.plain_text.strip())
            except ValueError:
                pass

        for tgid, tick_mark_x, text_x, exp_tt in tick_records:
            info = text_infos[tgid]
            actual_str = info.plain_text.strip()
            val_ok = False
            try:
                cur_val = float(actual_str.replace("\u2212", "-"))
                val_ok = abs(cur_val - exp_tt) <= 0.05
            except ValueError:
                val_ok = False
            pos_ok = abs(text_x - tick_mark_x) <= 1.5

            if not val_ok or not pos_ok:
                new_str = format_tick_value(exp_tt, valid_sibling_strs) if not val_ok else actual_str
                new_x = tick_mark_x if not pos_ok else info.x
                probs: list[str] = []
                fixes: list[str] = []
                if not val_ok:
                    probs.append(f"横轴刻度标成了 {actual_str}，与曲线实际位置 2θ={new_str} 不符")
                    fixes.append(f"将刻度文字改为 {new_str}")
                if not pos_ok:
                    probs.append(f"横轴刻度文字水平位置 x={text_x:.1f} 与刻度线 x={tick_mark_x:.1f} 错位")
                    fixes.append(f"将刻度文字对齐到 x={tick_mark_x:.1f}")
                rebuild_text_group(
                    info=info,
                    new_text=new_str,
                    new_sub_mask=[False] * len(new_str),
                    new_fs_px=info.main_fs_px,
                    new_fill=info.fill_hex,
                    anchor_x=new_x,
                    anchor_y=info.y,
                    anchor_mode=info.anchor,
                    rotation_deg=info.rotation_deg,
                )
                issues.append({
                    "element": tgid,
                    "problem": "；".join(probs),
                    "fix": "；".join(fixes),
                })
                svg_modified = True

    # -----------------------------------------------------------------------
    # Pass 3: Font sizes (must be in [6, 8] pt; subscripts allowed smaller)
    # -----------------------------------------------------------------------
    def _role_of(gid: str) -> str:
        if gid.startswith("panel-"):
            return "panel"
        if gid.startswith("xtick-"):
            return "xtick"
        if gid.startswith(("xlabel-", "ylabel-")):
            return "axislabel"
        if gid.startswith("plabel-"):
            return "plabel"
        if gid.startswith("name-"):
            return "name"
        if gid.startswith("legend-"):
            return "legend"
        if gid.startswith("card-"):
            return "card"
        return "other"

    valid_fs_by_role: dict[str, list[float]] = {}
    all_valid_body_fs: list[float] = []
    for gid, info in text_infos.items():
        if 5.95 <= info.main_fs_pt <= 8.05:
            role = _role_of(gid)
            valid_fs_by_role.setdefault(role, []).append(info.main_fs_pt)
            if role != "panel":
                all_valid_body_fs.append(info.main_fs_pt)

    default_body_pt = round(statistics.median(all_valid_body_fs), 2) if all_valid_body_fs else 7.0

    for gid, info in text_infos.items():
        if info.main_fs_pt < 5.95 or info.main_fs_pt > 8.05:
            role = _role_of(gid)
            siblings = valid_fs_by_role.get(role, [])
            if siblings:
                target_pt = round(statistics.median(siblings), 2)
            elif role == "panel":
                target_pt = 8.0 if info.main_fs_pt > 8.05 else 6.0
            else:
                target_pt = min(8.0, max(6.0, default_body_pt))
                if info.main_fs_pt > 8.05 and target_pt > 8.0:
                    target_pt = 8.0
                if info.main_fs_pt < 5.95 and target_pt < 6.0:
                    target_pt = 6.0

            old_pt = info.main_fs_pt
            target_px = target_pt / pt_per_unit
            set_simple_font_size(info, target_px, pt_per_unit)
            issues.append({
                "element": gid,
                "problem": f"字号为 {old_pt:g} pt，超出 6–8 pt 要求",
                "fix": f"字号改为 {target_pt:g} pt",
            })
            svg_modified = True

    # -----------------------------------------------------------------------
    # Pass 4: Color consistency per sample
    # -----------------------------------------------------------------------
    # Check whether legend-{i} texts are colored in this template
    colored_legend_count = sum(
        1 for i in range(1, n_samples + 1)
        if f"legend-{i}" in text_infos and not is_black_or_default(text_infos[f"legend-{i}"].fill_hex)
    )
    legends_are_colored = colored_legend_count >= max(2, (n_samples + 1) // 2)

    sample_color_items: dict[int, list[tuple[str, str, str | None, int, list[str]]]] = {}
    strict_claimed: dict[int, str] = {}
    for i in range(1, n_samples + 1):
        # Collect (gid, kind, current_color, tie_priority, all_colors)
        items: list[tuple[str, str, str | None, int, list[str]]] = []
        for gid, kind, prio in (
            (f"curve-a{i}", "stroke", 7),
            (f"curve-b{i}", "stroke", 5),
            (f"leghandle-{i}", "stroke", 4),
            (f"name-{i}", "fill", 3),
            (f"sticks-{i}", "stroke", 2),
            (f"card-{i}", "fill", 1),
        ):
            if gid not in by_id:
                continue
            if kind == "stroke":
                all_cols = get_group_stroke_colors(by_id[gid])
                col = Counter(all_cols).most_common(1)[0][0] if all_cols else None
            else:
                # Default omitted SVG text fill renders as black (#000000).
                raw_col = text_infos[gid].fill_hex if gid in text_infos else None
                col = raw_col if raw_col is not None else "#000000"
                all_cols = [col]
            items.append((gid, kind, col, prio, all_cols))

        leg_gid = f"legend-{i}"
        if leg_gid in text_infos:
            leg_raw = text_infos[leg_gid].fill_hex
            if legends_are_colored or not is_black_or_default(leg_raw):
                leg_col = leg_raw if leg_raw is not None else "#000000"
                items.append((leg_gid, "fill", leg_col, 0, [leg_col]))

        sample_color_items[i] = items
        counts: Counter[str] = Counter(col for _, _, col, _, _ in items if col)
        if counts:
            top_col, top_cnt = counts.most_common(1)[0]
            if top_cnt > len(items) / 2.0:
                strict_claimed[i] = top_col

    for i in range(1, n_samples + 1):
        items = sample_color_items[i]
        counts = Counter()
        prio_sum: dict[str, int] = {}
        for _, _, col, prio, _ in items:
            if col:
                counts[col] += 1
                prio_sum[col] = prio_sum.get(col, 0) + prio
        if not counts:
            continue
        other_claimed = {c for k, c in strict_claimed.items() if k != i}
        canonical = max(
            counts.keys(),
            key=lambda c: (counts[c], 0 if c in other_claimed else 1, prio_sum[c]),
        )

        for gid, kind, col, _, all_cols in items:
            mismatch = (col != canonical) or any(c != canonical for c in all_cols)
            if mismatch:
                if kind == "stroke":
                    set_group_stroke_color(by_id[gid], canonical)
                else:
                    set_group_fill_color(by_id[gid], canonical)
                    if gid in text_infos:
                        text_infos[gid].fill_hex = canonical
                old_desc = col if col else "默认黑色"
                issues.append({
                    "element": gid,
                    "problem": f"样品 {i}（{samples[i-1]['name']}）的元素 {gid} 颜色为 {old_desc}，与同一样品其他元素颜色 {canonical} 不一致",
                    "fix": f"将 {gid} 颜色统一改为 {canonical}",
                })
                svg_modified = True

    # -----------------------------------------------------------------------
    # Pass 5: Peak label alignment, text-curve/sticks/text overlaps & canvas bounds
    # -----------------------------------------------------------------------
    cur_measured = measure_text_bboxes(root, text_gids)

    # 5a. Check peak labels positioned far away from their true peak in panel (a)
    pk_half_win = max(1.0, 0.25 * abs(panel_a.x_scale))
    plabel_targets: dict[str, tuple[float, float]] = {}
    for i, sample in enumerate(samples, 1):
        pts = panel_a.curves.get(i, [])
        if not pts:
            continue
        for j, pk in enumerate(sample.get("peaks", []), 1):
            pgid = f"plabel-{i}-{j}"
            info = text_infos.get(pgid)
            m = cur_measured.get(pgid)
            if info is None or m is None:
                continue
            pk_x = panel_a.tt2x(float(pk))
            peak_top_y = _find_peak_top_y(pts, pk_x, half_win=pk_half_win)
            if peak_top_y is None:
                continue
            plabel_targets[pgid] = (pk_x, peak_top_y)

            bx0, by0, bx1, by1 = m["tight"]
            cx = 0.5 * (bx0 + bx1)
            base_y = m["base_y"]
            dx_from_pk = abs(cx - pk_x)
            gap_above_peak = peak_top_y - base_y

            # Flag misplacement only if genuinely away from its peak AND ideal spot is clean
            # (so intentionally collision-nudged labels never false-alarm).
            misplaced = (dx_from_pk > 3.5) or (gap_above_peak < -1.0) or (gap_above_peak > 16.0)
            if misplaced:
                target_dx = pk_x - cx
                target_dy = (peak_top_y - 1.6) - base_y
                other_boxes = {k: v["tight"] for k, v in cur_measured.items() if k != pgid}
                ideal_score = _score_candidate(
                    _shift_box(m["tight"], target_dx, target_dy),
                    panel_a, other_boxes, svg_vb_w, svg_vb_h, 0.0, pad=0.6,
                )
                cur_hit, _ = _box_collides_panel_geometry(
                    m["tight"], panel_a, pad=0.15, check_axes_bounds=True, border_tol=-0.5
                )
                # Only move in 5a if ideal spot is completely collision-free OR current spot collides
                if ideal_score[0] > 0 and not cur_hit and dx_from_pk <= 10.0 and gap_above_peak >= -1.0:
                    continue

                best_shift = (target_dx, target_dy)
                best_score = ideal_score
                if best_score[0] > 0:
                    for sdy in (0, -1, -2, -3, -4, -6, -8, -12, 1, 2):
                        for sdx in (0, -2, 2, -4, 4, -6, 6, -10, 10):
                            cdx, cdy = target_dx + sdx, target_dy + sdy
                            sc = _score_candidate(
                                _shift_box(m["tight"], cdx, cdy),
                                panel_a, other_boxes, svg_vb_w, svg_vb_h,
                                math.hypot(sdx, sdy), pad=0.6,
                            )
                            if sc < best_score:
                                best_score = sc
                                best_shift = (cdx, cdy)
                if best_score[0] == 0 and (abs(best_shift[0]) > 1.0 or abs(best_shift[1]) > 1.0):
                    shift_text_group(info.g_elem, best_shift[0], best_shift[1])
                    info.x += best_shift[0]
                    info.y += best_shift[1]
                    cur_measured = measure_text_bboxes(root, text_gids)
                    issues.append({
                        "element": pgid,
                        "problem": f"峰位标注偏离 2θ={float(pk):.1f}° 峰顶正上方位置",
                        "fix": "将峰位标注移动到对应峰顶正上方无遮挡位置",
                    })
                    svg_modified = True
                    orig_overlap_gids.pop(pgid, None)

    # 5b. Check legend block overlap in panel (b) (move legend + leghandles together if colliding with curve-b*)
    leg_text_gids = [f"legend-{i}" for i in range(1, n_samples + 1) if f"legend-{i}" in cur_measured]
    leg_handle_gids = [f"leghandle-{i}" for i in range(1, n_samples + 1) if f"leghandle-{i}" in by_id]
    if leg_text_gids:
        colliding_leg_gids: list[str] = []
        leg_hit_target = ""
        for lgid in leg_text_gids:
            hit, target = _box_collides_panel_geometry(
                cur_measured[lgid]["tight"], panel_b, pad=0.15, check_axes_bounds=True, border_tol=-0.5
            )
            if hit:
                colliding_leg_gids.append(lgid)
                if not leg_hit_target:
                    leg_hit_target = target
        if colliding_leg_gids:
            # Compute combined legend bbox (text + leghandles)
            lx0 = min(cur_measured[lg]["tight"][0] for lg in leg_text_gids)
            ly0 = min(cur_measured[lg]["tight"][1] for lg in leg_text_gids)
            lx1 = max(cur_measured[lg]["tight"][2] for lg in leg_text_gids)
            ly1 = max(cur_measured[lg]["tight"][3] for lg in leg_text_gids)
            for lhg in leg_handle_gids:
                p = by_id[lhg].find(f".//{SVG_TAG}path")
                pts = parse_path_points(p.get("d") if p is not None else None)
                if pts:
                    lx0 = min(lx0, min(q[0] for q in pts))
                    ly0 = min(ly0, min(q[1] for q in pts))
                    lx1 = max(lx1, max(q[0] for q in pts))
                    ly1 = max(ly1, max(q[1] for q in pts))
            leg_box = (lx0, ly0, lx1, ly1)
            lw, lh = lx1 - lx0, ly1 - ly0
            ax0, ay0, ax1, ay1 = panel_b.ax_box
            other_boxes = {k: v["tight"] for k, v in cur_measured.items() if k not in leg_text_gids}

            candidates: list[tuple[float, float]] = [
                # Corners first: upper-left, upper-right, lower-left, lower-right
                (ax0 + 4.0 - lx0, ay0 + 4.0 - ly0),
                (ax1 - 4.0 - lw - lx0, ay0 + 4.0 - ly0),
                (ax0 + 4.0 - lx0, ay1 - 4.0 - lh - ly0),
                (ax1 - 4.0 - lw - lx0, ay1 - 4.0 - lh - ly0),
            ]
            # Fine grid across panel b
            for tx in np.linspace(ax0 + 3.0, max(ax0 + 3.0, ax1 - lw - 3.0), 15):
                for ty in np.linspace(ay0 + 3.0, max(ay0 + 3.0, ay1 - lh - 3.0), 15):
                    candidates.append((float(tx - lx0), float(ty - ly0)))

            best_shift = (0.0, 0.0)
            best_score = _score_candidate(leg_box, panel_b, other_boxes, svg_vb_w, svg_vb_h, 0.0, pad=1.0)
            for cdx, cdy in candidates:
                sc = _score_candidate(
                    _shift_box(leg_box, cdx, cdy),
                    panel_b, other_boxes, svg_vb_w, svg_vb_h,
                    0.01 * math.hypot(cdx, cdy), pad=1.2,
                )
                if sc < best_score:
                    best_score = sc
                    best_shift = (cdx, cdy)

            if abs(best_shift[0]) > 0.1 or abs(best_shift[1]) > 0.1:
                for lg in leg_text_gids:
                    shift_text_group(text_infos[lg].g_elem, best_shift[0], best_shift[1])
                    text_infos[lg].x += best_shift[0]
                    text_infos[lg].y += best_shift[1]
                for lhg in leg_handle_gids:
                    for p in by_id[lhg].iter(f"{SVG_TAG}path"):
                        if p.get("d"):
                            p.set("d", shift_path_d(p.get("d"), best_shift[0], best_shift[1]))
                cur_measured = measure_text_bboxes(root, text_gids)
                reported_elem = ", ".join(colliding_leg_gids)
                issues.append({
                    "element": colliding_leg_gids[0] if len(colliding_leg_gids) == 1 else reported_elem,
                    "problem": f"图例文字与 {leg_hit_target} 重叠" if leg_hit_target != "axes_border" else "图例超出分图 (b) 边框",
                    "fix": "将图例整体移动到分图 (b) 空白无遮挡区域",
                })
                svg_modified = True
                for lg in leg_text_gids:
                    orig_overlap_gids.pop(lg, None)

    # 5c. Individual text overlap & canvas bounds repair (up to 2 passes)
    # Prefer moving displaced elements first, then card > name > plabel > legend > panel > axis/tick
    def _is_displaced(gid: str) -> bool:
        m = cur_measured.get(gid)
        if m is None:
            return False
        box = m["tight"]
        if not _box_in_canvas(box, svg_vb_w, svg_vb_h, pad=0.3):
            return True
        if gid.startswith("name-"):
            # Normally right-aligned near right spine of panel a
            return abs(box[2] - (panel_a.ax_box[2] - 2.1)) > 8.0
        if gid in plabel_targets:
            pk_x, pk_y = plabel_targets[gid]
            cx = 0.5 * (box[0] + box[2])
            return abs(cx - pk_x) > 3.5 or (pk_y - m["base_y"]) < -0.5
        return False

    def _move_priority(gid: str) -> tuple[int, int]:
        disp = 0 if _is_displaced(gid) else 1
        if gid.startswith("card-"):
            return (disp, 0)
        if gid.startswith("name-"):
            return (disp, 1)
        if gid.startswith("plabel-"):
            return (disp, 2)
        if gid.startswith("legend-"):
            return (disp, 3)
        if gid.startswith("panel-"):
            return (disp, 4)
        return (disp, 5)

    moved_reported: set[str] = set()
    for _pass in range(2):
        any_moved = False
        ordered_gids = sorted(text_gids, key=_move_priority)
        for gid in ordered_gids:
            info = text_infos.get(gid)
            m = cur_measured.get(gid)
            if info is None or m is None:
                continue
            box = m["tight"]
            bw, bh = box[2] - box[0], box[3] - box[1]
            other_boxes = {k: v["tight"] for k, v in cur_measured.items() if k != gid}

            panel_for_gid: PanelGeom | None = None
            if gid.startswith(("name-", "plabel-", "card-")):
                panel_for_gid = panel_a
            elif gid.startswith("legend-"):
                panel_for_gid = panel_b

            # Detect active defects on this element
            defect_reasons: list[str] = []
            if not _box_in_canvas(box, svg_vb_w, svg_vb_h, pad=0.3):
                defect_reasons.append("超出画布范围")
            if panel_for_gid is not None:
                hit, target = _box_collides_panel_geometry(
                    box, panel_for_gid, pad=0.15, check_axes_bounds=True, border_tol=-0.5
                )
                if hit:
                    defect_reasons.append(
                        f"与 {target} 重叠" if target != "axes_border" else f"超出分图 ({panel_for_gid.name}) 边框"
                    )
            for ogid, obox in other_boxes.items():
                if rects_overlap(box, obox, tol=0.25):
                    defect_reasons.append(f"与 {ogid} 文字重叠")
                    break

            if not defect_reasons:
                continue

            # Build candidate (dx, dy) search grid tailored to role (always include clamp-inside offset)
            cand_shifts: list[tuple[float, float]] = []
            if panel_for_gid is not None:
                ax0, ay0, ax1, ay1 = panel_for_gid.ax_box
                dx_clamp = max(0.0, (ax0 + 2.0) - box[0]) + min(0.0, (ax1 - 2.0) - box[2])
                dy_clamp = max(0.0, (ay0 + 2.0) - box[1]) + min(0.0, (ay1 - 2.0) - box[3])
            else:
                dx_clamp = max(0.0, 1.5 - box[0]) + min(0.0, (svg_vb_w - 1.5) - box[2])
                dy_clamp = max(0.0, 1.5 - box[1]) + min(0.0, (svg_vb_h - 1.5) - box[3])

            if gid.startswith("card-") and panel_for_gid is not None:
                ax0, ay0, ax1, ay1 = panel_for_gid.ax_box
                for sdy in range(-24, 28, 1):
                    cand_shifts.append((dx_clamp, dy_clamp + float(sdy)))
                for tx in np.linspace(ax0 + 2.0, max(ax0 + 2.0, ax1 - bw - 2.0), 25):
                    for sdy in range(-24, 25, 2):
                        cand_shifts.append((float(tx - box[0]), dy_clamp + float(sdy)))
            elif gid.startswith("name-") and panel_for_gid is not None:
                ax0, ay0, ax1, ay1 = panel_for_gid.ax_box
                # Also try snapping back to right-aligned above own curve tail
                dx_right = (ax1 - 2.1) - box[2]
                for base_dx in (dx_clamp, dx_right):
                    for sdy in range(-28, 29, 1):
                        for sdx in (0, -3, -6, -10, -16, -24, -36):
                            cand_shifts.append((base_dx + float(sdx), dy_clamp + float(sdy)))
            elif gid.startswith("plabel-") and panel_for_gid is not None:
                if gid in plabel_targets:
                    pk_x, pk_y = plabel_targets[gid]
                    cx = 0.5 * (box[0] + box[2])
                    t_dx = pk_x - cx
                    t_dy = (pk_y - 1.8) - m["base_y"]
                    for sdy in (0, -1, -2, -3, -4, -6, -8, -10, -14, 1, 2):
                        for sdx in (0, -2, 2, -4, 4, -8, 8, -12, 12):
                            cand_shifts.append((t_dx + float(sdx), t_dy + float(sdy)))
                for sdy in (0, -1, -2, -3, -4, -5, -6, -8, -10, -14, -18, -24, 1, 2, 3, 4, 6, 10):
                    for sdx in (0, -2, 2, -4, 4, -6, 6, -8, 8, -12, 12, -16, 16, -22, 22):
                        cand_shifts.append((dx_clamp + float(sdx), dy_clamp + float(sdy)))
            else:
                cand_shifts.append((dx_clamp, dy_clamp))
                for sdy in range(-16, 17, 1):
                    for sdx in range(-16, 17, 2):
                        cand_shifts.append((dx_clamp + float(sdx), dy_clamp + float(sdy)))

            best_shift = (0.0, 0.0)
            best_score = _score_candidate(box, panel_for_gid, other_boxes, svg_vb_w, svg_vb_h, 0.0, pad=0.8)
            for cdx, cdy in cand_shifts:
                sc = _score_candidate(
                    _shift_box(box, cdx, cdy),
                    panel_for_gid, other_boxes, svg_vb_w, svg_vb_h,
                    math.hypot(cdx, cdy), pad=0.8,
                )
                if sc < best_score:
                    best_score = sc
                    best_shift = (cdx, cdy)

            if abs(best_shift[0]) > 0.05 or abs(best_shift[1]) > 0.05:
                shift_text_group(info.g_elem, best_shift[0], best_shift[1])
                info.x += best_shift[0]
                info.y += best_shift[1]
                cur_measured = measure_text_bboxes(root, text_gids)
                any_moved = True
                svg_modified = True
                # Only log a separate overlap issue if the element originally had an overlap/OOB issue
                # (avoid false positives if an earlier font-size fix only needed a tiny nudge)
                if gid in orig_overlap_gids and gid not in moved_reported:
                    moved_reported.add(gid)
                    issues.append({
                        "element": gid,
                        "problem": "；".join(defect_reasons),
                        "fix": f"调整 {gid} 位置至无遮挡且在画布内的区域",
                    })
                elif gid not in moved_reported and not any(it["element"] == gid for it in issues):
                    moved_reported.add(gid)
                    issues.append({
                        "element": gid,
                        "problem": "；".join(defect_reasons),
                        "fix": f"调整 {gid} 位置至无遮挡且在画布内的区域",
                    })
        if not any_moved:
            break

    # -----------------------------------------------------------------------
    # Pass 6: Check input figure.png (DPI >= 300, width_cm match, visual sync)
    # -----------------------------------------------------------------------
    svg_aspect = (svg_vb_w / svg_vb_h) if svg_vb_h > 0 else None
    png_has_defect, png_prob, png_fix = check_input_png(
        png_path, orig_svg_text, expected_width_cm, svg_aspect=svg_aspect
    )
    if png_has_defect:
        issues.append({"element": "figure.png", "problem": png_prob, "fix": png_fix})

    # -----------------------------------------------------------------------
    # Write outputs: figure.svg, figure.png, issues.json
    # -----------------------------------------------------------------------
    out_svg = out_dir / "figure.svg"
    out_png = out_dir / "figure.png"
    out_issues = out_dir / "issues.json"

    if not svg_modified and not png_has_defect:
        # Zero issues: preserve original figure.svg and figure.png verbatim
        shutil.copy2(svg_path, out_svg)
        shutil.copy2(png_path, out_png)
    else:
        if svg_modified:
            svg_bytes = etree.tostring(
                tree,
                encoding="utf-8",
                xml_declaration=True,
                pretty_print=False,
            )
            out_svg.write_bytes(svg_bytes)
            final_svg_text = svg_bytes.decode("utf-8")
        else:
            shutil.copy2(svg_path, out_svg)
            final_svg_text = orig_svg_text

        # Export figure.png at 600 dpi (matching tools/svg2png.py default) with exact DPI metadata
        export_dpi = 600
        pm = render_svg_to_png_pixmap(final_svg_text, export_dpi)
        pm.save(str(out_png))

    out_issues.write_text(json.dumps(issues, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return issues


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        sys.stderr.write("Usage: python fix_figure.py <input_pack_dir> <output_dir>\n")
        return 2
    pack_dir = pathlib.Path(args[0])
    out_dir = pathlib.Path(args[1])
    if not pack_dir.is_dir():
        sys.stderr.write(f"Input pack directory not found: {pack_dir}\n")
        return 1
    issues = fix_pack(pack_dir, out_dir)
    print(f"Processed {pack_dir} -> {out_dir}: {len(issues)} issue(s) fixed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
