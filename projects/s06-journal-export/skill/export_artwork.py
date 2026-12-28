#!/usr/bin/env python3
"""Journal-compliant scientific artwork exporter and independent preflight verifier.

CLI usage:
    python export_artwork.py <requirements.json> <plot_script.py> <output_dir>

Outputs inside <output_dir>:
    1. <file_name> (from requirements.json): TIFF, PDF, or EPS artwork
    2. preflight.json: independent measurements read back directly from the exported file

Runtime dependencies: Python stdlib + matplotlib, numpy, Pillow, PyMuPDF (pymupdf/fitz), pypdf.
"""

from __future__ import annotations

import base64
import contextlib
import importlib.util
import inspect
import json
import math
import os
import re
import sys
import textwrap
import warnings
import zlib
from pathlib import Path
from typing import Any

# Force non-interactive Agg backend before any user script imports pyplot.
import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.axes
import matplotlib.axis
import matplotlib.collections
import matplotlib.colors as mcolors
import matplotlib.figure
import matplotlib.image
import matplotlib.legend
import matplotlib.lines
import matplotlib.patches
import matplotlib.pyplot as plt
import matplotlib.spines
import matplotlib.text
import numpy as np
from matplotlib.backends.backend_pdf import RendererPdf
from matplotlib.backends.backend_ps import RendererPS
from matplotlib.path import Path as MplPath
from matplotlib.textpath import TextToPath
from matplotlib.transforms import Affine2D
from PIL import Image

try:
    from pypdf import PdfReader
    from pypdf.generic import ContentStream, DictionaryObject, IndirectObject
    _HAS_PYPDF = True
except ImportError:  # pragma: no cover
    PdfReader = None  # type: ignore[assignment]
    ContentStream = None  # type: ignore[assignment]
    DictionaryObject = None  # type: ignore[assignment]
    IndirectObject = None  # type: ignore[assignment]
    _HAS_PYPDF = False

try:
    import pymupdf  # PyMuPDF >= 1.24
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore[no-redef]

MM_PER_INCH = 25.4
PT_PER_INCH = 72.0
BYTES_PER_MB = 1024 * 1024

_TEXT2PATH = TextToPath()
_T2P_PARAMS = set(inspect.signature(_TEXT2PATH.get_text_path).parameters)


# ---------------------------------------------------------------------------
# Color & transparency helpers
# ---------------------------------------------------------------------------

def _is_none_color(color: Any) -> bool:
    if color is None:
        return True
    if isinstance(color, str):
        return color.strip().lower() in ("none", "")
    if isinstance(color, (tuple, list, np.ndarray)):
        arr = np.asarray(color)
        if arr.size == 0:
            return True
        if arr.ndim == 1 and arr.size == 4 and float(arr[3]) <= 0.0:
            return True
    return False


def _composite_rgba_on_white(
    color: Any,
    artist_alpha: float | None = None,
) -> tuple[float, float, float, float] | str:
    """Composite a single color (with optional artist-level alpha) onto solid white.

    Returns 'none' when the effective alpha is 0 (invisible stroke/fill),
    otherwise an opaque (r, g, b, 1.0) tuple matching white-background rendering.
    """
    if _is_none_color(color):
        return "none"
    try:
        r, g, b, a = mcolors.to_rgba(color)
    except (ValueError, TypeError):
        return color

    if a <= 0.0:
        return "none"

    if artist_alpha is not None:
        eff_a = float(artist_alpha)
        if eff_a <= 0.0:
            return "none"
    else:
        eff_a = float(a)

    if eff_a >= 1.0 - 1e-7:
        return (float(r), float(g), float(b), 1.0)

    eff_a = max(0.0, min(1.0, eff_a))
    return (
        float(r * eff_a + (1.0 - eff_a)),
        float(g * eff_a + (1.0 - eff_a)),
        float(b * eff_a + (1.0 - eff_a)),
        1.0,
    )


def _composite_rgba_array_on_white(
    rgba_arr: np.ndarray,
    artist_alpha: float | np.ndarray | None = None,
) -> np.ndarray:
    """Composite an (N, 4) RGBA array onto white, preserving alpha==0 entries as alpha==0."""
    arr = np.asarray(rgba_arr, dtype=float).copy()
    if arr.size == 0:
        return arr
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.shape[1] == 3:
        ones = np.ones((arr.shape[0], 1), dtype=float)
        arr = np.hstack([arr, ones])

    orig_alpha = arr[:, 3].copy()
    visible = orig_alpha > 0.0

    if artist_alpha is not None:
        aa = np.asarray(artist_alpha, dtype=float)
        if aa.ndim == 0:
            eff_a = np.where(visible, float(aa), 0.0)
        else:
            aa_flat = np.broadcast_to(aa.ravel(), (arr.shape[0],))
            eff_a = np.where(visible, aa_flat, 0.0)
    else:
        eff_a = orig_alpha

    eff_a = np.clip(eff_a, 0.0, 1.0)
    still_vis = eff_a > 0.0
    for c in range(3):
        arr[still_vis, c] = arr[still_vis, c] * eff_a[still_vis] + (1.0 - eff_a[still_vis])
    arr[still_vis, 3] = 1.0
    arr[~still_vis, :] = 0.0
    return arr


def _make_opaque_colormap(
    cmap: mcolors.Colormap,
    artist_alpha: float | None = None,
) -> mcolors.ListedColormap:
    """Build an opaque ListedColormap composited onto white, including bad/under/over."""
    n = max(256, min(getattr(cmap, "N", 256), 1024))
    lut = cmap(np.linspace(0.0, 1.0, n))
    lut = _composite_rgba_array_on_white(lut, artist_alpha)
    zero_mask = lut[:, 3] <= 0.0
    if np.any(zero_mask):
        lut[zero_mask] = [1.0, 1.0, 1.0, 1.0]

    new_cmap = mcolors.ListedColormap(lut, name=f"{cmap.name}_opaque")

    extremes: dict[str, tuple[float, float, float, float]] = {}
    for name, getter in (
        ("bad", cmap.get_bad),
        ("under", cmap.get_under),
        ("over", cmap.get_over),
    ):
        col = getter()
        comp = _composite_rgba_on_white(col, artist_alpha)
        extremes[name] = (1.0, 1.0, 1.0, 1.0) if comp == "none" else comp  # type: ignore[assignment]
    return new_cmap.with_extremes(**extremes)


def _composite_uint8_rgba_on_white(rgba: np.ndarray) -> np.ndarray:
    """Composite an (H, W, 4) uint8 RGBA image onto solid white, returning (H, W, 3) uint8."""
    arr = np.asarray(rgba)
    if arr.ndim == 2:
        return np.stack([arr, arr, arr], axis=-1).astype(np.uint8)
    if arr.shape[2] == 3:
        return arr.astype(np.uint8)
    rgb = arr[:, :, :3].astype(np.float32)
    alpha = arr[:, :, 3:4].astype(np.float32) / 255.0
    out = rgb * alpha + 255.0 * (1.0 - alpha)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Layer 1: Figure layout, legend reflow, transparency flattening & line width
# ---------------------------------------------------------------------------

def _collect_all_texts(fig: matplotlib.figure.Figure) -> list[matplotlib.text.Text]:
    texts: list[matplotlib.text.Text] = []
    seen: set[int] = set()
    for t in fig.findobj(matplotlib.text.Text):
        if id(t) not in seen:
            seen.add(id(t))
            texts.append(t)
    return texts


def _scale_figure_typography(fig: matplotlib.figure.Figure, factor: float, min_pt: float = 5.5) -> None:
    if factor >= 0.99:
        return
    for t in _collect_all_texts(fig):
        try:
            sz = float(t.get_fontsize())
        except Exception:
            continue
        if sz > min_pt:
            t.set_fontsize(max(min_pt, sz * factor))

    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            if hasattr(axis, "labelpad") and axis.labelpad is not None:
                axis.labelpad = max(1.5, float(axis.labelpad) * max(0.65, factor))
            for kw_name in ("_major_tick_kw", "_minor_tick_kw"):
                kw = getattr(axis, kw_name, None)
                if isinstance(kw, dict):
                    if "labelsize" in kw and isinstance(kw["labelsize"], (int, float)):
                        kw["labelsize"] = max(min_pt, float(kw["labelsize"]) * factor)
                    if "pad" in kw and isinstance(kw["pad"], (int, float)):
                        kw["pad"] = max(1.5, float(kw["pad"]) * max(0.65, factor))

        for leg in [ax.get_legend(), *fig.legends]:
            if leg is None:
                continue
            for attr, floor in (
                ("borderpad", 0.25),
                ("labelspacing", 0.25),
                ("handlelength", 1.1),
                ("handletextpad", 0.35),
                ("columnspacing", 0.65),
            ):
                val = getattr(leg, attr, None)
                if isinstance(val, (int, float)):
                    setattr(leg, attr, max(floor, float(val) * max(0.7, factor)))


def _rebuild_legend_with_ncols(
    parent: matplotlib.axes.Axes | matplotlib.figure.Figure,
    leg: matplotlib.legend.Legend,
    new_ncols: int,
) -> matplotlib.legend.Legend | None:
    """Recreate an axes/figure legend with fewer columns, preserving handles, labels, and styling."""
    handles = list(getattr(leg, "legend_handles", None) or getattr(leg, "legendHandles", None) or [])
    labels = [t.get_text() for t in leg.get_texts()]
    if not handles or len(handles) != len(labels):
        return None

    frame = leg.get_frame()
    frameon = leg.get_frame_on()
    fontsize = leg.get_texts()[0].get_fontsize() if leg.get_texts() else None
    title_txt = leg.get_title().get_text() if leg.get_title() else ""
    title_fs = leg.get_title().get_fontsize() if leg.get_title() else None

    loc = getattr(leg, "_loc", "best")
    bbox = getattr(leg, "_bbox_to_anchor", None)
    bbox_transform = getattr(leg, "_bbox_transform", None)

    kwargs: dict[str, Any] = {
        "loc": loc,
        "ncols": max(1, int(new_ncols)),
        "frameon": frameon,
        "fontsize": fontsize,
        "borderpad": getattr(leg, "borderpad", 0.4),
        "labelspacing": getattr(leg, "labelspacing", 0.4),
        "handlelength": getattr(leg, "handlelength", 1.4),
        "handletextpad": getattr(leg, "handletextpad", 0.5),
        "columnspacing": getattr(leg, "columnspacing", 0.8),
        "borderaxespad": getattr(leg, "borderaxespad", 0.4),
        "markerscale": getattr(leg, "markerscale", 1.0),
    }
    if title_txt:
        kwargs["title"] = title_txt
        if title_fs is not None:
            kwargs["title_fontsize"] = title_fs
    if bbox is not None:
        if hasattr(bbox, "_bbox") and hasattr(bbox, "_transform"):
            # Unwrap TransformedBbox so Legend.__init__ never double-transforms display coordinates
            kwargs["bbox_to_anchor"] = bbox._bbox.frozen()
            kwargs["bbox_transform"] = bbox._transform
        else:
            kwargs["bbox_to_anchor"] = bbox
            if bbox_transform is not None:
                kwargs["bbox_transform"] = bbox_transform

    fc = frame.get_facecolor() if frame is not None else None
    ec = frame.get_edgecolor() if frame is not None else None
    lw = frame.get_linewidth() if frame is not None else None
    fa = frame.get_alpha() if frame is not None else None
    leg_alpha = leg.get_alpha()

    try:
        if isinstance(parent, matplotlib.figure.Figure):
            leg.remove()
            new_leg = parent.legend(handles, labels, **kwargs)
        else:
            new_leg = parent.legend(handles, labels, **kwargs)
        nf = new_leg.get_frame()
        if nf is not None:
            if fc is not None:
                nf.set_facecolor(fc)
            if ec is not None:
                nf.set_edgecolor(ec)
            if lw is not None:
                nf.set_linewidth(lw)
            if fa is not None:
                nf.set_alpha(fa)
        if leg_alpha is not None:
            new_leg.set_alpha(leg_alpha)
        return new_leg
    except Exception:
        return None


def _reflow_overflowing_legends_and_texts(
    fig: matplotlib.figure.Figure,
    target_w_in: float,
    target_h_in: float,
    pad_in: float,
) -> bool:
    """Fix legends (by reducing ncols / tightening spacing) and oversized titles/labels
    whose individual extent exceeds the figure width/height.
    """
    changed = False
    max_w_in = max(0.5, target_w_in - 2.0 * pad_in)
    max_h_in = max(0.5, target_h_in - 2.0 * pad_in)

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    dpi = float(fig.dpi)

    # 1. Reflow overflowing legends (multi-column -> fewer columns)
    legend_pairs: list[tuple[matplotlib.axes.Axes | matplotlib.figure.Figure, matplotlib.legend.Legend]] = []
    for ax in fig.axes:
        lg = ax.get_legend()
        if lg is not None and lg.get_visible():
            legend_pairs.append((ax, lg))
    for lg in list(fig.legends):
        if lg.get_visible():
            legend_pairs.append((fig, lg))

    for parent, leg in legend_pairs:
        for _ in range(4):
            try:
                bb = leg.get_window_extent(renderer=renderer)
            except Exception:
                break
            lw_in = bb.width / dpi
            if lw_in <= max_w_in:
                break
            cur_ncols = int(getattr(leg, "_ncols", 1) or 1)
            if cur_ncols > 1:
                ratio = max_w_in / max(lw_in, 1e-6)
                new_ncols = max(1, min(cur_ncols - 1, int(math.floor(cur_ncols * ratio))))
                rebuilt = _rebuild_legend_with_ncols(parent, leg, new_ncols)
                if rebuilt is not None:
                    leg = rebuilt
                    changed = True
                    fig.canvas.draw()
                    renderer = fig.canvas.get_renderer()
                    continue
            # Single column (or rebuild unavailable): tighten legend font & horizontal padding
            shrunk = False
            for t in list(leg.get_texts()) + ([leg.get_title()] if leg.get_title() else []):
                sz = float(t.get_fontsize())
                if sz > 5.0:
                    t.set_fontsize(max(5.0, sz * 0.85))
                    shrunk = True
            for attr, floor in (("handlelength", 0.9), ("columnspacing", 0.5), ("handletextpad", 0.3)):
                val = getattr(leg, attr, None)
                if isinstance(val, (int, float)) and float(val) > floor:
                    setattr(leg, attr, max(floor, float(val) * 0.8))
                    shrunk = True
            if not shrunk:
                break
            changed = True
            fig.canvas.draw()
            renderer = fig.canvas.get_renderer()

        # If an external axes legend still sticks out past the left/right figure edges, nudge its x-anchor inward
        if isinstance(parent, matplotlib.axes.Axes):
            bta = getattr(leg, "_bbox_to_anchor", None)
            inner_bb = getattr(bta, "_bbox", None)
            if inner_bb is not None and hasattr(inner_bb, "x0"):
                try:
                    lbb = leg.get_window_extent(renderer=renderer)
                    abb = parent.get_window_extent(renderer=renderer)
                    if abb.width > 5.0 and lbb.width / dpi <= max_w_in + 0.02:
                        dx_px = 0.0
                        if lbb.x0 < pad_in * dpi:
                            dx_px = pad_in * dpi - lbb.x0
                        elif lbb.x1 > (target_w_in - pad_in) * dpi:
                            dx_px = (target_w_in - pad_in) * dpi - lbb.x1
                        if abs(dx_px) > 1.5:
                            dx_ax = dx_px / abb.width
                            arr = inner_bb.get_points().copy()
                            arr[:, 0] += dx_ax
                            inner_bb.set_points(arr)
                            changed = True
                            fig.canvas.draw()
                            renderer = fig.canvas.get_renderer()
                except Exception:
                    pass

    # 2. Shrink or wrap individual titles/labels wider than the entire figure (or taller than height)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    candidate_texts: list[matplotlib.text.Text] = list(fig.texts)
    for ax in fig.axes:
        candidate_texts.extend([ax.title, ax._left_title, ax._right_title, ax.xaxis.label, ax.yaxis.label])

    for txt in candidate_texts:
        if txt is None or not txt.get_visible():
            continue
        raw = txt.get_text()
        if not raw or not raw.strip():
            continue
        try:
            bb = txt.get_window_extent(renderer=renderer)
        except Exception:
            continue
        tw_in = bb.width / dpi
        th_in = bb.height / dpi
        rot = abs(float(txt.get_rotation())) % 180.0
        is_vertical = 45.0 < rot < 135.0

        if not is_vertical and tw_in > max_w_in:
            ratio = (max_w_in / tw_in) * 0.95
            cur_sz = float(txt.get_fontsize())
            new_sz = max(5.5, cur_sz * ratio)
            txt.set_fontsize(new_sz)
            changed = True
            # If still wider than figure at 5.5pt and contains spaces (and no multiline), wrap cleanly
            if new_sz <= 5.6 and " " in raw and "\n" not in raw and "$" not in raw:
                wrap_cols = max(18, int(len(raw) * (max_w_in / tw_in) * 0.92))
                txt.set_text("\n".join(textwrap.wrap(raw, width=wrap_cols)))
        elif is_vertical and th_in > max_h_in:
            ratio = (max_h_in / th_in) * 0.95
            cur_sz = float(txt.get_fontsize())
            txt.set_fontsize(max(5.5, cur_sz * ratio))
            changed = True

    return changed


def _measure_tight_bbox_in(fig: matplotlib.figure.Figure):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    return fig.get_tightbbox(renderer)


def _nudge_figure_texts_inside(
    fig: matplotlib.figure.Figure,
    target_w_in: float,
    target_h_in: float,
    pad_in: float,
) -> bool:
    """Nudge fig-level texts (such as suptitle) inward if they protrude beyond figure edges."""
    changed = False
    renderer = fig.canvas.get_renderer()
    dpi = float(fig.dpi)
    for txt in list(fig.texts):
        if not txt.get_visible() or not txt.get_text():
            continue
        try:
            bb = txt.get_window_extent(renderer=renderer)
        except Exception:
            continue
        x0, y0, x1, y1 = bb.x0 / dpi, bb.y0 / dpi, bb.x1 / dpi, bb.y1 / dpi
        tx, ty = txt.get_position()
        dx = 0.0
        dy = 0.0
        if x0 < pad_in:
            dx += (pad_in - x0) / target_w_in
        elif x1 > target_w_in - pad_in:
            dx -= (x1 - (target_w_in - pad_in)) / target_w_in
        if y0 < pad_in:
            dy += (pad_in - y0) / target_h_in
        elif y1 > target_h_in - pad_in:
            dy -= (y1 - (target_h_in - pad_in)) / target_h_in
        if abs(dx) > 1e-4 or abs(dy) > 1e-4:
            txt.set_position((max(0.01, min(0.99, tx + dx)), max(0.01, min(0.99, ty + dy))))
            changed = True
    return changed


def _all_axes_gridspec_compatible(fig: matplotlib.figure.Figure) -> bool:
    for ax in fig.axes:
        if not ax.get_visible():
            continue
        if not hasattr(ax, "get_subplotspec") or ax.get_subplotspec() is None:
            return False
    return True


def fit_figure_to_target(
    fig: matplotlib.figure.Figure,
    width_mm: float,
    max_height_mm: float | None,
    fmt: str,
    dpi_for_pixel_floor: int | None = None,
) -> None:
    """Resize figure to exact target width_mm & aspect-preserving height <= max_height_mm,
    reflow overflowing legends/titles, and guarantee zero clipping inside canvas.
    """
    orig_w_in, orig_h_in = fig.get_size_inches()
    orig_w_in = max(float(orig_w_in), 0.1)
    orig_h_in = max(float(orig_h_in), 0.1)

    target_w_in = float(width_mm) / MM_PER_INCH
    target_h_in = orig_h_in * (target_w_in / orig_w_in)

    max_h_in: float | None = None
    if max_height_mm is not None:
        max_h_in = float(max_height_mm) / MM_PER_INCH
        if fmt in ("PDF", "EPS"):
            # Floor to whole points so even integer EPS %%BoundingBox is <= max_height_mm
            max_h_in = math.floor(max_h_in * PT_PER_INCH) / PT_PER_INCH
        if target_h_in > max_h_in:
            target_h_in = max_h_in

    if dpi_for_pixel_floor is not None:
        # Align canvas inches to nearest whole pixel for Agg (which truncates int(in * dpi))
        px_w = max(1, int(round(target_w_in * dpi_for_pixel_floor)))
        target_w_in = (px_w + 1e-4) / float(dpi_for_pixel_floor)
        px_h = max(1, int(round(target_h_in * dpi_for_pixel_floor)))
        if max_height_mm is not None:
            max_px_h = max(1, math.floor((float(max_height_mm) / MM_PER_INCH) * dpi_for_pixel_floor))
            px_h = min(px_h, max_px_h)
            max_h_in = (max_px_h + 1e-4) / float(dpi_for_pixel_floor)
        target_h_in = (px_h + 1e-4) / float(dpi_for_pixel_floor)

    scale = min(target_w_in / orig_w_in, target_h_in / orig_h_in)

    with matplotlib.rc_context({"figure.autolayout": False, "figure.constrained_layout.use": False}):
        # Initial draw so tick labels & dynamic elements exist before typography scaling
        fig.canvas.draw()
        if scale < 0.95:
            font_factor = max(0.62, min(1.0, scale ** 0.55))
            _scale_figure_typography(fig, font_factor, min_pt=6.0)

        fig.set_size_inches(target_w_in, target_h_in, forward=True)

        pad_in = min(0.035, 0.012 * min(target_w_in, target_h_in))
        _reflow_overflowing_legends_and_texts(fig, target_w_in, target_h_in, pad_in)

        # First layout attempt: constrained layout (if active) or tight_layout (if gridspec-compatible)
        engine = fig.get_layout_engine()
        is_constrained = engine is not None and "constrained" in type(engine).__name__.lower()

        if not is_constrained and fig.axes and _all_axes_gridspec_compatible(fig):
            saved_positions = [ax.get_position(original=True).frozen() for ax in fig.axes]
            has_top_figtext = any(
                t.get_visible() and t.get_text().strip() and t.get_position()[1] > 0.85
                for t in fig.texts
            )
            rect = [0.0, 0.0, 1.0, 0.93] if has_top_figtext else [0.0, 0.0, 1.0, 1.0]
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    fig.tight_layout(pad=0.35, rect=rect)
                fig.canvas.draw()
                collapsed = any(
                    ax.get_position().width < 0.05 or ax.get_position().height < 0.05
                    for ax in fig.axes
                    if ax.get_visible()
                )
                if collapsed:
                    for ax, pos in zip(fig.axes, saved_positions):
                        ax.set_position(pos)
            except Exception:
                for ax, pos in zip(fig.axes, saved_positions):
                    ax.set_position(pos)

        # Iterative tight-bbox containment loop: guarantees zero clipping inside exact canvas
        max_expanded_h = (
            min(max_h_in, target_h_in * 1.85) if max_h_in is not None else target_h_in * 1.85
        )

        best_over = float("inf")
        best_state: tuple[float, list[Any]] | None = None

        for iteration in range(14):
            tb = _measure_tight_bbox_in(fig)
            if tb is None:
                break

            over_l = max(0.0, pad_in - tb.x0)
            over_r = max(0.0, tb.x1 - (target_w_in - pad_in))
            over_b = max(0.0, pad_in - tb.y0)
            over_t = max(0.0, tb.y1 - (target_h_in - pad_in))
            tot_over = over_l + over_r + over_b + over_t

            vis_axes_now = [ax for ax in fig.axes if ax.get_visible()]
            if tot_over < best_over and all(
                0.0 <= ax.get_position(original=False).x0
                and ax.get_position(original=False).x1 <= 1.0
                and 0.0 <= ax.get_position(original=False).y0
                and ax.get_position(original=False).y1 <= 1.0
                for ax in vis_axes_now
            ):
                best_over = tot_over
                best_state = (target_h_in, [ax.get_position(original=False).frozen() for ax in vis_axes_now])

            if max(over_l, over_r, over_b, over_t) <= 0.002:
                break

            # Re-check overflowing legends/titles in case axis redraw changed widths
            if iteration in (0, 3, 6):
                if _reflow_overflowing_legends_and_texts(fig, target_w_in, target_h_in, pad_in):
                    continue

            _nudge_figure_texts_inside(fig, target_w_in, target_h_in, pad_in)

            if not fig.axes:
                break

            try:
                fig.set_layout_engine("none")
            except Exception:
                pass

            vis_axes = [ax for ax in fig.axes if ax.get_visible()]
            if not vis_axes:
                break

            boxes = [ax.get_position(original=False) for ax in vis_axes]
            ax_x0 = min(b.x0 for b in boxes) * target_w_in
            ax_x1 = max(b.x1 for b in boxes) * target_w_in
            ax_y0 = min(b.y0 for b in boxes) * target_h_in
            ax_y1 = max(b.y1 for b in boxes) * target_h_in

            cur_w = max(ax_x1 - ax_x0, 1e-3)
            cur_h = max(ax_y1 - ax_y0, 1e-3)

            damp = 0.95 if iteration < 5 else 0.80
            new_x0 = ax_x0 + over_l * damp
            new_x1 = ax_x1 - over_r * damp
            new_y0 = ax_y0 + over_b * damp
            new_y1 = ax_y1 - over_t * damp

            # If vertical decorations (e.g., wrapped bottom legend) would squash axes,
            # gently expand height within max_height_mm while keeping width_mm exact.
            if (new_y1 - new_y0) < 0.42 * target_h_in and target_h_in < max_expanded_h - 0.02:
                extra = min(max_expanded_h - target_h_in, (over_b + over_t) * 1.15)
                if extra > 0.01:
                    new_target_h = target_h_in + extra
                    if dpi_for_pixel_floor is not None:
                        px_h = int(round(new_target_h * dpi_for_pixel_floor))
                        if max_height_mm is not None:
                            px_h = min(px_h, math.floor((float(max_height_mm) / MM_PER_INCH) * dpi_for_pixel_floor))
                        new_target_h = (px_h + 1e-4) / float(dpi_for_pixel_floor)
                    elif fmt in ("PDF", "EPS") and max_h_in is not None:
                        new_target_h = min(max_h_in, new_target_h)
                    target_h_in = new_target_h
                    fig.set_size_inches(target_w_in, target_h_in, forward=True)
                    continue

            need_font_shrink = (
                (new_x1 - new_x0) < 0.35 * target_w_in
                or (new_y1 - new_y0) < 0.35 * target_h_in
                or (tb.width > target_w_in - 2 * pad_in and iteration >= 3)
                or (tb.height > target_h_in - 2 * pad_in and iteration >= 3)
            )
            if need_font_shrink:
                _scale_figure_typography(fig, 0.88, min_pt=4.5)

            # Strictly bound the target axes union box inside [pad_in, target - pad_in]
            # so axes can NEVER invert or drift outside the figure canvas.
            min_w = 0.30 * target_w_in
            min_h = 0.30 * target_h_in
            avail_x0, avail_x1 = pad_in, target_w_in - pad_in
            avail_y0, avail_y1 = pad_in, target_h_in - pad_in

            new_x0 = max(avail_x0, min(new_x0, avail_x1 - min_w))
            new_x1 = min(avail_x1, max(new_x1, avail_x0 + min_w))
            if new_x1 - new_x0 < min_w:
                mid = max(avail_x0 + 0.5 * min_w, min(avail_x1 - 0.5 * min_w, 0.5 * (new_x0 + new_x1)))
                new_x0, new_x1 = mid - 0.5 * min_w, mid + 0.5 * min_w

            new_y0 = max(avail_y0, min(new_y0, avail_y1 - min_h))
            new_y1 = min(avail_y1, max(new_y1, avail_y0 + min_h))
            if new_y1 - new_y0 < min_h:
                mid = max(avail_y0 + 0.5 * min_h, min(avail_y1 - 0.5 * min_h, 0.5 * (new_y0 + new_y1)))
                new_y0, new_y1 = mid - 0.5 * min_h, mid + 0.5 * min_h

            new_w = max(new_x1 - new_x0, min_w)
            new_h = max(new_y1 - new_y0, min_h)
            sx = new_w / cur_w
            sy = new_h / cur_h

            for ax, b in zip(vis_axes, boxes):
                if ax.get_axes_locator() is not None:
                    try:
                        ax.set_axes_locator(None)
                    except Exception:
                        pass
                bx0_in = b.x0 * target_w_in
                by0_in = b.y0 * target_h_in
                bw_in = b.width * target_w_in
                bh_in = b.height * target_h_in

                nx0 = (new_x0 + (bx0_in - ax_x0) * sx) / target_w_in
                ny0 = (new_y0 + (by0_in - ax_y0) * sy) / target_h_in
                nw = (bw_in * sx) / target_w_in
                nh = (bh_in * sy) / target_h_in
                nx0 = max(0.01, min(nx0, 0.98))
                ny0 = max(0.01, min(ny0, 0.98))
                nw = max(0.01, min(nw, 0.99 - nx0))
                nh = max(0.01, min(nh, 0.99 - ny0))
                ax.set_position([nx0, ny0, nw, nh])

        # Restore best in-bounds layout if the final step had larger overflow
        tb_end = _measure_tight_bbox_in(fig)
        if tb_end is not None and best_state is not None:
            end_over = (
                max(0.0, pad_in - tb_end.x0)
                + max(0.0, tb_end.x1 - (target_w_in - pad_in))
                + max(0.0, pad_in - tb_end.y0)
                + max(0.0, tb_end.y1 - (target_h_in - pad_in))
            )
            if end_over > best_over + 1e-3:
                best_h, best_boxes = best_state
                fig.set_size_inches(target_w_in, best_h, forward=True)
                vis_axes_end = [ax for ax in fig.axes if ax.get_visible()]
                if len(vis_axes_end) == len(best_boxes):
                    for ax, bb_saved in zip(vis_axes_end, best_boxes):
                        ax.set_position(bb_saved)

        # Freeze final layout so savefig never re-runs constrained/tight layout and undoes positioning
        try:
            fig.set_layout_engine("none")
        except Exception:
            pass


def _flatten_patch(patch: matplotlib.patches.Patch) -> None:
    alpha = patch.get_alpha()
    fc = patch.get_facecolor()
    ec = patch.get_edgecolor()
    filled = patch.get_fill()

    if filled and not _is_none_color(fc):
        new_fc = _composite_rgba_on_white(fc, alpha)
    else:
        new_fc = "none"

    lw = patch.get_linewidth()
    if lw > 0 and not _is_none_color(ec):
        new_ec = _composite_rgba_on_white(ec, alpha)
    else:
        new_ec = "none"

    patch.set_alpha(None)
    if new_fc == "none":
        patch.set_facecolor("none")
    else:
        patch.set_facecolor(new_fc)

    if new_ec == "none":
        patch.set_edgecolor("none")
        patch.set_linewidth(0.0)
    else:
        patch.set_edgecolor(new_ec)


def flatten_figure_transparency(fig: matplotlib.figure.Figure) -> None:
    """Flatten all semi-transparent vector/image artists onto white while preserving 'none'."""
    fig.patch.set_alpha(None)
    fig_fc = _composite_rgba_on_white(fig.patch.get_facecolor())
    fig.patch.set_facecolor((1.0, 1.0, 1.0, 1.0) if fig_fc == "none" else fig_fc)
    fig.patch.set_edgecolor("none")
    fig.patch.set_linewidth(0.0)

    ax_patches = {id(ax.patch): ax for ax in fig.axes}

    for artist in fig.findobj():
        if artist is fig.patch:
            continue

        if id(artist) in ax_patches:
            fc = artist.get_facecolor()
            ec = artist.get_edgecolor()
            a = artist.get_alpha()
            if _is_none_color(fc) or (a is not None and float(a) <= 0.0):
                artist.set_facecolor("none")
                if _is_none_color(ec) or artist.get_linewidth() <= 0:
                    artist.set_visible(False)
                else:
                    artist.set_edgecolor(_composite_rgba_on_white(ec, a))
                artist.set_alpha(None)
            else:
                _flatten_patch(artist)
            continue

        if isinstance(artist, matplotlib.lines.Line2D):
            a = artist.get_alpha()
            for getter, setter in (
                (artist.get_color, artist.set_color),
                (artist.get_markerfacecolor, artist.set_markerfacecolor),
                (artist.get_markeredgecolor, artist.set_markeredgecolor),
                (artist.get_markerfacecoloralt, artist.set_markerfacecoloralt),
            ):
                col = getter()
                if not _is_none_color(col):
                    setter(_composite_rgba_on_white(col, a))
            artist.set_alpha(None)

        elif isinstance(artist, matplotlib.patches.Patch):
            _flatten_patch(artist)

        elif isinstance(artist, matplotlib.collections.Collection):
            a = artist.get_alpha()
            has_array = artist.get_array() is not None
            if has_array and getattr(artist, "cmap", None) is not None:
                if a is None or isinstance(a, (int, float)):
                    alpha_scalar = float(a) if a is not None else None
                    artist.set_cmap(_make_opaque_colormap(artist.cmap, alpha_scalar))
                    artist.set_alpha(None)
                    try:
                        artist.changed()
                        artist.update_scalarmappable()
                    except Exception:
                        pass
                    # Flatten explicit non-mapped edgecolors once without double-applying alpha to facecolors
                    if not isinstance(artist, matplotlib.collections.LineCollection):
                        ecs = artist.get_edgecolors()
                        if len(ecs):
                            flat_ecs = _composite_rgba_array_on_white(ecs, alpha_scalar)
                            artist.set_edgecolors(flat_ecs)
                            if np.all(flat_ecs[:, 3] <= 0.0):
                                artist.set_linewidths(0.0)
                    continue
                else:
                    # Per-element alpha array with ScalarMappable: materialize RGBA & flatten once
                    artist.update_scalarmappable()
                    fcs = _composite_rgba_array_on_white(artist.get_facecolors(), a)
                    ecs = _composite_rgba_array_on_white(artist.get_edgecolors(), a)
                    artist.set_array(None)
                    artist.set_alpha(None)
                    if len(fcs):
                        artist.set_facecolors(fcs)
                    if len(ecs):
                        artist.set_edgecolors(ecs)
                        if np.all(ecs[:, 3] <= 0.0):
                            artist.set_linewidths(0.0)
                    continue

            fcs = artist.get_facecolors()
            ecs = artist.get_edgecolors()
            artist.set_alpha(None)
            if len(fcs):
                artist.set_facecolors(_composite_rgba_array_on_white(fcs, a))
            if len(ecs):
                flat_ecs = _composite_rgba_array_on_white(ecs, a)
                artist.set_edgecolors(flat_ecs)
                if np.all(flat_ecs[:, 3] <= 0.0):
                    artist.set_linewidths(0.0)

        elif isinstance(artist, matplotlib.image._ImageBase):
            a = artist.get_alpha()
            arr = artist.get_array()
            if arr is not None:
                arr_np = np.asarray(arr)
                if arr_np.ndim == 3 and arr_np.shape[2] == 4:
                    if np.issubdtype(arr_np.dtype, np.integer):
                        f_arr = arr_np.astype(np.float32) / 255.0
                    else:
                        f_arr = np.clip(arr_np.astype(np.float32), 0.0, 1.0)
                    if a is not None:
                        aa = np.asarray(a, dtype=np.float32)
                        if aa.ndim == 0:
                            f_arr[:, :, 3] = np.where(f_arr[:, :, 3] > 0, float(aa), 0.0)
                        else:
                            f_arr[:, :, 3] = f_arr[:, :, 3] * aa
                    rgb = f_arr[:, :, :3] * f_arr[:, :, 3:4] + (1.0 - f_arr[:, :, 3:4])
                    artist.set_data(np.clip(rgb, 0.0, 1.0))
                    artist.set_alpha(None)
                elif a is not None and not isinstance(a, (int, float)):
                    rgba = artist.to_rgba(arr, bytes=False, norm=True)
                    aa = np.asarray(a, dtype=np.float32)
                    if aa.ndim == 2:
                        aa = aa[:, :, None]
                    eff_a = np.clip(rgba[:, :, 3:4] * aa, 0.0, 1.0)
                    rgb = rgba[:, :, :3] * eff_a + (1.0 - eff_a)
                    artist.set_data(np.clip(rgb, 0.0, 1.0))
                    artist.set_alpha(None)
                else:
                    if getattr(artist, "cmap", None) is not None:
                        artist.set_cmap(
                            _make_opaque_colormap(artist.cmap, float(a) if a is not None else None)
                        )
                    artist.set_alpha(None)
            else:
                artist.set_alpha(None)

        elif isinstance(artist, matplotlib.text.Text):
            a = artist.get_alpha()
            col = artist.get_color()
            if not _is_none_color(col):
                new_col = _composite_rgba_on_white(col, a)
                if new_col != "none":
                    artist.set_color(new_col)
            artist.set_alpha(None)
            bbox_p = artist.get_bbox_patch()
            if bbox_p is not None:
                _flatten_patch(bbox_p)
            if isinstance(artist, matplotlib.text.Annotation) and artist.arrow_patch is not None:
                _flatten_patch(artist.arrow_patch)

        elif isinstance(artist, matplotlib.legend.Legend):
            frame = artist.get_frame()
            if frame is not None:
                _flatten_patch(frame)
            artist.set_alpha(None)


def enforce_min_line_width(fig: matplotlib.figure.Figure, min_lw: float) -> None:
    """Raise every visible stroked artist's line width up to at least min_lw (pt)."""
    min_lw = float(min_lw)
    if min_lw <= 0.0:
        return

    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            for kw_name in ("_major_tick_kw", "_minor_tick_kw"):
                kw = getattr(axis, kw_name, None)
                if isinstance(kw, dict):
                    cur_w = kw.get("width", None)
                    if cur_w is None or (isinstance(cur_w, (int, float)) and 0 < float(cur_w) < min_lw):
                        kw["width"] = min_lw
            for tick in list(axis.get_major_ticks()) + list(axis.get_minor_ticks()):
                for line in (tick.tick1line, tick.tick2line):
                    mew = line.get_markeredgewidth()
                    if mew is not None and float(mew) > 0 and float(mew) < min_lw:
                        line.set_markeredgewidth(min_lw)
                gl = tick.gridline
                if gl.get_linewidth() > 0 and gl.get_linewidth() < min_lw:
                    gl.set_linewidth(min_lw)

    for artist in fig.findobj():
        if isinstance(artist, matplotlib.lines.Line2D):
            ls = artist.get_linestyle()
            lw = artist.get_linewidth()
            if ls not in ("None", "none", "", " ") and lw is not None and float(lw) > 0:
                if not _is_none_color(artist.get_color()) and float(lw) < min_lw:
                    artist.set_linewidth(min_lw)
            mk = artist.get_marker()
            mew = artist.get_markeredgewidth()
            if mk not in (None, "None", "none", "", " ") and mew is not None and float(mew) > 0:
                if not _is_none_color(artist.get_markeredgecolor()) and float(mew) < min_lw:
                    artist.set_markeredgewidth(min_lw)

        elif isinstance(artist, matplotlib.spines.Spine):
            if artist.get_visible() and artist.get_linewidth() > 0 and artist.get_linewidth() < min_lw:
                artist.set_linewidth(min_lw)

        elif isinstance(artist, matplotlib.patches.Patch):
            lw = artist.get_linewidth()
            ec = artist.get_edgecolor()
            if lw is not None and float(lw) > 0 and not _is_none_color(ec):
                if float(lw) < min_lw:
                    artist.set_linewidth(min_lw)

        elif isinstance(artist, matplotlib.collections.Collection):
            lws = np.asarray(artist.get_linewidths(), dtype=float)
            ecs = artist.get_edgecolors()
            has_vis_edge = len(ecs) > 0 and np.any(np.asarray(ecs)[:, 3] > 0.0)
            if has_vis_edge and lws.size > 0:
                new_lws = np.where((lws > 0.0) & (lws < min_lw), min_lw, lws)
                if not np.array_equal(new_lws, lws):
                    artist.set_linewidths(new_lws)

        elif isinstance(artist, matplotlib.text.Text):
            bp = artist.get_bbox_patch()
            if bp is not None:
                lw = bp.get_linewidth()
                if lw > 0 and not _is_none_color(bp.get_edgecolor()) and lw < min_lw:
                    bp.set_linewidth(min_lw)


def prepare_vector_images_and_artists(fig: matplotlib.figure.Figure) -> None:
    """Ensure vector text/lines stay vector, and embedded bitmaps resample to export DPI."""
    for artist in fig.findobj():
        if isinstance(artist, matplotlib.image._ImageBase):
            if hasattr(artist, "get_interpolation") and hasattr(artist, "set_interpolation"):
                if artist.get_interpolation() in (None, "none"):
                    artist.set_interpolation("nearest")
            if hasattr(artist, "set_resample"):
                artist.set_resample(True)
        elif isinstance(
            artist,
            (
                matplotlib.text.Text,
                matplotlib.lines.Line2D,
                matplotlib.spines.Spine,
                matplotlib.axis.Axis,
            ),
        ):
            if artist.get_rasterized():
                artist.set_rasterized(False)


# ---------------------------------------------------------------------------
# Layer 2: Vector renderer hooks (PDF & EPS)
# ---------------------------------------------------------------------------

def _sanitize_gc_and_fill(
    gc: Any,
    rgbFace: Any,
    no_transparency: bool,
    min_lw: float | None,
    eps_marker_round: bool = False,
) -> tuple[dict[str, Any], Any]:
    """Sanitize GraphicsContext & rgbFace in-place; return snapshot to restore afterward."""
    snap = {
        "_rgb": gc._rgb,
        "_alpha": gc._alpha,
        "_forced_alpha": gc._forced_alpha,
        "_linewidth": gc._linewidth,
        "_hatch_color": getattr(gc, "_hatch_color", None),
        "_hatch_linewidth": getattr(gc, "_hatch_linewidth", None),
    }

    orig_rgb = gc._rgb
    orig_alpha = gc._alpha
    orig_forced = gc._forced_alpha
    orig_lw = float(gc._linewidth)

    if orig_rgb is None:
        stroke_rgb = (0.0, 0.0, 0.0, 0.0)
    elif len(orig_rgb) == 3:
        stroke_rgb = (float(orig_rgb[0]), float(orig_rgb[1]), float(orig_rgb[2]), 1.0)
    else:
        stroke_rgb = tuple(float(c) for c in orig_rgb[:4])

    stroke_alpha = float(orig_alpha) if orig_forced else stroke_rgb[3]
    will_stroke = orig_lw > 0.0 and stroke_alpha > 0.0 and stroke_rgb[3] > 0.0

    new_face = rgbFace
    if rgbFace is not None:
        if len(rgbFace) == 3:
            fr, fg, fb, fa = float(rgbFace[0]), float(rgbFace[1]), float(rgbFace[2]), 1.0
        else:
            fr, fg, fb, fa = (float(c) for c in rgbFace[:4])
        eff_fa = float(orig_alpha) if orig_forced else fa
        if eff_fa <= 0.0 or fa <= 0.0:
            new_face = None
        elif no_transparency and eff_fa < 1.0 - 1e-7:
            new_face = (
                fr * eff_fa + (1.0 - eff_fa),
                fg * eff_fa + (1.0 - eff_fa),
                fb * eff_fa + (1.0 - eff_fa),
                1.0,
            )
        elif no_transparency:
            new_face = (fr, fg, fb, 1.0)

    if not will_stroke:
        gc._linewidth = 0.0
        if no_transparency:
            gc._rgb = (0.0, 0.0, 0.0, 1.0)
            gc._alpha = 1.0
            gc._forced_alpha = False
    else:
        lw = orig_lw
        if min_lw is not None and lw < min_lw:
            lw = float(min_lw)
        if eps_marker_round and min_lw is not None:
            # RendererPS.draw_markers formats linewidth with '%.1f'
            if float(f"{lw:.1f}") < min_lw - 1e-9:
                lw = math.ceil(min_lw * 10.0 - 1e-9) / 10.0
        gc._linewidth = lw
        if no_transparency:
            if stroke_alpha < 1.0 - 1e-7:
                gc._rgb = (
                    stroke_rgb[0] * stroke_alpha + (1.0 - stroke_alpha),
                    stroke_rgb[1] * stroke_alpha + (1.0 - stroke_alpha),
                    stroke_rgb[2] * stroke_alpha + (1.0 - stroke_alpha),
                    1.0,
                )
            else:
                gc._rgb = (stroke_rgb[0], stroke_rgb[1], stroke_rgb[2], 1.0)
            gc._alpha = 1.0
            gc._forced_alpha = False

    if gc.get_hatch():
        if min_lw is not None and gc.get_hatch_linewidth() < min_lw:
            gc._hatch_linewidth = float(min_lw)
        if no_transparency and getattr(gc, "_hatch_color", None) is not None:
            hc = _composite_rgba_on_white(gc._hatch_color)
            if hc != "none":
                gc._hatch_color = hc

    return snap, new_face


def _restore_gc(gc: Any, snap: dict[str, Any]) -> None:
    gc._rgb = snap["_rgb"]
    gc._alpha = snap["_alpha"]
    gc._forced_alpha = snap["_forced_alpha"]
    gc._linewidth = snap["_linewidth"]
    if snap["_hatch_color"] is not None:
        gc._hatch_color = snap["_hatch_color"]
    if snap["_hatch_linewidth"] is not None:
        gc._hatch_linewidth = snap["_hatch_linewidth"]


@contextlib.contextmanager
def _vector_export_hooks(
    outline_text: bool,
    no_transparency: bool,
    min_lw: float | None,
    compress_eps_images: bool = False,
):
    """Temporarily hook Matplotlib PDF & PS renderers for outline text, zero transparency,
    minimum linewidth, and optional PostScript Level 3 Flate/ASCII85 image compression.
    """
    orig_pdf_check_gc = RendererPdf.check_gc
    orig_pdf_draw_text = RendererPdf.draw_text
    orig_pdf_draw_mathtext = RendererPdf.draw_mathtext
    orig_pdf_draw_path = RendererPdf.draw_path
    orig_pdf_draw_markers = RendererPdf.draw_markers
    orig_pdf_draw_pc = RendererPdf.draw_path_collection
    orig_pdf_draw_image = RendererPdf.draw_image

    orig_ps_draw_ps = RendererPS._draw_ps
    orig_ps_draw_text = RendererPS.draw_text
    orig_ps_draw_mathtext = RendererPS.draw_mathtext
    orig_ps_draw_path = RendererPS.draw_path
    orig_ps_draw_markers = RendererPS.draw_markers
    orig_ps_draw_pc = RendererPS.draw_path_collection
    orig_ps_draw_image = RendererPS.draw_image

    def _draw_text_outline(self, gc, x, y, s, prop, angle, ismath=False, mtext=None):
        if not s or not s.strip():
            return
        fontsize = prop.get_size_in_points()
        scale = fontsize / _TEXT2PATH.FONT_SCALE
        t2p_kwargs: dict[str, Any] = {"ismath": ismath}
        if "features" in _T2P_PARAMS and mtext is not None and hasattr(mtext, "get_fontfeatures"):
            t2p_kwargs["features"] = mtext.get_fontfeatures()
        if "language" in _T2P_PARAMS and mtext is not None and hasattr(mtext, "get_language"):
            t2p_kwargs["language"] = mtext.get_language()
        verts, codes = _TEXT2PATH.get_text_path(prop, s, **t2p_kwargs)
        if len(verts) == 0:
            return
        path = MplPath(verts, codes)
        trans = Affine2D().scale(scale, scale).rotate_deg(angle).translate(x, y)

        rgb = gc.get_rgb()
        eff_a = gc.get_alpha() if gc.get_forced_alpha() else (rgb[3] if len(rgb) >= 4 else 1.0)
        if eff_a <= 0.0:
            return
        if no_transparency and eff_a < 1.0 - 1e-7:
            face = (
                rgb[0] * eff_a + (1.0 - eff_a),
                rgb[1] * eff_a + (1.0 - eff_a),
                rgb[2] * eff_a + (1.0 - eff_a),
                1.0,
            )
        else:
            face = (rgb[0], rgb[1], rgb[2], 1.0 if no_transparency else eff_a)

        gc_new = self.new_gc()
        gc_new.copy_properties(gc)
        gc_new.set_linewidth(0.0)
        gc_new.set_foreground((0.0, 0.0, 0.0, 1.0), isRGBA=True)
        gc_new.set_alpha(1.0)
        gc_new._forced_alpha = False
        self.draw_path(gc_new, path, trans, rgbFace=face)
        gc_new.restore()

    def _pdf_check_gc(self, gc, fillcolor=None):
        if not no_transparency:
            return orig_pdf_check_gc(self, gc, fillcolor)
        # Invariant guard: guarantee no /ca < 1 or /CA < 1 ExtGState is ever emitted
        orig_rgb = gc._rgb
        orig_alpha = gc._alpha
        orig_forced = gc._forced_alpha
        fc_clean = fillcolor
        if fc_clean is not None:
            if len(fc_clean) >= 4:
                fa = float(orig_alpha) if orig_forced else float(fc_clean[3])
                if fa <= 0.0:
                    fc_clean = None
                elif fa < 1.0 - 1e-7:
                    fc_clean = (
                        float(fc_clean[0]) * fa + (1.0 - fa),
                        float(fc_clean[1]) * fa + (1.0 - fa),
                        float(fc_clean[2]) * fa + (1.0 - fa),
                        1.0,
                    )
                else:
                    fc_clean = (float(fc_clean[0]), float(fc_clean[1]), float(fc_clean[2]), 1.0)
        if orig_rgb is None:
            gc._rgb = (0.0, 0.0, 0.0, 1.0)
        elif len(orig_rgb) >= 4:
            sa = float(orig_alpha) if orig_forced else float(orig_rgb[3])
            if sa <= 0.0:
                gc._rgb = (0.0, 0.0, 0.0, 1.0)
            elif sa < 1.0 - 1e-7:
                gc._rgb = (
                    float(orig_rgb[0]) * sa + (1.0 - sa),
                    float(orig_rgb[1]) * sa + (1.0 - sa),
                    float(orig_rgb[2]) * sa + (1.0 - sa),
                    1.0,
                )
            else:
                gc._rgb = (float(orig_rgb[0]), float(orig_rgb[1]), float(orig_rgb[2]), 1.0)
        gc._alpha = 1.0
        gc._forced_alpha = False
        try:
            return orig_pdf_check_gc(self, gc, fc_clean)
        finally:
            gc._rgb = orig_rgb
            gc._alpha = orig_alpha
            gc._forced_alpha = orig_forced

    def _pdf_draw_text(self, gc, x, y, s, prop, angle, ismath=False, mtext=None):
        if outline_text:
            return _draw_text_outline(self, gc, x, y, s, prop, angle, ismath=ismath, mtext=mtext)
        if no_transparency:
            snap, _ = _sanitize_gc_and_fill(gc, None, True, None)
            orig_rgb = snap["_rgb"]
            orig_a = float(snap["_alpha"]) if snap["_forced_alpha"] else (
                float(orig_rgb[3]) if orig_rgb is not None and len(orig_rgb) >= 4 else 1.0
            )
            if orig_rgb is not None and orig_a > 0.0:
                gc._rgb = (
                    orig_rgb[0] * orig_a + (1.0 - orig_a),
                    orig_rgb[1] * orig_a + (1.0 - orig_a),
                    orig_rgb[2] * orig_a + (1.0 - orig_a),
                    1.0,
                )
                gc._alpha = 1.0
                gc._forced_alpha = False
                gc._linewidth = snap["_linewidth"]
            try:
                return orig_pdf_draw_text(self, gc, x, y, s, prop, angle, ismath=ismath, mtext=mtext)
            finally:
                _restore_gc(gc, snap)
        return orig_pdf_draw_text(self, gc, x, y, s, prop, angle, ismath=ismath, mtext=mtext)

    def _pdf_draw_mathtext(self, gc, x, y, s, prop, angle):
        if outline_text:
            return _draw_text_outline(self, gc, x, y, s, prop, angle, ismath=True, mtext=None)
        return orig_pdf_draw_mathtext(self, gc, x, y, s, prop, angle)

    def _pdf_draw_path(self, gc, path, transform, rgbFace=None):
        snap, new_face = _sanitize_gc_and_fill(gc, rgbFace, no_transparency, min_lw)
        try:
            return orig_pdf_draw_path(self, gc, path, transform, rgbFace=new_face)
        finally:
            _restore_gc(gc, snap)

    def _pdf_draw_markers(self, gc, marker_path, marker_trans, path, trans, rgbFace=None):
        snap, new_face = _sanitize_gc_and_fill(gc, rgbFace, no_transparency, min_lw)
        try:
            return orig_pdf_draw_markers(self, gc, marker_path, marker_trans, path, trans, rgbFace=new_face)
        finally:
            _restore_gc(gc, snap)

    def _sanitize_pc_arrays(facecolors, edgecolors, linewidths):
        fcs = np.asarray(facecolors, dtype=float)
        ecs = np.asarray(edgecolors, dtype=float)
        lws = np.asarray(linewidths, dtype=float)
        if no_transparency:
            if fcs.size:
                fcs = _composite_rgba_array_on_white(fcs)
            if ecs.size:
                ecs = _composite_rgba_array_on_white(ecs)
                if np.all(ecs[:, 3] <= 0.0):
                    lws = np.zeros_like(lws)
        if min_lw is not None and lws.size:
            has_edge = ecs.size > 0 and np.any(ecs[:, 3] > 0.0)
            if has_edge:
                lws = np.where((lws > 0.0) & (lws < min_lw), float(min_lw), lws)
        return fcs, ecs, lws

    def _pdf_draw_pc(
        self, gc, master_transform, paths, all_transforms,
        offsets, offset_trans, facecolors, edgecolors,
        linewidths, linestyles, antialiaseds, urls,
        offset_position, **kwargs,
    ):
        fcs, ecs, lws = _sanitize_pc_arrays(facecolors, edgecolors, linewidths)
        if no_transparency and "hatchcolors" in kwargs and kwargs["hatchcolors"] is not None:
            hcs = np.asarray(kwargs["hatchcolors"], dtype=float)
            if hcs.size:
                kwargs["hatchcolors"] = _composite_rgba_array_on_white(hcs)
        snap, _ = _sanitize_gc_and_fill(gc, None, no_transparency, min_lw)
        try:
            return orig_pdf_draw_pc(
                self, gc, master_transform, paths, all_transforms,
                offsets, offset_trans, fcs, ecs, lws, linestyles,
                antialiaseds, urls, offset_position, **kwargs,
            )
        finally:
            _restore_gc(gc, snap)

    def _pdf_draw_image(self, gc, x, y, im, transform=None):
        if no_transparency and im is not None:
            arr = np.asarray(im)
            if arr.ndim == 3 and arr.shape[2] == 4 and np.any(arr[:, :, 3] < 255):
                rgb = _composite_uint8_rgba_on_white(arr)
                im = np.dstack([rgb, np.full(rgb.shape[:2], 255, dtype=np.uint8)])
            snap, _ = _sanitize_gc_and_fill(gc, None, True, None)
            try:
                return orig_pdf_draw_image(self, gc, x, y, im, transform=transform)
            finally:
                _restore_gc(gc, snap)
        return orig_pdf_draw_image(self, gc, x, y, im, transform=transform)

    def _ps_draw_ps(self, ps, gc, rgbFace, *, fill=True, stroke=True):
        snap, new_face = _sanitize_gc_and_fill(gc, rgbFace, no_transparency, min_lw)
        try:
            return orig_ps_draw_ps(self, ps, gc, new_face, fill=fill, stroke=stroke)
        finally:
            _restore_gc(gc, snap)

    def _ps_draw_text(self, gc, x, y, s, prop, angle, ismath=False, mtext=None):
        if outline_text:
            return _draw_text_outline(self, gc, x, y, s, prop, angle, ismath=ismath, mtext=mtext)
        return orig_ps_draw_text(self, gc, x, y, s, prop, angle, ismath=ismath, mtext=mtext)

    def _ps_draw_mathtext(self, gc, x, y, s, prop, angle):
        if outline_text:
            return _draw_text_outline(self, gc, x, y, s, prop, angle, ismath=True, mtext=None)
        return orig_ps_draw_mathtext(self, gc, x, y, s, prop, angle)

    def _ps_draw_path(self, gc, path, transform, rgbFace=None):
        snap, new_face = _sanitize_gc_and_fill(gc, rgbFace, no_transparency, min_lw)
        try:
            return orig_ps_draw_path(self, gc, path, transform, rgbFace=new_face)
        finally:
            _restore_gc(gc, snap)

    def _ps_draw_markers(self, gc, marker_path, marker_trans, path, trans, rgbFace=None):
        snap, new_face = _sanitize_gc_and_fill(
            gc, rgbFace, no_transparency, min_lw, eps_marker_round=True
        )
        try:
            return orig_ps_draw_markers(self, gc, marker_path, marker_trans, path, trans, rgbFace=new_face)
        finally:
            _restore_gc(gc, snap)

    def _ps_draw_pc(
        self, gc, master_transform, paths, all_transforms,
        offsets, offset_trans, facecolors, edgecolors,
        linewidths, linestyles, antialiaseds, urls,
        offset_position, **kwargs,
    ):
        fcs, ecs, lws = _sanitize_pc_arrays(facecolors, edgecolors, linewidths)
        if no_transparency and "hatchcolors" in kwargs and kwargs["hatchcolors"] is not None:
            hcs = np.asarray(kwargs["hatchcolors"], dtype=float)
            if hcs.size:
                kwargs["hatchcolors"] = _composite_rgba_array_on_white(hcs)
        snap, _ = _sanitize_gc_and_fill(gc, None, no_transparency, min_lw)
        try:
            return orig_ps_draw_pc(
                self, gc, master_transform, paths, all_transforms,
                offsets, offset_trans, fcs, ecs, lws, linestyles,
                antialiaseds, urls, offset_position, **kwargs,
            )
        finally:
            _restore_gc(gc, snap)

    def _ps_draw_image(self, gc, x, y, im, transform=None):
        if im is not None and no_transparency:
            arr = np.asarray(im)
            if arr.ndim == 3 and arr.shape[2] == 4 and np.any(arr[:, :, 3] < 255):
                rgb = _composite_uint8_rgba_on_white(arr)
                im = np.dstack([rgb, np.full(rgb.shape[:2], 255, dtype=np.uint8)])

        if compress_eps_images and im is not None:
            # PostScript Level 3 lossless Flate + ASCII85 image stream (~100-400x smaller than hex)
            h, w = im.shape[:2]
            rgb_bytes = np.ascontiguousarray(im[::-1, :, :3], dtype=np.uint8).tobytes()
            compressed = zlib.compress(rgb_bytes, level=9)
            a85 = base64.a85encode(compressed, adobe=True, wrapcol=78).decode("ascii")
            # Strip leading '<~' so currentfile /ASCII85Decode reads straight to '~>' EOD marker
            if a85.startswith("<~"):
                a85 = a85[2:]

            if transform is None:
                matrix = "1 0 0 1 0 0"
                xscale = w / self.image_magnification
                yscale = h / self.image_magnification
            else:
                matrix = " ".join(map(str, transform.frozen().to_values()))
                xscale = 1.0
                yscale = 1.0

            self._pswriter.write(
                f"gsave\n"
                f"{self._get_clip_cmd(gc)}"
                f"{x:g} {y:g} translate\n"
                f"[{matrix}] concat\n"
                f"{xscale:g} {yscale:g} scale\n"
                f"/DeviceRGB setcolorspace\n"
                f"<<\n"
                f"  /ImageType 1\n"
                f"  /Width {w:d}\n"
                f"  /Height {h:d}\n"
                f"  /BitsPerComponent 8\n"
                f"  /Decode [0 1 0 1 0 1]\n"
                f"  /ImageMatrix [{w:d} 0 0 -{h:d} 0 {h:d}]\n"
                f"  /DataSource currentfile /ASCII85Decode filter /FlateDecode filter\n"
                f">> image\n"
                f"{a85}\n"
                f"grestore\n"
            )
            return

        return orig_ps_draw_image(self, gc, x, y, im, transform=transform)

    RendererPdf.check_gc = _pdf_check_gc
    RendererPdf.draw_text = _pdf_draw_text
    RendererPdf.draw_mathtext = _pdf_draw_mathtext
    RendererPdf.draw_path = _pdf_draw_path
    RendererPdf.draw_markers = _pdf_draw_markers
    RendererPdf.draw_path_collection = _pdf_draw_pc
    RendererPdf.draw_image = _pdf_draw_image

    RendererPS._draw_ps = _ps_draw_ps
    RendererPS.draw_text = _ps_draw_text
    RendererPS.draw_mathtext = _ps_draw_mathtext
    RendererPS.draw_path = _ps_draw_path
    RendererPS.draw_markers = _ps_draw_markers
    RendererPS.draw_path_collection = _ps_draw_pc
    RendererPS.draw_image = _ps_draw_image

    try:
        yield
    finally:
        RendererPdf.check_gc = orig_pdf_check_gc
        RendererPdf.draw_text = orig_pdf_draw_text
        RendererPdf.draw_mathtext = orig_pdf_draw_mathtext
        RendererPdf.draw_path = orig_pdf_draw_path
        RendererPdf.draw_markers = orig_pdf_draw_markers
        RendererPdf.draw_path_collection = orig_pdf_draw_pc
        RendererPdf.draw_image = orig_pdf_draw_image

        RendererPS._draw_ps = orig_ps_draw_ps
        RendererPS.draw_text = orig_ps_draw_text
        RendererPS.draw_mathtext = orig_ps_draw_mathtext
        RendererPS.draw_path = orig_ps_draw_path
        RendererPS.draw_markers = orig_ps_draw_markers
        RendererPS.draw_path_collection = orig_ps_draw_pc
        RendererPS.draw_image = orig_ps_draw_image


# ---------------------------------------------------------------------------
# Export routines (TIFF, PDF, EPS)
# ---------------------------------------------------------------------------

def _export_tiff(fig: matplotlib.figure.Figure, out_path: Path, req: dict[str, Any]) -> None:
    dpi = int(round(float(req.get("dpi") or 300)))
    color_mode = (req.get("color_mode") or "RGB").strip()
    compression = req.get("compression")
    transparency_allowed = req.get("transparency_allowed", True)
    max_mb = req.get("max_file_size_mb")

    # Ensure opaque white figure canvas when transparency is disallowed
    if transparency_allowed is False:
        fig.patch.set_alpha(None)
        fig_fc = _composite_rgba_on_white(fig.patch.get_facecolor())
        fig.patch.set_facecolor((1.0, 1.0, 1.0, 1.0) if fig_fc == "none" else fig_fc)

    # Render natively in Agg at the exact target DPI (never low-res + upsample)
    with matplotlib.rc_context({
        "figure.autolayout": False,
        "figure.constrained_layout.use": False,
        "savefig.transparent": False,
    }):
        fig.set_dpi(dpi)
        fig.canvas.draw()
        rgba = np.asarray(fig.canvas.buffer_rgba())

    if transparency_allowed is False or color_mode in ("RGB", "CMYK", "Grayscale"):
        rgb = _composite_uint8_rgba_on_white(rgba)
        img = Image.fromarray(rgb, mode="RGB")
        if color_mode == "CMYK":
            img = img.convert("CMYK")
        elif color_mode == "Grayscale":
            img = img.convert("L")
    else:
        img = Image.fromarray(rgba, mode="RGBA")

    pil_comp = "tiff_lzw" if (isinstance(compression, str) and compression.upper() == "LZW") else "raw"
    save_kwargs: dict[str, Any] = {
        "format": "TIFF",
        "dpi": (float(dpi), float(dpi)),
        "compression": pil_comp,
    }
    img.save(out_path, **save_kwargs)

    # If compression was optional (null) and file exceeds max_file_size_mb, try lossless LZW then Deflate
    if compression is None and max_mb is not None:
        if out_path.stat().st_size / BYTES_PER_MB > float(max_mb):
            save_kwargs["compression"] = "tiff_lzw"
            img.save(out_path, **save_kwargs)
        if out_path.stat().st_size / BYTES_PER_MB > float(max_mb):
            save_kwargs["compression"] = "tiff_adobe_deflate"
            img.save(out_path, **save_kwargs)


def _export_vector(fig: matplotlib.figure.Figure, out_path: Path, req: dict[str, Any]) -> None:
    fmt = req["format"].upper()
    fonts_req = req.get("fonts")
    outline_text = isinstance(fonts_req, str) and fonts_req.lower() == "outline"
    no_transparency = req.get("transparency_allowed") is False
    min_lw = req.get("min_line_width_pt")
    min_lw_f = float(min_lw) if min_lw is not None else None
    req_dpi = req.get("dpi")
    max_mb = req.get("max_file_size_mb")
    # +6% (min +10) headroom prevents integer truncation on narrow colorbars from dipping below req_dpi
    save_dpi = max(int(math.ceil(float(req_dpi) * 1.06)), int(req_dpi) + 10) if req_dpi else 300

    prepare_vector_images_and_artists(fig)

    rc_overrides: dict[str, Any] = {
        "figure.autolayout": False,
        "figure.constrained_layout.use": False,
        "savefig.bbox": None,
        "savefig.pad_inches": 0.0,
        "savefig.transparent": False,
        "savefig.facecolor": "white",
        "savefig.edgecolor": "none",
        "pdf.fonttype": 42,
        "pdf.use14corefonts": False,
        "pdf.compression": 6,
        "ps.fonttype": 42,
        "ps.useafm": False,
        "ps.usedistiller": None,
    }
    if min_lw_f is not None:
        for key in (
            "hatch.linewidth",
            "xtick.major.width",
            "xtick.minor.width",
            "ytick.major.width",
            "ytick.minor.width",
        ):
            cur = matplotlib.rcParams.get(key, 0.0)
            if isinstance(cur, (int, float)) and cur < min_lw_f:
                rc_overrides[key] = min_lw_f

    def _do_save(compress_eps_img: bool, target_dpi: int) -> None:
        with matplotlib.rc_context(rc_overrides):
            with _vector_export_hooks(
                outline_text=outline_text,
                no_transparency=no_transparency,
                min_lw=min_lw_f,
                compress_eps_images=compress_eps_img,
            ):
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    fig.savefig(
                        out_path,
                        format=fmt.lower(),
                        dpi=target_dpi,
                        bbox_inches=None,
                        pad_inches=0.0,
                        facecolor="white",
                        edgecolor="none",
                        transparent=False,
                    )

    compress_flag = False
    _do_save(compress_eps_img=compress_flag, target_dpi=save_dpi)

    # Guard against narrow colorbar/bitmap integer truncation dipping below req_dpi
    if req_dpi is not None:
        probe = _inspect_pdf(out_path, req) if fmt == "PDF" else _inspect_eps(out_path, req)
        dpi_entry = probe.get("dpi")
        if dpi_entry and not dpi_entry.get("pass") and dpi_entry.get("measured"):
            measured = float(dpi_entry["measured"])
            if measured > 0.0:
                boosted = min(2400, int(math.ceil(save_dpi * (float(req_dpi) / measured) * 1.10)) + 15)
                if boosted > save_dpi:
                    save_dpi = boosted
                    _do_save(compress_eps_img=compress_flag, target_dpi=save_dpi)

    # If EPS contains large uncompressed hex bitmaps exceeding max_file_size_mb, re-export with
    # PostScript Level 3 lossless Flate + ASCII85 image compression.
    if fmt == "EPS" and max_mb is not None and out_path.stat().st_size / BYTES_PER_MB > float(max_mb):
        _do_save(compress_eps_img=True, target_dpi=save_dpi)


# ---------------------------------------------------------------------------
# Independent File-Based Preflight Inspectors (TIFF, PDF, EPS)
# ---------------------------------------------------------------------------

def _round_num(val: float, digits: int = 3) -> float:
    return round(float(val), digits)


def _detect_actual_format(file_path: Path) -> str:
    raw = file_path.read_bytes()[:64]
    if raw.startswith(b"%PDF-"):
        return "PDF"
    if raw[:4] in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
        return "TIFF"
    if raw.startswith(b"%!PS-Adobe-") and b"EPSF-" in raw.splitlines()[0]:
        return "EPS"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if raw.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    return "UNKNOWN"


def _inspect_tiff(file_path: Path, req: dict[str, Any]) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    actual_fmt = _detect_actual_format(file_path)

    with Image.open(file_path) as img:
        n_frames = getattr(img, "n_frames", 1)
        fmt_ok = actual_fmt == "TIFF" and img.format == "TIFF" and n_frames == 1
        checks["format"] = {
            "required": "TIFF",
            "measured": f"TIFF ({n_frames} pages)" if (actual_fmt == "TIFF" and n_frames != 1) else actual_fmt,
            "pass": fmt_ok,
        }

        tags = getattr(img, "tag_v2", {})
        res_unit = tags.get(296, 2)
        dpi_info = img.info.get("dpi")
        if dpi_info and len(dpi_info) == 2:
            xdpi, ydpi = float(dpi_info[0]), float(dpi_info[1])
        else:
            xres = tags.get(282)
            yres = tags.get(283)
            xdpi = float(xres) if xres else 0.0
            ydpi = float(yres) if yres else 0.0
            if res_unit == 3:  # pixels per cm -> dpi
                xdpi *= 2.54
                ydpi *= 2.54

        measured_dpi = min(xdpi, ydpi)
        req_dpi = req.get("dpi")
        if req_dpi is not None:
            dpi_val = int(round(measured_dpi)) if abs(measured_dpi - round(measured_dpi)) < 1e-3 else _round_num(measured_dpi, 2)
            checks["dpi"] = {
                "required": req_dpi,
                "measured": dpi_val,
                "pass": abs(measured_dpi - float(req_dpi)) <= 0.5 and abs(xdpi - ydpi) <= 0.5,
            }

        width_mm = (img.width / xdpi * MM_PER_INCH) if xdpi > 0 else 0.0
        height_mm = (img.height / ydpi * MM_PER_INCH) if ydpi > 0 else 0.0

        req_w = float(req["width_mm"])
        checks["width_mm"] = {
            "required": req["width_mm"],
            "measured": _round_num(width_mm, 2),
            "pass": abs(width_mm - req_w) <= 0.5,
        }

        if req.get("max_height_mm") is not None:
            max_h = float(req["max_height_mm"])
            checks["height_mm"] = {
                "required": f"<= {req['max_height_mm']}",
                "measured": _round_num(height_mm, 2),
                "pass": height_mm <= max_h + 1e-4,
            }
        else:
            checks["height_mm"] = {
                "required": "any",
                "measured": _round_num(height_mm, 2),
                "pass": height_mm > 0,
            }

        mode_map = {
            "RGB": "RGB",
            "CMYK": "CMYK",
            "L": "Grayscale",
            "1": "Grayscale",
            "I": "Grayscale",
            "I;16": "Grayscale",
            "F": "Grayscale",
            "RGBA": "RGBA",
            "LA": "LA",
            "P": "Palette",
        }
        measured_mode = mode_map.get(img.mode, img.mode)
        if req.get("color_mode") is not None:
            checks["color_mode"] = {
                "required": req["color_mode"],
                "measured": measured_mode,
                "pass": measured_mode == req["color_mode"],
            }

        if req.get("compression") is not None:
            comp_code = tags.get(259)
            comp_map = {
                1: "none",
                5: "LZW",
                7: "JPEG",
                8: "Deflate",
                32946: "Deflate",
                32773: "PackBits",
            }
            measured_comp = comp_map.get(comp_code, str(img.info.get("compression", "unknown")))
            checks["compression"] = {
                "required": req["compression"],
                "measured": measured_comp,
                "pass": measured_comp.upper() == str(req["compression"]).upper(),
            }

        if req.get("transparency_allowed") is False:
            extra_samples = tags.get(338)
            has_alpha = (
                "A" in img.mode
                or "transparency" in img.info
                or (
                    extra_samples is not None
                    and any(
                        s in (1, 2)
                        for s in (extra_samples if isinstance(extra_samples, (tuple, list)) else (extra_samples,))
                    )
                )
            )
            checks["transparency"] = {
                "required": "none",
                "measured": "alpha_channel" if has_alpha else "none",
                "pass": not has_alpha,
            }

    return checks


def _resolve_obj(obj: Any) -> Any:
    while isinstance(obj, IndirectObject):
        obj = obj.get_object()
    return obj


def _inspect_pdf_deep_objects(reader: PdfReader) -> dict[str, Any]:
    """Recursively inspect Page resources, Form/Image XObjects, ExtGStates, and ContentStreams."""
    page = reader.pages[0]
    visited: set[int] = set()
    fonts_info: list[dict[str, Any]] = []
    transparency_issues: list[str] = []
    stroked_widths_pt: list[float] = []

    def _check_font_dict(fdict: Any) -> None:
        fobj = _resolve_obj(fdict)
        if not isinstance(fobj, DictionaryObject):
            return
        subtype = str(fobj.get("/Subtype", ""))
        basefont = str(fobj.get("/BaseFont", ""))
        embedded = False
        if subtype == "/Type3":
            embedded = True
        elif subtype == "/Type0":
            desc = _resolve_obj(fobj.get("/DescendantFonts"))
            if desc:
                first_desc = _resolve_obj(desc[0])
                fd = _resolve_obj(first_desc.get("/FontDescriptor")) if isinstance(first_desc, DictionaryObject) else None
                if isinstance(fd, DictionaryObject):
                    embedded = any(k in fd for k in ("/FontFile", "/FontFile2", "/FontFile3"))
        else:
            fd = _resolve_obj(fobj.get("/FontDescriptor"))
            if isinstance(fd, DictionaryObject):
                embedded = any(k in fd for k in ("/FontFile", "/FontFile2", "/FontFile3"))
        fonts_info.append({
            "subtype": subtype.lstrip("/"),
            "basefont": basefont.lstrip("/"),
            "embedded": embedded,
        })

    def _check_resources(res_obj: Any) -> None:
        res = _resolve_obj(res_obj)
        if not isinstance(res, DictionaryObject):
            return

        fmap = _resolve_obj(res.get("/Font"))
        if isinstance(fmap, DictionaryObject):
            for _, fref in fmap.items():
                oid = getattr(fref, "idnum", id(fref))
                if oid not in visited:
                    visited.add(oid)
                    _check_font_dict(fref)

        egs_map = _resolve_obj(res.get("/ExtGState"))
        if isinstance(egs_map, DictionaryObject):
            for k, eref in egs_map.items():
                eobj = _resolve_obj(eref)
                if not isinstance(eobj, DictionaryObject):
                    continue
                for alpha_key in ("/ca", "/CA"):
                    if alpha_key in eobj:
                        val = float(eobj[alpha_key])
                        if val < 1.0 - 1e-4:
                            transparency_issues.append(f"ExtGState {k} {alpha_key}={val:.3g}")
                smask = _resolve_obj(eobj.get("/SMask"))
                if smask is not None and str(smask) != "/None":
                    transparency_issues.append(f"ExtGState {k} /SMask")
                bm = eobj.get("/BM")
                if bm is not None and str(bm) not in ("/Normal", "/Compatible"):
                    transparency_issues.append(f"ExtGState {k} /BM={bm}")

        xmap = _resolve_obj(res.get("/XObject"))
        if isinstance(xmap, DictionaryObject):
            for k, xref in xmap.items():
                oid = getattr(xref, "idnum", id(xref))
                if oid in visited:
                    continue
                visited.add(oid)
                xobj = _resolve_obj(xref)
                if not isinstance(xobj, DictionaryObject):
                    continue
                sub = str(xobj.get("/Subtype", ""))
                if sub == "/Image":
                    if "/SMask" in xobj:
                        transparency_issues.append(f"Image {k} /SMask")
                    if "/Mask" in xobj:
                        transparency_issues.append(f"Image {k} /Mask")
                elif sub == "/Form":
                    grp = _resolve_obj(xobj.get("/Group"))
                    if isinstance(grp, DictionaryObject) and str(grp.get("/S", "")) == "/Transparency":
                        transparency_issues.append(f"Form {k} /Group /Transparency")
                    if "/Resources" in xobj:
                        _check_resources(xobj["/Resources"])

        pmap = _resolve_obj(res.get("/Pattern"))
        if isinstance(pmap, DictionaryObject):
            for _, pref in pmap.items():
                oid = getattr(pref, "idnum", id(pref))
                if oid in visited:
                    continue
                visited.add(oid)
                pobj = _resolve_obj(pref)
                if isinstance(pobj, DictionaryObject) and "/Resources" in pobj:
                    _check_resources(pobj["/Resources"])

    pgrp = _resolve_obj(page.get("/Group"))
    if isinstance(pgrp, DictionaryObject) and str(pgrp.get("/S", "")) == "/Transparency":
        transparency_issues.append("Page /Group /Transparency")

    if "/Resources" in page:
        _check_resources(page["/Resources"])

    def _parse_stream(
        stream_obj: Any,
        resources: Any,
        init_ctm: tuple[float, float, float, float] = (1.0, 0.0, 0.0, 1.0),
        init_lw: float = 1.0,
    ) -> None:
        try:
            cs = ContentStream(stream_obj, reader)
        except Exception:
            return
        res = _resolve_obj(resources) if resources is not None else None
        xmap = _resolve_obj(res.get("/XObject")) if isinstance(res, DictionaryObject) else None

        stack: list[tuple[tuple[float, float, float, float], float]] = []
        ctm = init_ctm
        cur_lw = init_lw

        def _mat_mul(m1, m2):
            a1, b1, c1, d1 = m1
            a2, b2, c2, d2 = m2
            return (
                a1 * a2 + b1 * c2,
                a1 * b2 + b1 * d2,
                c1 * a2 + d1 * c2,
                c1 * b2 + d1 * d2,
            )

        def _ctm_scale(m):
            a, b, c, d = m
            return min(math.hypot(a, b), math.hypot(c, d))

        for operands, operator in cs.operations:
            op = operator.decode("latin-1") if isinstance(operator, bytes) else str(operator)
            if op == "q":
                stack.append((ctm, cur_lw))
            elif op == "Q":
                if stack:
                    ctm, cur_lw = stack.pop()
            elif op == "cm" and len(operands) >= 6:
                a, b, c, d = (float(operands[i]) for i in range(4))
                ctm = _mat_mul((a, b, c, d), ctm)
            elif op == "w" and len(operands) >= 1:
                cur_lw = float(operands[0])
            elif op in ("S", "s", "B", "B*", "b", "b*"):
                eff = cur_lw * _ctm_scale(ctm)
                if eff > 0.0:
                    stroked_widths_pt.append(eff)
            elif op == "Do" and len(operands) >= 1 and isinstance(xmap, DictionaryObject):
                xname = str(operands[0])
                if xname in xmap:
                    xobj = _resolve_obj(xmap[xname])
                    if isinstance(xobj, DictionaryObject) and str(xobj.get("/Subtype", "")) == "/Form":
                        mat = _resolve_obj(xobj.get("/Matrix"))
                        sub_ctm = ctm
                        if mat and len(mat) >= 4:
                            sub_ctm = _mat_mul(tuple(float(mat[i]) for i in range(4)), ctm)
                        sub_res = xobj.get("/Resources", res)
                        _parse_stream(xobj, sub_res, sub_ctm, cur_lw)

    _parse_stream(page.get_contents(), page.get("/Resources"))

    return {
        "fonts": fonts_info,
        "transparency_issues": transparency_issues,
        "stroked_widths_pt": stroked_widths_pt,
    }


def _inspect_pdf_deep_objects_pymupdf(file_path: Path) -> dict[str, Any]:
    """Fallback deep PDF object scanner using PyMuPDF when pypdf is unavailable."""
    fonts_info: list[dict[str, Any]] = []
    transparency_issues: list[str] = []
    doc = pymupdf.open(str(file_path))
    try:
        page = doc[0]
        for f in page.get_fonts(full=True):
            xref, ext, ftype, basefont = f[0], f[1], f[2], f[3]
            embedded = (ftype.lower() == "type3") or (ext not in ("", "n/a"))
            if not embedded and xref > 0:
                obj_txt = doc.xref_object(xref, compressed=False)
                embedded = any(k in obj_txt for k in ("/FontFile", "/FontFile2", "/FontFile3"))
            fonts_info.append({
                "subtype": str(ftype),
                "basefont": str(basefont),
                "embedded": embedded,
            })
        for xref in range(1, doc.xref_length()):
            try:
                obj_txt = doc.xref_object(xref, compressed=False)
            except Exception:
                continue
            for m in re.finditer(r"/(ca|CA)\s+([0-9]*\.?[0-9]+)", obj_txt):
                val = float(m.group(2))
                if val < 1.0 - 1e-4:
                    transparency_issues.append(f"xref {xref} /{m.group(1)}={val:.3g}")
            if "/SMask" in obj_txt and "/SMask /None" not in obj_txt:
                transparency_issues.append(f"xref {xref} /SMask")
            if "/S /Transparency" in obj_txt:
                transparency_issues.append(f"xref {xref} /Group /Transparency")
    finally:
        doc.close()
    return {
        "fonts": fonts_info,
        "transparency_issues": transparency_issues,
        "stroked_widths_pt": [],
    }


def _inspect_pdf(file_path: Path, req: dict[str, Any]) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    actual_fmt = _detect_actual_format(file_path)

    doc = pymupdf.open(str(file_path))
    try:
        n_pages = len(doc)
        checks["format"] = {
            "required": "PDF",
            "measured": f"PDF ({n_pages} pages)" if (actual_fmt == "PDF" and n_pages != 1) else actual_fmt,
            "pass": actual_fmt == "PDF" and n_pages == 1,
        }

        page = doc[0]
        width_mm = page.rect.width * MM_PER_INCH / PT_PER_INCH
        height_mm = page.rect.height * MM_PER_INCH / PT_PER_INCH

        req_w = float(req["width_mm"])
        checks["width_mm"] = {
            "required": req["width_mm"],
            "measured": _round_num(width_mm, 2),
            "pass": abs(width_mm - req_w) <= 0.5,
        }

        if req.get("max_height_mm") is not None:
            max_h = float(req["max_height_mm"])
            checks["height_mm"] = {
                "required": f"<= {req['max_height_mm']}",
                "measured": _round_num(height_mm, 2),
                "pass": height_mm <= max_h + 1e-4,
            }
        else:
            checks["height_mm"] = {
                "required": "any",
                "measured": _round_num(height_mm, 2),
                "pass": height_mm > 0,
            }

        fitz_fonts = page.get_fonts(full=True)
        extracted_text = page.get_text("text").strip()
        drawings = page.get_drawings()
        images_info = page.get_image_info(xrefs=True)
    finally:
        doc.close()

    if _HAS_PYPDF:
        reader = PdfReader(str(file_path))
        deep = _inspect_pdf_deep_objects(reader)
    else:
        deep = _inspect_pdf_deep_objects_pymupdf(file_path)
    has_vector_drawings = len(drawings) > 0

    fonts_req = req.get("fonts")
    if fonts_req is not None:
        req_mode = str(fonts_req).lower()
        all_font_types = [f["subtype"] for f in deep["fonts"]] + [f[2] for f in fitz_fonts]
        type3_present = any(t.lower() == "type3" for t in all_font_types)
        unembedded = [f["basefont"] for f in deep["fonts"] if not f["embedded"]]
        total_fonts = max(len(fitz_fonts), len(deep["fonts"]))

        if req_mode == "embed":
            ok = (
                total_fonts > 0
                and not type3_present
                and len(unembedded) == 0
                and len(extracted_text) > 0
            )
            if ok:
                measured_str = f"embed ({total_fonts} embedded non-Type3 font(s), {len(extracted_text)} chars)"
            elif type3_present:
                measured_str = "Type3 font detected"
            elif unembedded:
                measured_str = f"unembedded fonts: {', '.join(unembedded[:3])}"
            elif total_fonts == 0:
                measured_str = "no fonts (outlined or rasterized)"
            else:
                measured_str = "no extractable text"
            checks["fonts"] = {"required": "embed", "measured": measured_str, "pass": ok}

        elif req_mode == "outline":
            ok = total_fonts == 0 and len(extracted_text) == 0 and has_vector_drawings
            if ok:
                measured_str = "outline (0 fonts, 0 text chars)"
            elif not has_vector_drawings:
                measured_str = "no vector paths (possibly rasterized)"
            else:
                measured_str = f"{total_fonts} font(s), {len(extracted_text)} text chars"
            checks["fonts"] = {"required": "outline", "measured": measured_str, "pass": ok}

    if req.get("min_line_width_pt") is not None:
        req_lw = float(req["min_line_width_pt"])
        fitz_lws = [
            float(d["width"])
            for d in drawings
            if d.get("color") is not None and d.get("width") is not None and float(d["width"]) > 0.0
        ]
        all_lws = fitz_lws + deep["stroked_widths_pt"]
        if all_lws:
            min_measured_lw = min(all_lws)
            lw_ok = min_measured_lw >= req_lw - 1e-4
            checks["min_line_width_pt"] = {
                "required": f">= {req['min_line_width_pt']}",
                "measured": _round_num(min_measured_lw, 4),
                "pass": lw_ok,
            }
        else:
            checks["min_line_width_pt"] = {
                "required": f">= {req['min_line_width_pt']}",
                "measured": None,
                "pass": has_vector_drawings,
            }

    if req.get("transparency_allowed") is False:
        issues = list(deep["transparency_issues"])
        for d in drawings:
            so = d.get("stroke_opacity")
            fo = d.get("fill_opacity")
            if d.get("color") is not None and so is not None and float(so) < 1.0 - 1e-4:
                issues.append(f"drawing stroke_opacity={float(so):.3g}")
                break
            if d.get("fill") is not None and fo is not None and float(fo) < 1.0 - 1e-4:
                issues.append(f"drawing fill_opacity={float(fo):.3g}")
                break
        checks["transparency"] = {
            "required": "none",
            "measured": "none" if not issues else "; ".join(sorted(set(issues))[:4]),
            "pass": len(issues) == 0,
        }

    if images_info and req.get("dpi") is not None:
        eff_dpis: list[float] = []
        for info in images_info:
            pw = float(info.get("width", 0))
            ph = float(info.get("height", 0))
            if pw <= 0 or ph <= 0:
                continue
            tr = info.get("transform")
            if tr and len(tr) >= 4:
                sx_in = math.hypot(float(tr[0]), float(tr[1])) / PT_PER_INCH
                sy_in = math.hypot(float(tr[2]), float(tr[3])) / PT_PER_INCH
            else:
                bbox = info.get("bbox", (0, 0, 0, 0))
                sx_in = abs(float(bbox[2]) - float(bbox[0])) / PT_PER_INCH
                sy_in = abs(float(bbox[3]) - float(bbox[1])) / PT_PER_INCH
            if sx_in > 1e-6 and sy_in > 1e-6:
                eff_dpis.append(min(pw / sx_in, ph / sy_in))
        if eff_dpis:
            min_eff = min(eff_dpis)
            req_dpi = float(req["dpi"])
            checks["dpi"] = {
                "required": f">= {req['dpi']}",
                "measured": _round_num(min_eff, 1),
                "pass": min_eff >= req_dpi - 0.5,
            }

    return checks


def _inspect_eps(file_path: Path, req: dict[str, Any]) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    actual_fmt = _detect_actual_format(file_path)
    text = file_path.read_bytes().decode("latin-1")
    lines = text.splitlines()

    page_comments = [ln for ln in lines if ln.startswith("%%Page:")]
    n_pages = len(page_comments) if page_comments else 1
    checks["format"] = {
        "required": "EPS",
        "measured": f"EPS ({n_pages} pages)" if (actual_fmt == "EPS" and n_pages != 1) else actual_fmt,
        "pass": actual_fmt == "EPS" and n_pages == 1,
    }

    bbox = None
    for prefix in ("%%HiResBoundingBox:", "%%BoundingBox:"):
        for ln in lines:
            if ln.startswith(prefix):
                parts = ln[len(prefix):].strip().split()
                if len(parts) == 4:
                    try:
                        bbox = tuple(float(p) for p in parts)
                        break
                    except ValueError:
                        pass
        if bbox is not None:
            break

    if bbox is not None:
        width_mm = (bbox[2] - bbox[0]) * MM_PER_INCH / PT_PER_INCH
        height_mm = (bbox[3] - bbox[1]) * MM_PER_INCH / PT_PER_INCH
    else:
        width_mm, height_mm = 0.0, 0.0

    req_w = float(req["width_mm"])
    checks["width_mm"] = {
        "required": req["width_mm"],
        "measured": _round_num(width_mm, 2),
        "pass": abs(width_mm - req_w) <= 0.5,
    }

    if req.get("max_height_mm") is not None:
        max_h = float(req["max_height_mm"])
        checks["height_mm"] = {
            "required": f"<= {req['max_height_mm']}",
            "measured": _round_num(height_mm, 2),
            "pass": height_mm <= max_h + 1e-4,
        }
    else:
        checks["height_mm"] = {
            "required": "any",
            "measured": _round_num(height_mm, 2),
            "pass": height_mm > 0,
        }

    # Strip comment lines, hex image payloads, and ASCII85 (~>) image payloads
    body_lines: list[str] = []
    in_image_hex = False
    in_image_a85 = False
    for ln in lines:
        s = ln.strip()
        if in_image_a85:
            if "~>" in s:
                in_image_a85 = False
            continue
        if in_image_hex:
            if s and all(c in "0123456789abcdefABCDEF" for c in s):
                continue
            in_image_hex = False
        if s.startswith("%"):
            continue
        body_lines.append(s)
        if re.search(r">>\s*image\b", s):
            in_image_a85 = True
        elif re.search(r"\b(colorimage|imagemask)\b", s) or re.search(r"\bimage$", s):
            in_image_hex = True

    body_text = "\n".join(body_lines)

    font_types = [int(m) for m in re.findall(r"/FontType\s+(\d+)\s+def", body_text)]
    has_definefont = bool(re.search(r"\bdefinefont\b", body_text))
    has_findfont = bool(re.search(r"\b(findfont|selectfont)\b", body_text))
    has_text_show = bool(
        re.search(r"\b(show|ashow|widthshow|awidthshow|kshow|xshow|yshow|xyshow|glyphshow)\b", body_text)
    )
    has_vector_ops = bool(re.search(r"\b(moveto|lineto|curveto|stroke|fill|m|l|c|ce)\b", body_text))

    if req.get("fonts") is not None:
        req_mode = str(req["fonts"]).lower()
        type3_present = 3 in font_types
        embedded_good = [ft for ft in font_types if ft in (1, 42)]
        if req_mode == "embed":
            ok = len(embedded_good) > 0 and not type3_present and has_definefont and has_text_show
            if ok:
                measured_str = f"embed ({len(embedded_good)} embedded FontType {sorted(set(embedded_good))})"
            elif type3_present:
                measured_str = "Type3 font detected"
            elif not embedded_good:
                measured_str = "no embedded fonts"
            else:
                measured_str = "no text show operators"
            checks["fonts"] = {"required": "embed", "measured": measured_str, "pass": ok}
        elif req_mode == "outline":
            ok = (
                len(font_types) == 0
                and not has_definefont
                and not has_findfont
                and not has_text_show
                and has_vector_ops
            )
            if ok:
                measured_str = "outline (0 fonts, 0 text ops)"
            else:
                measured_str = f"fonts={font_types}, findfont={has_findfont}, text_show={has_text_show}"
            checks["fonts"] = {"required": "outline", "measured": measured_str, "pass": ok}

    if req.get("min_line_width_pt") is not None:
        req_lw = float(req["min_line_width_pt"])
        stroked_lws: list[float] = []
        state_stack: list[tuple[float, float]] = []
        cur_lw = 1.0
        cur_scale = 1.0
        for ln in body_lines:
            tokens = ln.split()
            for i, tok in enumerate(tokens):
                if tok == "gsave":
                    state_stack.append((cur_lw, cur_scale))
                elif tok == "grestore":
                    if state_stack:
                        cur_lw, cur_scale = state_stack.pop()
                elif tok == "setlinewidth" and i >= 1:
                    try:
                        cur_lw = float(tokens[i - 1])
                    except ValueError:
                        pass
                elif tok == "scale" and i >= 2:
                    try:
                        sx = abs(float(tokens[i - 2]))
                        sy = abs(float(tokens[i - 1]))
                        cur_scale *= min(sx, sy)
                    except ValueError:
                        pass
                elif tok == "stroke":
                    eff = cur_lw * cur_scale
                    if eff > 0.0:
                        stroked_lws.append(eff)
        if stroked_lws:
            min_measured = min(stroked_lws)
            checks["min_line_width_pt"] = {
                "required": f">= {req['min_line_width_pt']}",
                "measured": _round_num(min_measured, 4),
                "pass": min_measured >= req_lw - 1e-4,
            }
        else:
            checks["min_line_width_pt"] = {
                "required": f">= {req['min_line_width_pt']}",
                "measured": None,
                "pass": has_vector_ops,
            }

    if req.get("transparency_allowed") is False:
        trans_hits = re.findall(
            r"(\.setopacityalpha|\.setshapealpha|SetTransparency|alphaimage|/ca\b|/CA\b)",
            body_text,
        )
        checks["transparency"] = {
            "required": "none",
            "measured": "none" if not trans_hits else ", ".join(sorted(set(trans_hits))),
            "pass": len(trans_hits) == 0,
        }

    # Embedded raster bitmap effective DPI in EPS (supports both hex colorimage and PS3 image dict)
    if req.get("dpi") is not None and re.search(r"\b(colorimage|image)\b", body_text):
        eff_dpis: list[float] = []
        last_scale: tuple[float, float] | None = None
        for idx, ln in enumerate(body_lines):
            m_sc = re.match(r"^([+-]?\d*\.?\d+)\s+([+-]?\d*\.?\d+)\s+scale$", ln)
            if m_sc:
                last_scale = (abs(float(m_sc.group(1))), abs(float(m_sc.group(2))))
                continue
            # Form 1: Matplotlib hex colorimage: `W H 8 [ W 0 0 -H 0 H ]`
            m_img = re.match(r"^(\d+)\s+(\d+)\s+(\d+)\s+\[", ln)
            if m_img and last_scale is not None:
                lookahead = "\n".join(body_lines[idx : idx + 6])
                if re.search(r"\b(colorimage|image)\b", lookahead):
                    pw, ph = float(m_img.group(1)), float(m_img.group(2))
                    sx_in = last_scale[0] / PT_PER_INCH
                    sy_in = last_scale[1] / PT_PER_INCH
                    if sx_in > 1e-6 and sy_in > 1e-6:
                        eff_dpis.append(min(pw / sx_in, ph / sy_in))
                continue
            # Form 2: PostScript Level 3 image dict: `<< /ImageType 1 /Width W /Height H ... >> image`
            if ln == "<<" and last_scale is not None:
                block = "\n".join(body_lines[idx : idx + 12])
                if re.search(r">>\s*image\b", block):
                    mw = re.search(r"/Width\s+(\d+)", block)
                    mh = re.search(r"/Height\s+(\d+)", block)
                    if mw and mh:
                        pw, ph = float(mw.group(1)), float(mh.group(1))
                        sx_in = last_scale[0] / PT_PER_INCH
                        sy_in = last_scale[1] / PT_PER_INCH
                        if sx_in > 1e-6 and sy_in > 1e-6:
                            eff_dpis.append(min(pw / sx_in, ph / sy_in))
        if eff_dpis:
            min_eff = min(eff_dpis)
            req_dpi = float(req["dpi"])
            checks["dpi"] = {
                "required": f">= {req['dpi']}",
                "measured": _round_num(min_eff, 1),
                "pass": min_eff >= req_dpi - 0.5,
            }

    return checks


def run_preflight(file_path: str | Path, req: dict[str, Any]) -> dict[str, Any]:
    """Independently measure the exported artwork file on disk and build preflight.json dict."""
    path = Path(file_path)
    req_fmt = str(req["format"]).upper()

    if not path.exists():
        return {
            "file": req.get("file_name", path.name),
            "checks": {
                "format": {"required": req_fmt, "measured": "MISSING", "pass": False},
            },
            "all_pass": False,
        }

    actual_fmt = _detect_actual_format(path)
    if req_fmt == "TIFF" and actual_fmt == "TIFF":
        checks = _inspect_tiff(path, req)
    elif req_fmt == "PDF" and actual_fmt == "PDF":
        checks = _inspect_pdf(path, req)
    elif req_fmt == "EPS" and actual_fmt == "EPS":
        checks = _inspect_eps(path, req)
    else:
        checks = {
            "format": {"required": req_fmt, "measured": actual_fmt, "pass": False},
            "width_mm": {"required": req.get("width_mm"), "measured": None, "pass": False},
            "height_mm": {"required": f"<= {req.get('max_height_mm')}", "measured": None, "pass": False},
        }

    size_mb = path.stat().st_size / BYTES_PER_MB
    max_mb = req.get("max_file_size_mb")
    if max_mb is not None:
        checks["file_size_mb"] = {
            "required": f"<= {max_mb}",
            "measured": _round_num(size_mb, 4),
            "pass": size_mb <= float(max_mb),
        }
    else:
        checks["file_size_mb"] = {
            "required": "any",
            "measured": _round_num(size_mb, 4),
            "pass": size_mb > 0,
        }

    all_pass = all(bool(entry.get("pass")) for entry in checks.values())
    return {
        "file": req.get("file_name", path.name),
        "checks": checks,
        "all_pass": all_pass,
    }


# ---------------------------------------------------------------------------
# Dynamic plotting script loader & main orchestration
# ---------------------------------------------------------------------------

def _load_figure_from_script(script_path: Path) -> matplotlib.figure.Figure:
    script_abs = Path(script_path).resolve()
    script_dir = str(script_abs.parent)
    prev_cwd = os.getcwd()
    inserted = False
    mod_name = "_user_plot_module"
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
        inserted = True
    try:
        os.chdir(script_dir)
        spec = importlib.util.spec_from_file_location(mod_name, str(script_abs))
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Cannot load plotting script: {script_abs}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        if not hasattr(mod, "make_figure") or not callable(mod.make_figure):
            raise RuntimeError(f"Plotting script {script_abs} must define a callable make_figure()")
        fig = mod.make_figure()
        if not isinstance(fig, matplotlib.figure.Figure):
            raise TypeError(f"make_figure() must return a matplotlib.figure.Figure, got {type(fig).__name__}")
        return fig
    finally:
        sys.modules.pop(mod_name, None)
        os.chdir(prev_cwd)
        if inserted and script_dir in sys.path:
            sys.path.remove(script_dir)


def export_artwork(
    req_path: str | Path,
    script_path: str | Path,
    out_dir: str | Path,
) -> tuple[Path, Path, dict[str, Any]]:
    req_file = Path(req_path).resolve()
    plot_file = Path(script_path).resolve()
    output_dir = Path(out_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    req = json.loads(req_file.read_text(encoding="utf-8"))
    fmt = str(req["format"]).upper()
    out_artwork = output_dir / req["file_name"]
    out_preflight = output_dir / "preflight.json"

    orig_rc = matplotlib.rcParams.copy()
    fig = None
    try:
        fig = _load_figure_from_script(plot_file)

        # 1. Resize to exact width_mm & reflow legends/titles/axes to guarantee zero clipping
        dpi_floor = int(round(float(req["dpi"]))) if (fmt == "TIFF" and req.get("dpi")) else None
        fit_figure_to_target(
            fig,
            width_mm=float(req["width_mm"]),
            max_height_mm=float(req["max_height_mm"]) if req.get("max_height_mm") is not None else None,
            fmt=fmt,
            dpi_for_pixel_floor=dpi_floor,
        )

        # 2. For vector formats, flatten transparency at artist level (TIFF composites natively in Agg)
        if fmt in ("PDF", "EPS") and req.get("transparency_allowed") is False:
            flatten_figure_transparency(fig)

        # 3. Enforce minimum line width for vector formats
        if fmt in ("PDF", "EPS") and req.get("min_line_width_pt") is not None:
            enforce_min_line_width(fig, float(req["min_line_width_pt"]))

        # 4. Export according to target format
        if fmt == "TIFF":
            _export_tiff(fig, out_artwork, req)
        elif fmt in ("PDF", "EPS"):
            _export_vector(fig, out_artwork, req)
        else:
            raise ValueError(f"Unsupported format: {fmt}")
    finally:
        if fig is not None:
            plt.close(fig)
        plt.close("all")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            matplotlib.rcParams.update(orig_rc)

    # 5. Independently inspect the real file on disk
    report = run_preflight(out_artwork, req)
    out_preflight.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return out_artwork, out_preflight, report


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 3:
        print(
            "Usage: python export_artwork.py <requirements.json> <plot_script.py> <output_dir>",
            file=sys.stderr,
        )
        return 2

    req_path, script_path, out_dir = args
    out_artwork, out_preflight, report = export_artwork(req_path, script_path, out_dir)
    status = "PASS" if report["all_pass"] else "FAIL"
    print(f"[{status}] Exported {out_artwork} -> {out_preflight}")
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
