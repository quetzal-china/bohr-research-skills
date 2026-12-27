#!/usr/bin/env python3
"""Generate publication-ready fluorescence microscopy multi-panel figures.

CLI:
    python -X utf8 make_figure.py <input_dir> <output_dir>

Outputs written into <output_dir>:
    - figure.svg  (editable SVG text via svg.fonttype='none', native-res bitmaps)
    - figure.pdf  (vector PDF with TrueType fonts)
    - figure.png  (300 dpi raster preview)
    - figure_info.json (per-sample pixel size, bit depth, and per-channel LUT)
"""

from __future__ import annotations

import html
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Rectangle
from matplotlib.textpath import TextPath
import numpy as np
from PIL import Image


# Standard scale-bar candidates: {1, 2, 5} * 10^n in nm (< 1 um) and um (>= 1 um).
_SCALE_CANDIDATES_NM = [
    m * (10**n) for n in (0, 1, 2) for m in (1, 2, 5)
]
_SCALE_CANDIDATES_UM = [
    m * (10**n) for n in (0, 1, 2, 3, 4) for m in (1, 2, 5)
]

_FONT_FAMILIES = ["DejaVu Sans", "sans-serif"]


@dataclass
class ChannelMeta:
    name: str
    emission_nm: float
    page_index: int


@dataclass
class SampleData:
    index: int  # 1-based
    name: str
    file_name: str
    pixel_size_um: float
    bit_depth: int
    width_px: int
    height_px: int
    channels_by_name: dict[str, np.ndarray]
    channel_meta_list: list[ChannelMeta]


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _get_ci(mapping: dict[str, Any], key: str, default: Any = None) -> Any:
    """Case-insensitive dictionary lookup (with underscore-insensitive fallback)."""
    if key in mapping:
        return mapping[key]
    key_low = key.lower()
    for k, v in mapping.items():
        if str(k).lower() == key_low:
            return v
    key_norm = key_low.replace("_", "")
    for k, v in mapping.items():
        if str(k).lower().replace("_", "") == key_norm:
            return v
    return default


def _to_um(value: float | str, unit: str | None) -> float:
    """Convert a physical pixel size value to micrometers with clean decimal math."""
    dec_val = Decimal(str(value).strip())
    raw_unit = html.unescape(str(unit if unit is not None else "\u00b5m")).strip().lower()
    if raw_unit in ("", "\u00b5m", "\u03bcm", "um", "micrometer", "micrometers", "micrometre", "micrometres", "micron", "microns"):
        return float(dec_val)
    if raw_unit in ("nm", "nanometer", "nanometers", "nanometre", "nanometres"):
        return float(dec_val / Decimal("1000"))
    if raw_unit in ("mm", "millimeter", "millimeters", "millimetre", "millimetres"):
        return float(dec_val * Decimal("1000"))
    raise ValueError(f"Unsupported pixel size unit: {unit!r}")


def _to_nm(value: float | str, unit: str | None) -> float:
    """Convert an emission wavelength value to nanometers."""
    val = float(str(value).strip())
    raw_unit = html.unescape(str(unit if unit is not None else "nm")).strip().lower()
    if raw_unit in ("", "nm", "nanometer", "nanometers", "nanometre", "nanometres"):
        return val
    if raw_unit in ("\u00b5m", "\u03bcm", "um"):
        return val * 1000.0
    raise ValueError(f"Unsupported wavelength unit: {unit!r}")


def _extract_tag270_text(im: Image.Image) -> str | None:
    """Extract ImageDescription (TIFF tag 270) as a cleaned UTF-8 string if present."""
    desc = None
    if hasattr(im, "tag_v2"):
        desc = im.tag_v2.get(270)
    if desc is None and hasattr(im, "tag"):
        desc = im.tag.get(270)
    if desc is None:
        return None
    if isinstance(desc, (tuple, list)):
        desc = desc[0] if desc else ""
    if isinstance(desc, bytes):
        try:
            text = desc.decode("utf-8")
        except UnicodeDecodeError:
            text = desc.decode("latin-1", errors="replace")
    else:
        text = str(desc)
    text = text.replace("\x00", "").strip()
    return text if text else None


def _parse_ome_xml(xml_text: str) -> tuple[float, int, list[ChannelMeta]] | None:
    """Parse OME-XML from TIFF tag 270. Returns (pixel_size_um, bit_depth, channels) or None."""
    if "<" not in xml_text or "OME" not in xml_text.upper():
        return None
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None

    pixels_el = None
    for el in root.iter():
        if _local_tag(el.tag).lower() == "pixels":
            pixels_el = el
            break
    if pixels_el is None:
        return None

    p_attrib = dict(pixels_el.attrib)
    px_raw = _get_ci(p_attrib, "PhysicalSizeX")
    if px_raw is None:
        px_raw = _get_ci(p_attrib, "PhysicalSizeY")
    if px_raw is None:
        return None

    px_unit = _get_ci(p_attrib, "PhysicalSizeXUnit")
    if px_unit is None:
        px_unit = _get_ci(p_attrib, "PhysicalSizeYUnit", "\u00b5m")
    pixel_size_um = _to_um(px_raw, px_unit)

    sig_bits_raw = _get_ci(p_attrib, "SignificantBits")
    bit_depth = int(float(sig_bits_raw)) if sig_bits_raw not in (None, "") else 16

    channel_els = [ch for ch in list(pixels_el) if _local_tag(ch.tag).lower() == "channel"]
    if not channel_els:
        channel_els = [el for el in pixels_el.iter() if _local_tag(el.tag).lower() == "channel"]
    if not channel_els:
        return None

    # Respect explicit TiffData FirstC -> IFD mapping if provided cleanly per channel.
    tiffdata_els = [td for td in list(pixels_el) if _local_tag(td.tag).lower() == "tiffdata"]
    c_to_ifd: dict[int, int] = {}
    for td in tiffdata_els:
        td_attr = dict(td.attrib)
        first_c = _get_ci(td_attr, "FirstC")
        ifd = _get_ci(td_attr, "IFD")
        plane_count = _get_ci(td_attr, "PlaneCount", "1")
        if first_c is not None and ifd is not None and int(plane_count) == 1:
            c_idx = int(first_c)
            if c_idx not in c_to_ifd:
                c_to_ifd[c_idx] = int(ifd)

    channels: list[ChannelMeta] = []
    for idx, ch_el in enumerate(channel_els):
        c_attr = dict(ch_el.attrib)
        name = _get_ci(c_attr, "Name")
        if name is None or str(name).strip() == "":
            name = _get_ci(c_attr, "ID", f"Channel {idx + 1}")
        em_raw = _get_ci(c_attr, "EmissionWavelength")
        if em_raw is None:
            raise ValueError(f"OME-XML Channel {name!r} missing EmissionWavelength")
        em_unit = _get_ci(c_attr, "EmissionWavelengthUnit", "nm")
        em_nm = _to_nm(em_raw, em_unit)
        page_idx = c_to_ifd.get(idx, idx)
        channels.append(ChannelMeta(name=str(name), emission_nm=em_nm, page_index=page_idx))

    return pixel_size_um, bit_depth, channels


def _find_companion_json(tiff_path: str) -> str | None:
    """Locate companion .json by stripping (.ome)?.tif(f) case-insensitively."""
    directory = os.path.dirname(tiff_path)
    base = os.path.basename(tiff_path)

    candidates: list[str] = []
    stem_ome = re.sub(r"(?i)(?:\.ome)?\.tiff?$", "", base)
    if stem_ome != base:
        candidates.append(os.path.join(directory, stem_ome + ".json"))
    stem_plain = re.sub(r"(?i)\.tiff?$", "", base)
    if stem_plain != base and stem_plain != stem_ome:
        candidates.append(os.path.join(directory, stem_plain + ".json"))

    for cand in candidates:
        if os.path.isfile(cand):
            return cand

    # Case-insensitive directory scan fallback (helpful on case-sensitive filesystems)
    if os.path.isdir(directory):
        target_lows = {os.path.basename(c).lower() for c in candidates}
        for entry in sorted(os.listdir(directory)):
            if entry.lower() in target_lows:
                return os.path.join(directory, entry)
    return None


def _parse_companion_json(json_path: str) -> tuple[float, int, list[ChannelMeta]]:
    """Parse companion metadata JSON with case-insensitive keys."""
    with open(json_path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)

    if not isinstance(data, dict):
        raise ValueError(f"Metadata JSON must be an object: {json_path}")

    # Allow optional nested Pixels dict if present
    meta_dict = data
    if _get_ci(data, "PhysicalSizeX") is None and _get_ci(data, "PhysicalSizeY") is None:
        nested_pixels = _get_ci(data, "Pixels")
        if isinstance(nested_pixels, dict):
            meta_dict = nested_pixels

    px_raw = _get_ci(meta_dict, "PhysicalSizeX")
    if px_raw is None:
        px_raw = _get_ci(meta_dict, "PhysicalSizeY")
    if px_raw is None:
        raise ValueError(f"Missing PhysicalSizeX in {json_path}")

    px_unit = _get_ci(meta_dict, "PhysicalSizeXUnit")
    if px_unit is None:
        px_unit = _get_ci(meta_dict, "PhysicalSizeYUnit", "\u00b5m")
    pixel_size_um = _to_um(px_raw, px_unit)

    sig_bits_raw = _get_ci(meta_dict, "SignificantBits")
    bit_depth = int(float(sig_bits_raw)) if sig_bits_raw not in (None, "") else 16

    ch_list = _get_ci(meta_dict, "Channels")
    if ch_list is None:
        ch_list = _get_ci(data, "Channels")
    if not isinstance(ch_list, list) or not ch_list:
        raise ValueError(f"Missing Channels list in {json_path}")

    channels: list[ChannelMeta] = []
    for idx, ch in enumerate(ch_list):
        if not isinstance(ch, dict):
            raise ValueError(f"Channel entry {idx} is not an object in {json_path}")
        name = _get_ci(ch, "Name")
        if name is None or str(name).strip() == "":
            raise ValueError(f"Channel entry {idx} missing Name in {json_path}")
        em_raw = _get_ci(ch, "EmissionWavelength")
        if em_raw is None:
            raise ValueError(f"Channel {name!r} missing EmissionWavelength in {json_path}")
        em_unit = _get_ci(ch, "EmissionWavelengthUnit", "nm")
        em_nm = _to_nm(em_raw, em_unit)
        channels.append(ChannelMeta(name=str(name), emission_nm=em_nm, page_index=idx))

    return pixel_size_um, bit_depth, channels


def _read_tiff_pages(tiff_path: str) -> tuple[list[np.ndarray], str | None]:
    """Read all pages of a multipage 16-bit grayscale TIFF using PIL.Image + seek()."""
    pages: list[np.ndarray] = []
    tag270: str | None = None
    with Image.open(tiff_path) as im:
        im.seek(0)
        tag270 = _extract_tag270_text(im)
        n_frames = getattr(im, "n_frames", 1)
        for i in range(n_frames):
            im.seek(i)
            arr = np.asarray(im)
            if arr.ndim == 3 and arr.shape[2] == 1:
                arr = arr[:, :, 0]
            if arr.ndim != 2:
                raise ValueError(f"Expected 2D grayscale page at frame {i} of {tiff_path}, got shape {arr.shape}")
            # Ensure native byte order and clean numeric array
            pages.append(np.array(arr, dtype=np.float64, copy=True))
    return pages, tag270


def load_sample(input_dir: str, index_1based: int, sample_spec: dict[str, Any]) -> SampleData:
    """Load one sample's TIFF pages and metadata (OME-XML or companion JSON)."""
    name = str(_get_ci(sample_spec, "name"))
    file_name = str(_get_ci(sample_spec, "file"))
    tiff_path = os.path.join(input_dir, file_name)
    if not os.path.isfile(tiff_path):
        raise FileNotFoundError(f"TIFF file not found: {tiff_path}")

    pages, tag270 = _read_tiff_pages(tiff_path)
    if not pages:
        raise ValueError(f"No frames found in TIFF: {tiff_path}")

    parsed = _parse_ome_xml(tag270) if tag270 else None
    if parsed is None:
        json_path = _find_companion_json(tiff_path)
        if json_path is None:
            raise FileNotFoundError(
                f"Neither valid OME-XML (tag 270) nor companion JSON found for {tiff_path}"
            )
        parsed = _parse_companion_json(json_path)

    pixel_size_um, bit_depth, ch_metas = parsed
    if len(ch_metas) > len(pages):
        raise ValueError(
            f"Metadata lists {len(ch_metas)} channels but TIFF {tiff_path} only has {len(pages)} pages"
        )

    h0, w0 = pages[0].shape
    channels_by_name: dict[str, np.ndarray] = {}
    for ch in ch_metas:
        if ch.page_index < 0 or ch.page_index >= len(pages):
            raise ValueError(
                f"Channel {ch.name!r} page_index {ch.page_index} out of bounds for {tiff_path}"
            )
        page = pages[ch.page_index]
        if page.shape != (h0, w0):
            raise ValueError(f"Inconsistent frame shapes in {tiff_path}: {page.shape} vs {(h0, w0)}")
        channels_by_name[ch.name] = page

    return SampleData(
        index=index_1based,
        name=name,
        file_name=file_name,
        pixel_size_um=pixel_size_um,
        bit_depth=bit_depth,
        width_px=w0,
        height_px=h0,
        channels_by_name=channels_by_name,
        channel_meta_list=ch_metas,
    )


def unify_and_sort_channels(samples: list[SampleData]) -> list[ChannelMeta]:
    """Verify consistent channel sets across all samples and sort by ascending EmissionWavelength."""
    ref_channels = samples[0].channel_meta_list
    # Canonical order sorted by ascending EmissionWavelength (tie-break by name)
    ordered = sorted(ref_channels, key=lambda c: (c.emission_nm, c.name))
    canonical_names = [c.name for c in ordered]
    canonical_low_map = {c.name.strip().lower(): c.name for c in ordered}

    for s in samples[1:]:
        if len(s.channel_meta_list) != len(ordered):
            raise ValueError(
                f"Sample {s.name!r} has {len(s.channel_meta_list)} channels, expected {len(ordered)}"
            )
        # Re-key if whitespace/case differs slightly while verifying 1-to-1 match
        remapped: dict[str, np.ndarray] = {}
        for ch_name, arr in s.channels_by_name.items():
            if ch_name in canonical_names:
                remapped[ch_name] = arr
            else:
                low = ch_name.strip().lower()
                if low in canonical_low_map:
                    remapped[canonical_low_map[low]] = arr
                else:
                    raise ValueError(
                        f"Channel {ch_name!r} in sample {s.name!r} not found in reference channels {canonical_names}"
                    )
        if set(remapped.keys()) != set(canonical_names):
            raise ValueError(
                f"Sample {s.name!r} channels {sorted(remapped.keys())} do not match {sorted(canonical_names)}"
            )
        s.channels_by_name = remapped

    return ordered


def compute_channel_luts(
    samples: list[SampleData],
    ordered_channels: list[ChannelMeta],
) -> dict[str, tuple[int, int]]:
    """Compute a single linear LUT [display_min, display_max] per channel across ALL samples.

    Guarantees:
      - display_min <= median(pooled pixels across all samples)
      - display_max >= p99(pooled pixels across all samples)
      - display_max > display_min
    """
    luts: dict[str, tuple[int, int]] = {}
    for ch in ordered_channels:
        pooled = np.concatenate([s.channels_by_name[ch.name].ravel() for s in samples])
        med = float(np.median(pooled))
        p25 = float(np.percentile(pooled, 25.0))
        p99 = float(np.percentile(pooled, 99.0))
        p998 = float(np.percentile(pooled, 99.8))
        pmin = float(np.min(pooled))
        pmax = float(np.max(pooled))

        vmin = int(math.floor(min(p25, med)))
        vmax = int(math.ceil(max(p998, p99)))
        if vmax <= vmin:
            vmax = int(math.ceil(pmax))
        if vmax <= vmin:
            vmin = int(math.floor(pmin))
            vmax = max(vmin + 1, int(math.ceil(pmax)))

        # Final mathematical assertion of required bounds
        if vmin > med:
            vmin = int(math.floor(med))
        if vmax < p99:
            vmax = int(math.ceil(p99))
        if vmax <= vmin:
            vmax = vmin + 1

        luts[ch.name] = (vmin, vmax)
    return luts


def apply_linear_lut(arr: np.ndarray, vmin: float, vmax: float) -> np.ndarray:
    """Linearly map raw pixel values in [vmin, vmax] to float64 in [0.0, 1.0]."""
    norm = (arr - float(vmin)) / float(vmax - vmin)
    return np.clip(norm, 0.0, 1.0)


def wavelength_to_rgb(emission_nm: float) -> tuple[float, float, float]:
    """Map emission wavelength (nm) to colorblind-safe fluorescence pseudocolor RGB."""
    if emission_nm < 490.0:
        return (0.0, 0.0, 1.0)  # Blue
    if emission_nm < 560.0:
        return (0.0, 1.0, 0.0)  # Green
    if emission_nm < 640.0:
        return (1.0, 0.0, 1.0)  # Magenta (NOT red)
    return (1.0, 1.0, 1.0)  # Gray-white


def make_grayscale_rgb_u8(norm: np.ndarray) -> np.ndarray:
    """Convert normalized [0, 1] 2D image to (H, W, 3) uint8 grayscale RGB."""
    u8 = np.rint(norm * 255.0).astype(np.uint8)
    return np.stack([u8, u8, u8], axis=-1)


def make_merge_rgb_u8(
    norm_channels: list[np.ndarray],
    ordered_channels: list[ChannelMeta],
) -> np.ndarray:
    """Additive pseudocolor synthesis using the same linear LUT mapping as grayscale panels."""
    h, w = norm_channels[0].shape
    acc = np.zeros((h, w, 3), dtype=np.float64)
    for norm, ch in zip(norm_channels, ordered_channels):
        r, g, b = wavelength_to_rgb(ch.emission_nm)
        if r:
            acc[:, :, 0] += norm * r
        if g:
            acc[:, :, 1] += norm * g
        if b:
            acc[:, :, 2] += norm * b
    acc = np.clip(acc, 0.0, 1.0)
    return np.rint(acc * 255.0).astype(np.uint8)


def choose_scale_bar(width_px: int, pixel_size_um: float, target_frac: float = 0.22) -> tuple[float, str]:
    """Select scale bar length in {1, 2, 5} * 10^n occupying 8%-40% of image width.

    Returns (bar_um, formatted_label) where unit is '\u00b5m' or 'nm' (never 'um').
    """
    fov_um = width_px * pixel_size_um
    min_um = 0.08 * fov_um
    max_um = 0.40 * fov_um

    candidates: list[tuple[float, str]] = []
    for v_nm in _SCALE_CANDIDATES_NM:
        um = float(Decimal(v_nm) / Decimal("1000"))
        if min_um <= um <= max_um:
            candidates.append((um, f"{v_nm} nm"))
    for v_um in _SCALE_CANDIDATES_UM:
        um = float(v_um)
        if min_um <= um <= max_um:
            candidates.append((um, f"{v_um} \u00b5m"))

    if not candidates:
        # Fallback for extreme FOV outside standard range (still {1, 2, 5} * 10^n)
        exp = math.floor(math.log10(fov_um * target_frac))
        for e in (exp - 1, exp, exp + 1):
            for m in (1, 2, 5):
                um = m * (10.0**e)
                if min_um <= um <= max_um:
                    if um < 1.0:
                        nm_val = int(round(um * 1000.0))
                        candidates.append((um, f"{nm_val} nm"))
                    else:
                        um_val = int(round(um))
                        candidates.append((um, f"{um_val} \u00b5m"))

    if not candidates:
        raise ValueError(f"Could not find valid scale bar for fov_um={fov_um}")

    # Prefer candidates comfortably away from the 8% and 40% edges (10%-35%) when available
    comfortable = [c for c in candidates if 0.10 * fov_um <= c[0] <= 0.35 * fov_um]
    pool = comfortable if comfortable else candidates
    best = min(pool, key=lambda c: abs(math.log((c[0] / fov_um) / target_frac)))
    return best


def _measure_text_pt(text: str, fontsize_pt: float, weight: str = "normal") -> tuple[float, float]:
    """Measure exact (width_pt, height_pt) of text using matplotlib's TextPath."""
    fp = FontProperties(family=_FONT_FAMILIES, size=fontsize_pt, weight=weight)
    lines = text.split("\n")
    max_w = 0.0
    total_h = 0.0
    line_gap = fontsize_pt * 0.32
    for idx, line in enumerate(lines):
        if not line:
            lh = fontsize_pt
            lw = 0.0
        else:
            tp = TextPath((0, 0), line, prop=fp)
            bb = tp.get_extents()
            lw = float(bb.width)
            lh = max(float(bb.height), fontsize_pt * 0.85)
        max_w = max(max_w, lw)
        total_h += lh + (line_gap if idx > 0 else 0.0)
    return max_w, total_h


def _wrap_text_to_width(text: str, fontsize_pt: float, max_w_pt: float, weight: str = "normal") -> str:
    """Wrap text onto 2 lines at a word boundary only if single-line exceeds max_w_pt."""
    w, _ = _measure_text_pt(text, fontsize_pt, weight=weight)
    if w <= max_w_pt or " " not in text.strip():
        return text

    words = text.split()
    best_wrapped = text
    best_max_w = w
    for split_idx in range(1, len(words)):
        line1 = " ".join(words[:split_idx])
        line2 = " ".join(words[split_idx:])
        w1, _ = _measure_text_pt(line1, fontsize_pt, weight=weight)
        w2, _ = _measure_text_pt(line2, fontsize_pt, weight=weight)
        mw = max(w1, w2)
        if mw < best_max_w:
            best_max_w = mw
            best_wrapped = f"{line1}\n{line2}"
    return best_wrapped


def render_figure(
    samples: list[SampleData],
    ordered_channels: list[ChannelMeta],
    luts: dict[str, tuple[int, int]],
    width_cm: float,
    output_dir: str,
) -> None:
    """Layout and render figure.svg, figure.pdf, and figure.png with exact geometry."""
    plt.rcParams.update(
        {
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "image.composite_image": False,
            "font.family": "sans-serif",
            "font.sans-serif": _FONT_FAMILIES,
            "text.color": "#000000",
        }
    )

    n_samples = len(samples)
    n_channels = len(ordered_channels)
    has_merge = n_channels >= 2
    n_cols = n_channels + (1 if has_merge else 0)

    fig_w_pt = (width_cm / 2.54) * 72.0

    # Typography strictly inside [6.0, 8.0] pt at finished width.
    if width_cm <= 10.0:
        header_pt = 6.5 if n_cols <= 4 else 6.0
        sample_pt = 6.5 if n_cols <= 4 else 6.0
        scale_pt = 6.0
        col_gap_pt = 3.0
        row_gap_pt = 3.5
        margin_left_pt = 4.0
        margin_right_pt = 4.0
        margin_top_pt = 4.5
        margin_bottom_pt = 4.0
        label_pad_pt = 4.0
    else:
        header_pt = 7.5
        sample_pt = 7.5
        scale_pt = 6.5
        col_gap_pt = 4.5
        row_gap_pt = 5.0
        margin_left_pt = 5.5
        margin_right_pt = 5.5
        margin_top_pt = 5.5
        margin_bottom_pt = 5.5
        label_pad_pt = 6.0

    # Determine sample label orientation & left strip width so panels stay generous
    sample_names_raw = [s.name for s in samples]
    max_sname_w_pt = max(_measure_text_pt(nm, sample_pt, weight="bold")[0] for nm in sample_names_raw)
    max_horizontal_strip_pt = fig_w_pt * (0.16 if width_cm <= 10.0 else 0.14)

    rotate_sample_labels = False
    sample_texts_display = list(sample_names_raw)
    if max_sname_w_pt <= max_horizontal_strip_pt:
        left_strip_pt = max_sname_w_pt + label_pad_pt
    else:
        # Try gentle 2-line wrap first
        wrapped = [_wrap_text_to_width(nm, sample_pt, max_horizontal_strip_pt, weight="bold") for nm in sample_names_raw]
        max_wrapped_w = max(_measure_text_pt(nm, sample_pt, weight="bold")[0] for nm in wrapped)
        if max_wrapped_w <= max_horizontal_strip_pt:
            sample_texts_display = wrapped
            left_strip_pt = max_wrapped_w + label_pad_pt
        else:
            # Fall back to clean vertical 90-degree labels on the left
            rotate_sample_labels = True
            _, single_h = _measure_text_pt("Ag", sample_pt, weight="bold")
            left_strip_pt = single_h + label_pad_pt + 2.0

    # Compute column width (uniform across all columns)
    grid_x0_pt = margin_left_pt + left_strip_pt
    avail_grid_w_pt = fig_w_pt - grid_x0_pt - margin_right_pt
    col_w_pt = (avail_grid_w_pt - col_gap_pt * (n_cols - 1)) / n_cols
    if col_w_pt <= 10.0:
        raise ValueError(f"Figure width {width_cm} cm is too narrow for {n_cols} columns")

    # Prepare column headers and adjust font size inside [6.0, 8.0] pt to avoid overlap
    raw_headers = [ch.name for ch in ordered_channels] + (["Merge"] if has_merge else [])
    max_header_slot_pt = col_w_pt + col_gap_pt * 0.45
    chosen_header_pt = header_pt
    while chosen_header_pt > 6.0:
        max_hw = max(_measure_text_pt(h, chosen_header_pt, weight="bold")[0] for h in raw_headers)
        if max_hw <= max_header_slot_pt:
            break
        chosen_header_pt = round(max(6.0, chosen_header_pt - 0.5), 2)

    headers_display = [
        _wrap_text_to_width(h, chosen_header_pt, max_header_slot_pt, weight="bold")
        for h in raw_headers
    ]
    max_header_h_pt = max(_measure_text_pt(h, chosen_header_pt, weight="bold")[1] for h in headers_display)
    header_gap_pt = 3.5
    header_band_pt = max_header_h_pt + header_gap_pt

    # Compute per-row exact panel width & height preserving native aspect ratio W/H.
    # Cap extreme aspect ratios for 1-column figures so figure height stays reasonable.
    max_row_h_pt = min(col_w_pt * 2.5, (12.0 / 2.54) * 72.0) if n_cols == 1 else col_w_pt * 4.5
    row_dims_pt: list[tuple[float, float]] = []
    for s in samples:
        aspect_h_over_w = s.height_px / float(s.width_px)
        pw = col_w_pt
        ph = pw * aspect_h_over_w
        if ph > max_row_h_pt:
            ph = max_row_h_pt
            pw = ph / aspect_h_over_w
        # If sample labels are rotated 90 deg, ensure row height can accommodate label width
        if rotate_sample_labels:
            lw, _ = _measure_text_pt(s.name, sample_pt, weight="bold")
            if lw > ph and sample_pt > 6.0:
                sample_pt = 6.0
        row_dims_pt.append((pw, ph))

    total_rows_h_pt = sum(ph for _, ph in row_dims_pt) + row_gap_pt * (n_samples - 1)
    fig_h_pt = margin_top_pt + header_band_pt + total_rows_h_pt + margin_bottom_pt

    fig_w_in = fig_w_pt / 72.0
    fig_h_in = fig_h_pt / 72.0

    fig = plt.figure(figsize=(fig_w_in, fig_h_in), dpi=300, facecolor="#FFFFFF")

    # Compute top-to-bottom row y-coordinates (in matplotlib figure bottom-up pt)
    y_cursor_top_pt = fig_h_pt - margin_top_pt - header_band_pt
    header_baseline_y_pt = y_cursor_top_pt + header_gap_pt

    # Draw column headers (chlabel-<k> and chlabel-merge)
    for col_idx, hdr_text in enumerate(headers_display):
        col_center_x_pt = grid_x0_pt + col_idx * (col_w_pt + col_gap_pt) + col_w_pt / 2.0
        gid = f"chlabel-{col_idx + 1}" if col_idx < n_channels else "chlabel-merge"
        fig.text(
            col_center_x_pt / fig_w_pt,
            header_baseline_y_pt / fig_h_pt,
            hdr_text,
            fontsize=chosen_header_pt,
            fontweight="bold",
            color="#000000",
            ha="center",
            va="bottom",
            linespacing=1.15,
            gid=gid,
        )

    # Draw each sample row
    for row_idx, (s, (panel_w_pt, panel_h_pt)) in enumerate(zip(samples, row_dims_pt)):
        row_top_pt = y_cursor_top_pt
        row_bottom_pt = row_top_pt - panel_h_pt
        row_center_y_pt = row_bottom_pt + panel_h_pt / 2.0

        # Sample row label (name-<i>)
        if rotate_sample_labels:
            label_x_pt = margin_left_pt + (left_strip_pt - label_pad_pt) / 2.0
            fig.text(
                label_x_pt / fig_w_pt,
                row_center_y_pt / fig_h_pt,
                s.name,
                fontsize=sample_pt,
                fontweight="bold",
                color="#000000",
                ha="center",
                va="center",
                rotation=90,
                gid=f"name-{s.index}",
            )
        else:
            label_x_pt = grid_x0_pt - label_pad_pt
            fig.text(
                label_x_pt / fig_w_pt,
                row_center_y_pt / fig_h_pt,
                sample_texts_display[row_idx],
                fontsize=sample_pt,
                fontweight="bold",
                color="#000000",
                ha="right",
                va="center",
                linespacing=1.15,
                gid=f"name-{s.index}",
            )

        # Normalize all channels for this sample using the shared per-channel LUTs
        norm_channels: list[np.ndarray] = []
        last_ax = None

        for col_idx, ch in enumerate(ordered_channels):
            vmin, vmax = luts[ch.name]
            norm = apply_linear_lut(s.channels_by_name[ch.name], vmin, vmax)
            norm_channels.append(norm)
            rgb_u8 = make_grayscale_rgb_u8(norm)

            col_left_pt = grid_x0_pt + col_idx * (col_w_pt + col_gap_pt) + (col_w_pt - panel_w_pt) / 2.0
            ax = fig.add_axes(
                [
                    col_left_pt / fig_w_pt,
                    row_bottom_pt / fig_h_pt,
                    panel_w_pt / fig_w_pt,
                    panel_h_pt / fig_h_pt,
                ]
            )
            ax.imshow(
                rgb_u8,
                origin="upper",
                aspect="equal",
                interpolation="none",
                gid=f"img-{s.index}-{col_idx + 1}",
            )
            ax.set_xlim(-0.5, s.width_px - 0.5)
            ax.set_ylim(s.height_px - 0.5, -0.5)
            ax.axis("off")
            last_ax = ax

        # Merge column when >= 2 channels
        if has_merge:
            merge_u8 = make_merge_rgb_u8(norm_channels, ordered_channels)
            col_idx = n_channels
            col_left_pt = grid_x0_pt + col_idx * (col_w_pt + col_gap_pt) + (col_w_pt - panel_w_pt) / 2.0
            ax = fig.add_axes(
                [
                    col_left_pt / fig_w_pt,
                    row_bottom_pt / fig_h_pt,
                    panel_w_pt / fig_w_pt,
                    panel_h_pt / fig_h_pt,
                ]
            )
            ax.imshow(
                merge_u8,
                origin="upper",
                aspect="equal",
                interpolation="none",
                gid=f"merge-{s.index}",
            )
            ax.set_xlim(-0.5, s.width_px - 0.5)
            ax.set_ylim(s.height_px - 0.5, -0.5)
            ax.axis("off")
            last_ax = ax

        # Draw per-sample scale bar and label inside the rightmost panel of row i
        assert last_ax is not None
        target_frac = 0.25 if panel_w_pt < 55.0 else 0.20
        bar_um, bar_label = choose_scale_bar(s.width_px, s.pixel_size_um, target_frac=target_frac)
        bar_w_px = bar_um / s.pixel_size_um

        px_per_pt_x = s.width_px / panel_w_pt
        px_per_pt_y = s.height_px / panel_h_pt

        pad_right_pt = min(3.0, panel_w_pt * 0.05)
        pad_bottom_pt = min(3.0, panel_h_pt * 0.05)
        bar_h_pt = 1.6 if panel_h_pt >= 45.0 else 1.3
        bar_h_px = bar_h_pt * px_per_pt_y

        x1 = (s.width_px - 0.5) - pad_right_pt * px_per_pt_x
        x0 = x1 - bar_w_px
        y1 = (s.height_px - 0.5) - pad_bottom_pt * px_per_pt_y
        y0 = y1 - bar_h_px

        rect = Rectangle(
            (x0, y0),
            bar_w_px,
            bar_h_px,
            facecolor="#FFFFFF",
            edgecolor="none",
            linewidth=0.0,
            gid=f"scalebar-{s.index}",
            zorder=10,
        )
        last_ax.add_patch(rect)

        # Position scale bar label strictly inside the panel above the bar
        sl_font_pt = scale_pt if panel_w_pt >= 55.0 else 6.0
        est_label_w_pt, _ = _measure_text_pt(bar_label, sl_font_pt, weight="normal")
        bar_w_pt = bar_w_px / px_per_pt_x
        label_gap_pt = 1.5
        y_label = y0 - label_gap_pt * px_per_pt_y

        bar_center_x_px = x0 + bar_w_px / 2.0
        half_lbl_px = (est_label_w_pt / 2.0) * px_per_pt_x
        safe_edge_px = 1.5 * px_per_pt_x

        if (
            bar_w_pt >= est_label_w_pt * 0.85
            and (bar_center_x_px + half_lbl_px) <= (s.width_px - 0.5 - safe_edge_px)
            and (bar_center_x_px - half_lbl_px) >= (-0.5 + safe_edge_px)
        ):
            x_label = bar_center_x_px
            ha_label = "center"
        else:
            x_label = x1
            ha_label = "right"

        last_ax.text(
            x_label,
            y_label,
            bar_label,
            fontsize=sl_font_pt,
            fontweight="normal",
            color="#FFFFFF",
            ha=ha_label,
            va="bottom",
            gid=f"scalelabel-{s.index}",
            zorder=11,
        )

        y_cursor_top_pt = row_bottom_pt - row_gap_pt

    os.makedirs(output_dir, exist_ok=True)
    # Save WITHOUT bbox_inches='tight' so exact finished width_cm and font pt are preserved
    fig.savefig(os.path.join(output_dir, "figure.svg"), format="svg", dpi=300, facecolor="#FFFFFF")
    fig.savefig(os.path.join(output_dir, "figure.pdf"), format="pdf", dpi=300, facecolor="#FFFFFF")
    fig.savefig(os.path.join(output_dir, "figure.png"), format="png", dpi=300, facecolor="#FFFFFF")
    plt.close(fig)


def write_figure_info(
    samples: list[SampleData],
    ordered_channels: list[ChannelMeta],
    luts: dict[str, tuple[int, int]],
    output_dir: str,
) -> dict[str, Any]:
    """Write figure_info.json matching exact rendered samples, columns, and raw LUT ranges."""
    info = {
        "samples": [
            {
                "name": s.name,
                "pixel_size_um": s.pixel_size_um,
                "bit_depth": s.bit_depth,
                "channels": [
                    {
                        "name": ch.name,
                        "display_min": luts[ch.name][0],
                        "display_max": luts[ch.name][1],
                    }
                    for ch in ordered_channels
                ],
            }
            for s in samples
        ]
    }
    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, "figure_info.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return info


def build_figure(input_dir: str, output_dir: str) -> dict[str, Any]:
    """End-to-end entry point: load figure.json + TIFFs, compute LUTs, render & write JSON."""
    fig_json_path = os.path.join(input_dir, "figure.json")
    if not os.path.isfile(fig_json_path):
        raise FileNotFoundError(f"figure.json not found in {input_dir}")

    with open(fig_json_path, "r", encoding="utf-8-sig") as f:
        spec = json.load(f)

    width_cm = float(_get_ci(spec, "width_cm"))
    sample_specs = _get_ci(spec, "samples")
    if not isinstance(sample_specs, list) or not sample_specs:
        raise ValueError("figure.json must contain a non-empty 'samples' list")

    samples = [
        load_sample(input_dir, idx + 1, s_spec)
        for idx, s_spec in enumerate(sample_specs)
    ]
    ordered_channels = unify_and_sort_channels(samples)
    luts = compute_channel_luts(samples, ordered_channels)
    render_figure(samples, ordered_channels, luts, width_cm, output_dir)
    return write_figure_info(samples, ordered_channels, luts, output_dir)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        sys.stderr.write("Usage: python make_figure.py <input_dir> <output_dir>\n")
        return 2
    input_dir, output_dir = args[0], args[1]
    build_figure(input_dir, output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
