#!/usr/bin/env python3
"""Generate publication-ready biological sample count and error bar plots.

CLI usage:
    python make_plot.py <raw.csv> <design.json> <output_dir>

Outputs inside <output_dir>:
    - figure.svg  (editable text via svg.fonttype='none', Arial, 6-8 pt, exact width_cm)
    - figure.png  (600 dpi)
    - caption.txt (English figure caption matching statistical definitions)
"""

from __future__ import annotations

import csv
import json
import math
import os
import re
import sys
import textwrap
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")

from matplotlib import font_manager
import matplotlib.pyplot as plt
from matplotlib.ticker import (
    FixedLocator,
    FuncFormatter,
    LogFormatterSciNotation,
    LogLocator,
    MaxNLocator,
    NullFormatter,
)
import numpy as np
from scipy import stats


MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", ".", "-", "--", "#n/a"}

# Colorblind-safe Okabe-Ito / publication palette (up to 8 groups)
GROUP_PALETTE = [
    "#3B7EA1",  # slate blue
    "#D95F02",  # vermilion
    "#1B9E77",  # teal
    "#7570B3",  # muted purple
    "#E6AB02",  # ochre
    "#A6761D",  # warm brown
    "#66A61E",  # olive green
    "#E7298A",  # magenta
]


@dataclass
class GroupSummary:
    name: str
    units: List[str]
    unit_values: List[float]  # plotted y values in original scale
    n: int
    center: float
    err_low: float
    err_high: float


@dataclass
class PreparedData:
    groups: List[GroupSummary]
    paired: bool
    paired_units: List[str]  # ordered complete unit IDs when paired=True
    paired_series: Dict[str, List[float]]  # unit_id -> [y_g0, y_g1, ...]
    scale: str  # "linear" or "log"
    error_bar: str  # "SD", "SEM", or "CI95"
    y_label: str
    unit_name: str
    width_cm: float
    has_technical: bool


def _is_missing_value(raw: Optional[str]) -> bool:
    if raw is None:
        return True
    return raw.strip().lower() in MISSING_TOKENS


def _is_missing_unit(raw: Optional[str]) -> bool:
    if raw is None:
        return True
    s = raw.strip()
    return s == "" or s.lower() in {"na", "n/a", "nan", "null"}


def _resolve_column(fieldnames: Sequence[str], target: str) -> str:
    if target in fieldnames:
        return target
    stripped_target = target.strip()
    for name in fieldnames:
        if name.strip() == stripped_target:
            return name
    raise KeyError(f"Column {target!r} not found in CSV headers: {list(fieldnames)}")


def load_and_prepare(csv_path: str, design_path: str) -> PreparedData:
    with open(design_path, "r", encoding="utf-8-sig") as fh:
        design = json.load(fh)

    cols = design["columns"]
    col_group_req = str(cols["group"])
    col_unit_req = str(cols["unit"])
    col_tech_req = cols.get("technical")
    has_technical = col_tech_req is not None and str(col_tech_req).strip() != ""
    col_val_req = str(cols["value"])

    target_groups = [str(g).strip() for g in design["groups"]]
    target_group_set = set(target_groups)

    paired = bool(design.get("paired", False))
    raw_eb = str(design["error_bar"]).strip().upper().replace(" ", "")
    eb_aliases = {
        "SD": "SD",
        "STD": "SD",
        "SEM": "SEM",
        "SE": "SEM",
        "CI95": "CI95",
        "95%CI": "CI95",
        "95CI": "CI95",
        "CI": "CI95",
    }
    if raw_eb not in eb_aliases:
        raise ValueError(f"Unsupported error_bar: {design['error_bar']!r}")
    error_bar = eb_aliases[raw_eb]

    scale = str(design["scale"]).strip().lower()
    if scale not in {"linear", "log"}:
        raise ValueError(f"Unsupported scale: {scale!r}")

    y_label = str(design["y_label"])
    unit_name = str(design["unit_name"]).strip()
    width_cm = float(design["width_cm"])

    # Collect valid measurements grouped by (group, unit), preserving encounter order
    raw_buckets: Dict[Tuple[str, str], List[float]] = defaultdict(list)
    group_unit_order: Dict[str, List[str]] = {g: [] for g in target_groups}
    group_unit_seen: Dict[str, set] = {g: set() for g in target_groups}
    global_unit_order: List[str] = []
    global_unit_seen: set = set()

    with open(csv_path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row.")
        col_group = _resolve_column(reader.fieldnames, col_group_req)
        col_unit = _resolve_column(reader.fieldnames, col_unit_req)
        col_val = _resolve_column(reader.fieldnames, col_val_req)

        for row in reader:
            raw_g = row.get(col_group)
            if raw_g is None:
                continue
            g_str = raw_g.strip()
            if g_str not in target_group_set:
                continue

            raw_u = row.get(col_unit)
            if _is_missing_unit(raw_u):
                continue
            u_str = raw_u.strip()

            raw_v = row.get(col_val)
            if _is_missing_value(raw_v):
                continue
            try:
                val = float(raw_v.strip())
            except ValueError:
                continue
            if not math.isfinite(val):
                continue
            if scale == "log" and val <= 0.0:
                continue

            raw_buckets[(g_str, u_str)].append(val)
            if u_str not in group_unit_seen[g_str]:
                group_unit_seen[g_str].add(u_str)
                group_unit_order[g_str].append(u_str)
            if u_str not in global_unit_seen:
                global_unit_seen.add(u_str)
                global_unit_order.append(u_str)

    # Aggregate technical replicates per biological unit
    # Linear: arithmetic mean per biological unit.
    # Log: transform raw values with log10 first, then arithmetic mean in log10 space.
    unit_stat_val: Dict[Tuple[str, str], float] = {}
    for key, vals in raw_buckets.items():
        if scale == "linear":
            unit_stat_val[key] = float(np.mean(np.asarray(vals, dtype=float)))
        else:
            log_vals = np.log10(np.asarray(vals, dtype=float))
            unit_stat_val[key] = float(np.mean(log_vals))

    # Paired design: keep only units with valid data in EVERY target group (listwise exclusion)
    paired_units: List[str] = []
    paired_series: Dict[str, List[float]] = {}
    if paired:
        paired_units = [
            u
            for u in global_unit_order
            if all((g, u) in unit_stat_val for g in target_groups)
        ]
        for u in paired_units:
            if scale == "linear":
                paired_series[u] = [unit_stat_val[(g, u)] for g in target_groups]
            else:
                paired_series[u] = [10.0 ** unit_stat_val[(g, u)] for g in target_groups]

    summaries: List[GroupSummary] = []
    for g in target_groups:
        if paired:
            units = list(paired_units)
        else:
            units = [u for u in group_unit_order[g] if (g, u) in unit_stat_val]

        stat_vals = np.asarray([unit_stat_val[(g, u)] for u in units], dtype=float)
        n = len(units)
        if n == 0:
            raise ValueError(f"Group {g!r} has 0 valid biological units after filtering.")

        mu = float(np.mean(stat_vals))
        if n >= 2:
            sd = float(np.std(stat_vals, ddof=1))
            sem = sd / math.sqrt(n)
            if error_bar == "SD":
                err_half = sd
            elif error_bar == "SEM":
                err_half = sem
            else:  # CI95
                t_crit = float(stats.t.ppf(0.975, df=n - 1))
                err_half = t_crit * sem
        else:
            err_half = 0.0

        if scale == "linear":
            plotted_vals = [float(v) for v in stat_vals]
            center = mu
            err_low = mu - err_half
            err_high = mu + err_half
        else:
            plotted_vals = [float(10.0 ** v) for v in stat_vals]
            center = float(10.0 ** mu)
            err_low = float(10.0 ** (mu - err_half))
            err_high = float(10.0 ** (mu + err_half))

        summaries.append(
            GroupSummary(
                name=g,
                units=units,
                unit_values=plotted_vals,
                n=n,
                center=center,
                err_low=err_low,
                err_high=err_high,
            )
        )

    return PreparedData(
        groups=summaries,
        paired=paired,
        paired_units=paired_units,
        paired_series=paired_series,
        scale=scale,
        error_bar=error_bar,
        y_label=y_label,
        unit_name=unit_name,
        width_cm=width_cm,
        has_technical=has_technical,
    )


def _sanitize_gid(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_")
    return cleaned if cleaned else "unit"


def _compute_beeswarm_offsets(
    y_vals: Sequence[float],
    scale: str,
    y_lo: float,
    y_hi: float,
    max_jitter: float,
    min_y_frac: float = 0.055,
) -> List[float]:
    """Deterministic symmetric horizontal offsets separating nearby y-values."""
    n = len(y_vals)
    if n <= 1:
        return [0.0] * n

    if scale == "log":
        y_norm = [math.log10(v) for v in y_vals]
        span = max(math.log10(y_hi) - math.log10(y_lo), 1e-9)
    else:
        y_norm = [float(v) for v in y_vals]
        span = max(y_hi - y_lo, 1e-9)

    thresh = min_y_frac * span
    order = sorted(range(n), key=lambda idx: y_norm[idx])
    offsets = [0.0] * n

    clusters: List[List[int]] = []
    cur_cluster: List[int] = [order[0]]
    for idx in order[1:]:
        if y_norm[idx] - y_norm[cur_cluster[-1]] <= thresh:
            cur_cluster.append(idx)
        else:
            clusters.append(cur_cluster)
            cur_cluster = [idx]
    clusters.append(cur_cluster)

    for cluster in clusters:
        m = len(cluster)
        if m == 1:
            offsets[cluster[0]] = 0.0
            continue
        step = min(max_jitter * 0.65, (2.0 * max_jitter) / max(m - 1, 1))
        slots = [((k - (m - 1) / 2.0) * step) for k in range(m)]
        for idx, dx in zip(cluster, slots):
            offsets[idx] = max(-max_jitter, min(max_jitter, dx))

    return offsets


def _compute_y_limits_and_ticks(data: PreparedData) -> Tuple[float, float, Optional[List[float]], bool]:
    """Return (y_lo, y_hi, explicit_major_ticks_or_None, use_sci_log_formatter)."""
    all_y: List[float] = []
    for gs in data.groups:
        all_y.extend(gs.unit_values)
        all_y.extend([gs.center, gs.err_low, gs.err_high])

    if data.scale == "linear":
        y_min = min(all_y)
        y_max = max(all_y)
        span = y_max - y_min
        if span <= 0.0:
            span = max(abs(y_max) * 0.25, 1.0)
        pad_top = 0.14 * span
        pad_bot = 0.11 * span
        y_hi = y_max + pad_top
        # Anchor at 0 only when positive values clear the bottom spine safely before margin freeze
        if y_min >= 0.08 * span and y_min <= 0.45 * span:
            y_lo = 0.0
        else:
            y_lo = y_min - pad_bot
        return y_lo, y_hi, None, False

    # Log scale: guarantee >= 3 clearly spaced labeled major ticks so axis scale is unambiguous
    log_vals = [math.log10(v) for v in all_y if v > 0.0]
    l_min = min(log_vals)
    l_max = max(log_vals)
    l_span = l_max - l_min
    if l_span <= 0.0:
        l_span = 1.0

    pad_lo = max(0.14 * l_span, 0.18)
    pad_hi = max(0.14 * l_span, 0.18)
    lim_l_lo = l_min - pad_lo
    lim_l_hi = l_max + pad_hi
    y_lo = 10.0 ** lim_l_lo
    y_hi = 10.0 ** lim_l_hi

    k_min = math.ceil(lim_l_lo)
    k_max = math.floor(lim_l_hi)
    n_decades = k_max - k_min + 1

    if n_decades >= 3:
        step = 1
        if n_decades > 6:
            step = math.ceil((n_decades - 1) / 4)
        ticks = [10.0 ** k for k in range(k_min, k_max + 1, step)]
        if len(ticks) < 3:
            ticks = [10.0 ** k_min, 10.0 ** ((k_min + k_max) // 2), 10.0 ** k_max]
        return y_lo, y_hi, ticks, True

    # Narrow log range (< 3 integer decades inside limits): pick clean 1-2-5 ticks (>= 3 ticks)
    base_lo = math.floor(lim_l_lo) - 1
    base_hi = math.ceil(lim_l_hi) + 1
    all_125 = [
        mult * (10.0 ** exp)
        for exp in range(base_lo, base_hi + 1)
        for mult in (1.0, 2.0, 5.0)
    ]
    candidates = [v for v in all_125 if y_lo <= v <= y_hi]

    if len(candidates) < 3:
        # Try 1-2-3-5 grid if very narrow range (< 0.5 decade)
        all_1235 = [
            mult * (10.0 ** exp)
            for exp in range(base_lo, base_hi + 1)
            for mult in (1.0, 1.5, 2.0, 3.0, 5.0, 7.0)
        ]
        candidates = [v for v in all_1235 if y_lo <= v <= y_hi]

    if len(candidates) < 3:
        below = [c for c in all_125 if c < y_lo]
        above = [c for c in all_125 if c > y_hi]
        if below:
            y_lo = below[-1] * 0.92
            candidates.insert(0, below[-1])
        if above and len(candidates) < 3:
            y_hi = above[0] * 1.08
            candidates.append(above[0])

    # Thin out if > 6 ticks so labels never crowd vertically
    if len(candidates) > 6:
        # Prefer powers of 10 and 3x10^k (half-decade) first
        all_13 = [
            mult * (10.0 ** exp)
            for exp in range(base_lo, base_hi + 1)
            for mult in (1.0, 3.0)
            if y_lo <= mult * (10.0 ** exp) <= y_hi
        ]
        if 3 <= len(all_13) <= 6:
            candidates = all_13
        else:
            idx = np.linspace(0, len(candidates) - 1, 5).round().astype(int)
            candidates = sorted({candidates[i] for i in idx})

    return y_lo, y_hi, candidates, False


def _format_plain_number(val: float, _pos=None) -> str:
    if abs(val) < 1e-12:
        return "0"
    av = abs(val)
    if av >= 1e6 or av < 1e-3:
        s = f"{val:.4e}"
        mant, exp = s.split("e")
        mant = mant.rstrip("0").rstrip(".")
        exp_i = int(exp)
        return f"{mant}e{exp_i}"
    s = f"{val:.6f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def _resolve_mathtext_font() -> str:
    """Return 'Arial' if installed, else best available sans-serif metric match."""
    for candidate in ("Arial", "Liberation Sans", "DejaVu Sans"):
        try:
            font_manager.findfont(candidate, fallback_to_default=False)
            return candidate
        except ValueError:
            continue
    return "DejaVu Sans"


def _configure_matplotlib_style() -> None:
    mt_font = _resolve_mathtext_font()
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["path.simplify"] = False
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["Arial", "Liberation Sans", "DejaVu Sans"]
    plt.rcParams["mathtext.fontset"] = "custom"
    plt.rcParams["mathtext.rm"] = mt_font
    plt.rcParams["mathtext.it"] = f"{mt_font}:italic"
    plt.rcParams["mathtext.bf"] = f"{mt_font}:bold"
    plt.rcParams["mathtext.default"] = "regular"
    plt.rcParams["axes.unicode_minus"] = False


def _ensure_arial_in_svg(svg_path: str) -> None:
    """Ensure every SVG CSS font-family declaration lists 'Arial' first (Linux mathtext safety)."""
    with open(svg_path, "r", encoding="utf-8") as fh:
        content = fh.read()

    def _fix_ff(match: re.Match) -> str:
        val = match.group(1)
        if "arial" in val.lower():
            return match.group(0)
        return f"font-family: 'Arial', {val}"

    def _fix_font_shorthand(match: re.Match) -> str:
        prefix, val = match.group(1), match.group(2)
        if "arial" in val.lower():
            return match.group(0)
        return f"{prefix}'Arial', {val}"

    fixed = re.sub(r"font-family:\s*([^;\"]+)", _fix_ff, content)
    fixed = re.sub(
        r"(font:\s*(?:[a-z]+\s+)*[0-9.]+(?:px|pt)\s+)([^;\"]+)",
        _fix_font_shorthand,
        fixed,
    )
    if fixed != content:
        with open(svg_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(fixed)


def _visible_ytick_artists(ax, y_lo: float, y_hi: float):
    """Return ONLY major y-tick text artists whose tick lies inside [y_lo, y_hi]."""
    if ax.get_yscale() == "log":
        lo_b = y_lo * (1.0 - 1e-6)
        hi_b = y_hi * (1.0 + 1e-6)
    else:
        eps = max((y_hi - y_lo) * 1e-6, 1e-12)
        lo_b = y_lo - eps
        hi_b = y_hi + eps
    visible = []
    for loc, artist in zip(ax.get_yticks(), ax.get_yticklabels()):
        if not artist.get_text():
            continue
        if lo_b <= loc <= hi_b:
            visible.append(artist)
    return visible


def _bboxes_overlap(b1, b2, pad: float = 1.0) -> bool:
    return not (
        b1.x1 + pad <= b2.x0
        or b2.x1 + pad <= b1.x0
        or b1.y1 + pad <= b2.y0
        or b2.y1 + pad <= b1.y0
    )


def _wrap_text(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    return textwrap.fill(text, width=width, break_long_words=True, break_on_hyphens=True)


def _build_and_layout_figure(data: PreparedData) -> plt.Figure:
    _configure_matplotlib_style()

    n_groups = len(data.groups)
    width_cm = data.width_cm
    width_in = width_cm / 2.54

    y_lo, y_hi, major_ticks, use_sci_log = _compute_y_limits_and_ticks(data)

    # Candidate x-tick presentation strategies:
    # Prefer horizontal single-line verbatim, then vertical (rot=90) single-line verbatim so
    # strict AABB non-overlap holds with zero multiline <text> node splitting.
    # (rotation, ha, fontsize, wrap_width_or_None, height_cm)
    candidates: List[Tuple[float, str, float, Optional[int], float]] = [
        (0, "center", 7.0, None, 6.4),
        (0, "center", 6.5, None, 6.4),
        (0, "center", 6.0, None, 6.4),
        (90, "center", 7.0, None, 7.2),
        (90, "center", 6.5, None, 7.6),
        (90, "center", 6.0, None, 7.8),
    ]

    # Pre-estimate available slot width in pt to prune obviously impossible horizontal / n-label trials
    est_slot_pt = (width_in * 72.0 * 0.76) / max(n_groups, 1)
    max_lbl_len = max(len(gs.name) for gs in data.groups)
    max_n_len = max(len(f"n = {gs.n}") for gs in data.groups)

    all_n_options = [
        (7.0, 7.0 if width_cm >= 6.5 else 6.5, False),
        (6.5, 6.5, False),
        (6.0, 6.0, False),
        (6.0, 6.0, True),
    ]
    n_layout_options = [
        opt
        for opt in all_n_options
        if opt[2] or (max_n_len * opt[0] * 0.56 <= est_slot_pt * 1.15)
    ]
    if not n_layout_options:
        n_layout_options = [(6.0, 6.0, True)]

    best_fig: Optional[plt.Figure] = None
    best_score: Optional[Tuple[int, float]] = None

    for rot, ha, xtick_fs, wrap_w, height_cm in candidates:
        if rot == 0 and wrap_w is None and max_lbl_len * xtick_fs * 0.50 > est_slot_pt * 1.25:
            continue

        height_cm = min(height_cm, 7.8)
        height_in = height_cm / 2.54

        for n_fs, ytick_fs, stagger_n in n_layout_options:
            fig, ax = plt.subplots(figsize=(width_in, height_in), dpi=150)
            fig.patch.set_facecolor("white")
            ax.set_facecolor("white")

            x_positions = np.arange(n_groups, dtype=float)
            x_pad = 0.55 if n_groups <= 4 else 0.48
            ax.set_xlim(-x_pad, n_groups - 1 + x_pad)
            if data.scale == "log":
                ax.set_yscale("log")
            cur_y_lo, cur_y_hi = y_lo, y_hi
            ax.set_ylim(cur_y_lo, cur_y_hi)

            # Configure Y ticks
            if data.scale == "log":
                if major_ticks is not None:
                    ax.yaxis.set_major_locator(FixedLocator(major_ticks))
                else:
                    ax.yaxis.set_major_locator(LogLocator(base=10.0))
                if use_sci_log:
                    ax.yaxis.set_major_formatter(LogFormatterSciNotation(base=10.0))
                else:
                    ax.yaxis.set_major_formatter(FuncFormatter(_format_plain_number))
                ax.yaxis.set_minor_locator(LogLocator(base=10.0, subs=np.arange(2, 10) * 0.1))
                ax.yaxis.set_minor_formatter(NullFormatter())
            else:
                ax.yaxis.set_major_locator(MaxNLocator(nbins=5, min_n_ticks=3))
                ax.yaxis.set_major_formatter(FuncFormatter(_format_plain_number))

            ax.tick_params(
                axis="y", which="major", labelsize=ytick_fs, width=0.75, length=3.0, direction="out", colors="#1A1A1A"
            )
            ax.tick_params(
                axis="y", which="minor", width=0.5, length=1.8, direction="out", colors="#555555"
            )
            ax.tick_params(
                axis="x", which="major", labelsize=xtick_fs, width=0.75, length=3.0, direction="out", colors="#1A1A1A"
            )

            # Spines
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_linewidth(0.75)
            ax.spines["bottom"].set_linewidth(0.75)
            ax.spines["left"].set_color("#1A1A1A")
            ax.spines["bottom"].set_color("#1A1A1A")

            # Compute deterministic point x-coordinates for each group
            max_jitter = 0.08 if data.paired else (0.20 if n_groups <= 4 else 0.16)
            point_coords: Dict[Tuple[int, str], Tuple[float, float]] = {}
            group_xs_ys: List[Tuple[List[float], List[float]]] = []

            for g_idx, gs in enumerate(data.groups):
                offsets = _compute_beeswarm_offsets(
                    gs.unit_values,
                    data.scale,
                    cur_y_lo,
                    cur_y_hi,
                    max_jitter=max_jitter,
                    min_y_frac=0.05 if not data.paired else 0.035,
                )
                xs = [float(x_positions[g_idx] + dx) for dx in offsets]
                ys = list(gs.unit_values)
                group_xs_ys.append((xs, ys))
                for u, px, py in zip(gs.units, xs, ys):
                    point_coords[(g_idx, u)] = (px, py)

            # 1. Paired lines (behind points), exact vertices matching scatter points
            if data.paired:
                used_pair_gids = set()
                for u_idx, u in enumerate(data.paired_units):
                    uxs = [point_coords[(g_idx, u)][0] for g_idx in range(n_groups)]
                    uys = [point_coords[(g_idx, u)][1] for g_idx in range(n_groups)]
                    base_gid = f"pair-{_sanitize_gid(u)}"
                    pair_gid = base_gid
                    if pair_gid in used_pair_gids:
                        pair_gid = f"{base_gid}-{u_idx + 1}"
                    used_pair_gids.add(pair_gid)
                    ax.plot(
                        uxs,
                        uys,
                        color="#7F8C8D",
                        linewidth=0.75,
                        alpha=0.72,
                        zorder=2,
                        gid=pair_gid,
                    )

            # 2. Individual biological unit points per group
            marker_size = 18.0 if n_groups <= 4 and width_cm >= 7.0 else 14.0
            marker_radius_pt = math.sqrt(marker_size / math.pi) + 0.3
            for g_idx, gs in enumerate(data.groups):
                xs, ys = group_xs_ys[g_idx]
                color = GROUP_PALETTE[g_idx % len(GROUP_PALETTE)]
                ax.scatter(
                    xs,
                    ys,
                    s=marker_size,
                    color=color,
                    edgecolors="#FFFFFF",
                    linewidths=0.45,
                    alpha=0.85,
                    zorder=3,
                    gid=f"pts-{g_idx + 1}",
                )

            # 3. Error bars (vertical line) and Mean bars (short horizontal line)
            mean_hw = 0.20 if n_groups <= 4 else 0.17
            for g_idx, gs in enumerate(data.groups):
                gx = float(x_positions[g_idx])
                ax.plot(
                    [gx, gx],
                    [gs.err_low, gs.err_high],
                    color="#1A1A1A",
                    linewidth=1.15,
                    solid_capstyle="butt",
                    zorder=4,
                    gid=f"err-{g_idx + 1}",
                )
                ax.plot(
                    [gx - mean_hw, gx + mean_hw],
                    [gs.center, gs.center],
                    color="#1A1A1A",
                    linewidth=1.65,
                    solid_capstyle="butt",
                    zorder=5,
                    gid=f"mean-{g_idx + 1}",
                )

            # X tick labels
            ax.set_xticks(x_positions)
            x_labels = [
                _wrap_text(gs.name, wrap_w) if wrap_w is not None else gs.name
                for gs in data.groups
            ]
            if rot == 0:
                ax.set_xticklabels(x_labels, fontsize=xtick_fs, ha="center", va="top")
            elif rot == 90:
                ax.set_xticklabels(x_labels, fontsize=xtick_fs, rotation=90, ha="center", va="top")
            else:
                ax.set_xticklabels(
                    x_labels,
                    fontsize=xtick_fs,
                    rotation=rot,
                    ha=ha,
                    va="top",
                    rotation_mode="anchor",
                )

            # Y axis label (keep verbatim on single line unless truly impossible at 6 pt)
            ylabel_fs = 7.5 if width_cm >= 6.8 else 7.0
            ylabel_text = data.y_label
            ylabel_artist = ax.set_ylabel(ylabel_text, fontsize=ylabel_fs, labelpad=3.5, color="#1A1A1A")

            # Sample size annotations cleanly above each group (stagger height updated dynamically in pt)
            n_artists = []
            for g_idx, gs in enumerate(data.groups):
                t = ax.text(
                    float(x_positions[g_idx]),
                    1.03,
                    f"n = {gs.n}",
                    transform=ax.get_xaxis_transform(),
                    ha="center",
                    va="bottom",
                    fontsize=n_fs,
                    color="#1A1A1A",
                )
                n_artists.append(t)

            # Iteratively refine margins using exact rendered bounding boxes of VISIBLE artists
            left = 0.22 if width_cm < 6.5 else 0.19
            right = 0.96
            bottom = 0.34 if rot == 90 else 0.20
            top = 0.84 if stagger_n else 0.89
            fig.subplots_adjust(left=left, right=right, bottom=bottom, top=top)

            fig_w_px = width_in * fig.dpi
            fig_h_px = height_in * fig.dpi
            pt_to_px = fig.dpi / 72.0
            pad_px = 4.0 * pt_to_px  # 4 pt safety margin from canvas edge

            def _update_n_vertical_positions(renderer_now) -> None:
                ax_bb_cur = ax.get_window_extent(renderer=renderer_now)
                ax_h = max(ax_bb_cur.height, 20.0)
                base_y = 1.0 + (2.5 * pt_to_px) / ax_h
                if stagger_n:
                    n_row_h = max(
                        max((t.get_window_extent(renderer=renderer_now).height for t in n_artists), default=n_fs * pt_to_px),
                        n_fs * 1.45 * pt_to_px,
                    )
                    stagger_y = base_y + (n_row_h + 3.2 * pt_to_px) / ax_h
                else:
                    stagger_y = base_y
                for idx_n, t_n in enumerate(n_artists):
                    t_n.set_y(base_y if (not stagger_n or idx_n % 2 == 0) else stagger_y)

            def _refine_margins(max_iters: int) -> None:
                nonlocal left, right, bottom, top, ylabel_fs, ylabel_text
                for it_idx in range(max_iters):
                    fig.canvas.draw()
                    renderer_loc = fig.canvas.get_renderer()
                    if it_idx == 0 or stagger_n:
                        prev_ys = [t_n.get_position()[1] for t_n in n_artists]
                        _update_n_vertical_positions(renderer_loc)
                        if any(abs(t_n.get_position()[1] - py) > 1e-4 for t_n, py in zip(n_artists, prev_ys)):
                            fig.canvas.draw()
                            renderer_loc = fig.canvas.get_renderer()

                    # Fit y_label vertically without wrapping if possible (reduce fontsize down to 6.0 first)
                    yl_bb_loc = ylabel_artist.get_window_extent(renderer=renderer_loc)
                    while (yl_bb_loc.y1 > fig_h_px - pad_px or yl_bb_loc.y0 < pad_px) and ylabel_fs > 6.0:
                        ylabel_fs = max(6.0, ylabel_fs - 0.5)
                        ylabel_artist.set_fontsize(ylabel_fs)
                        fig.canvas.draw()
                        renderer_loc = fig.canvas.get_renderer()
                        yl_bb_loc = ylabel_artist.get_window_extent(renderer=renderer_loc)

                    # Recenter y_label in axes coords if axes shifted off-center
                    if yl_bb_loc.y1 > fig_h_px - pad_px or yl_bb_loc.y0 < pad_px:
                        ax_bb_now = ax.get_window_extent(renderer=renderer_loc)
                        if yl_bb_loc.height <= fig_h_px - 2.0 * pad_px and ax_bb_now.height > 1.0:
                            target_center_px = 0.5 * fig_h_px
                            new_y_ax = (target_center_px - ax_bb_now.y0) / ax_bb_now.height
                            ylabel_artist.set_y(max(0.05, min(0.95, new_y_ax)))
                            fig.canvas.draw()
                            renderer_loc = fig.canvas.get_renderer()
                            yl_bb_loc = ylabel_artist.get_window_extent(renderer=renderer_loc)
                        elif "\n" not in ylabel_text and len(ylabel_text) > 22:
                            ylabel_text = _wrap_text(ylabel_text, max(18, len(ylabel_text) // 2 + 2))
                            ylabel_artist.set_text(ylabel_text)
                            fig.canvas.draw()
                            renderer_loc = fig.canvas.get_renderer()

                    # Collect ONLY visible text artists (filtering out ghost off-ylim yticks!)
                    xtick_loc = [t for t in ax.get_xticklabels() if t.get_text()]
                    ytick_loc = _visible_ytick_artists(ax, cur_y_lo, cur_y_hi)
                    all_t_loc = xtick_loc + ytick_loc + n_artists + [ylabel_artist]

                    bbs_loc = [t.get_window_extent(renderer=renderer_loc) for t in all_t_loc]
                    ax_bb_loc = ax.get_window_extent(renderer=renderer_loc)
                    min_x = min([b.x0 for b in bbs_loc] + [ax_bb_loc.x0])
                    max_x = max([b.x1 for b in bbs_loc] + [ax_bb_loc.x1])
                    min_y = min([b.y0 for b in bbs_loc] + [ax_bb_loc.y0])
                    max_y = max([b.y1 for b in bbs_loc] + [ax_bb_loc.y1])

                    d_left = (pad_px - min_x) / fig_w_px if min_x < pad_px else (pad_px - min_x) * 0.65 / fig_w_px
                    d_right = (max_x - (fig_w_px - pad_px)) / fig_w_px if max_x > fig_w_px - pad_px else (max_x - (fig_w_px - pad_px)) * 0.65 / fig_w_px
                    d_bot = (pad_px - min_y) / fig_h_px if min_y < pad_px else (pad_px - min_y) * 0.65 / fig_h_px
                    d_top = (max_y - (fig_h_px - pad_px)) / fig_h_px if max_y > fig_h_px - pad_px else (max_y - (fig_h_px - pad_px)) * 0.65 / fig_h_px

                    new_left = min(max(left + d_left, 0.11), 0.46)
                    new_right = max(min(right - d_right, 0.985), new_left + 0.35)
                    new_bottom = min(max(bottom + d_bot, 0.10), 0.55)
                    new_top = max(min(top - d_top, 0.94), new_bottom + 0.35)

                    if (
                        abs(new_left - left) < 0.002
                        and abs(new_right - right) < 0.002
                        and abs(new_bottom - bottom) < 0.002
                        and abs(new_top - top) < 0.002
                    ):
                        break
                    left, right, bottom, top = new_left, new_right, new_bottom, new_top
                    fig.subplots_adjust(left=left, right=right, bottom=bottom, top=top)

            _refine_margins(max_iters=5)

            # Defensive check: ensure lowest plotted scatter marker clears bottom spine on linear scale;
            # if cur_y_lo changes, re-run margin refinement so any new negative tick is validated.
            fig.canvas.draw()
            renderer = fig.canvas.get_renderer()
            ax_bb = ax.get_window_extent(renderer=renderer)
            if data.scale == "linear":
                min_data_y = min(min(gs.unit_values + [gs.err_low]) for gs in data.groups)
                min_disp_y = ax.transData.transform((0.0, min_data_y))[1]
                needed_clear_px = (marker_radius_pt + 1.2) * pt_to_px
                if min_disp_y - ax_bb.y0 < needed_clear_px and ax_bb.height > 10.0:
                    extra_frac = (needed_clear_px - (min_disp_y - ax_bb.y0)) / ax_bb.height + 0.02
                    cur_y_lo = cur_y_lo - extra_frac * (cur_y_hi - cur_y_lo)
                    ax.set_ylim(cur_y_lo, cur_y_hi)
                    _refine_margins(max_iters=2)
                    fig.canvas.draw()
                    renderer = fig.canvas.get_renderer()
                    ax_bb = ax.get_window_extent(renderer=renderer)

            # Validate layout strictly using VISIBLE artists only (strict AABB across ALL text elements!)
            xtick_artists = [t for t in ax.get_xticklabels() if t.get_text()]
            ytick_artists = _visible_ytick_artists(ax, cur_y_lo, cur_y_hi)
            xt_bbs = [t.get_window_extent(renderer=renderer) for t in xtick_artists]
            yt_bbs = [t.get_window_extent(renderer=renderer) for t in ytick_artists]
            n_bbs = [t.get_window_extent(renderer=renderer) for t in n_artists]
            yl_bb = ylabel_artist.get_window_extent(renderer=renderer)

            all_bbs = xt_bbs + yt_bbs + n_bbs + [yl_bb]
            edge_eps = 1.5 * pt_to_px
            clipped = any(
                b.x0 < edge_eps or b.y0 < edge_eps or b.x1 > fig_w_px - edge_eps or b.y1 > fig_h_px - edge_eps
                for b in all_bbs
            )

            min_ax_h = 0.34 * fig_h_px
            min_ax_w = 0.42 * fig_w_px
            too_small_ax = ax_bb.height < min_ax_h or ax_bb.width < min_ax_w

            # Strict AABB non-overlap across ALL text elements (including rotated ticks)
            gap_px = 2.0 * pt_to_px
            n_overlap = False
            for i in range(len(n_bbs)):
                for j in range(i + 1, len(n_bbs)):
                    if _bboxes_overlap(n_bbs[i], n_bbs[j], pad=gap_px):
                        n_overlap = True
                        break
            for nb in n_bbs:
                if _bboxes_overlap(nb, yl_bb, pad=gap_px):
                    n_overlap = True
                for yb in yt_bbs:
                    if _bboxes_overlap(nb, yb, pad=gap_px):
                        n_overlap = True

            yt_overlap = False
            for i in range(len(yt_bbs)):
                for j in range(i + 1, len(yt_bbs)):
                    if _bboxes_overlap(yt_bbs[i], yt_bbs[j], pad=1.0 * pt_to_px):
                        yt_overlap = True
            for yb in yt_bbs:
                if _bboxes_overlap(yb, yl_bb, pad=0.8 * pt_to_px):
                    yt_overlap = True

            xt_pair_overlap = False
            for i in range(len(xt_bbs)):
                for j in range(i + 1, len(xt_bbs)):
                    if _bboxes_overlap(xt_bbs[i], xt_bbs[j], pad=gap_px):
                        xt_pair_overlap = True
                        break

            xt_other_overlap = False
            for xb in xt_bbs:
                if _bboxes_overlap(xb, yl_bb, pad=gap_px):
                    xt_other_overlap = True
                for yb in yt_bbs:
                    if _bboxes_overlap(xb, yb, pad=gap_px):
                        xt_other_overlap = True
                for nb in n_bbs:
                    if _bboxes_overlap(xb, nb, pad=gap_px):
                        xt_other_overlap = True

            xt_overlap = xt_pair_overlap or xt_other_overlap

            issue_count = int(clipped) + int(too_small_ax) + int(n_overlap) + int(xt_overlap) + int(yt_overlap)
            if issue_count == 0:
                if best_fig is not None:
                    plt.close(best_fig)
                return fig

            score = (issue_count, -ax_bb.height)
            if best_score is None or score < best_score:
                if best_fig is not None:
                    plt.close(best_fig)
                best_fig = fig
                best_score = score
            else:
                plt.close(fig)

            # Changing n_fs/stagger_n cannot resolve x-tick-vs-x-tick collision; skip to next x-tick candidate
            if xt_pair_overlap:
                break

    assert best_fig is not None
    return best_fig


def build_caption(data: PreparedData) -> str:
    """Build an unambiguous, publication-compliant English caption."""
    err_map = {
        "SD": "SD",
        "SEM": "SEM",
        "CI95": "95% CI",
    }
    err_text = err_map[data.error_bar]

    ns = [gs.n for gs in data.groups]
    if len(set(ns)) == 1:
        group_n_parts = [f"{gs.name} (n = {gs.n})" for gs in data.groups]
        sample_size_sentence = (
            f"Sample sizes (n) denote biological units (n = {ns[0]} {data.unit_name} per group: "
            + ", ".join(group_n_parts)
            + ")."
        )
    else:
        group_n_parts = [f"{gs.name} (n = {gs.n} {data.unit_name})" for gs in data.groups]
        sample_size_sentence = (
            f"Sample sizes (n) denote biological units ({data.unit_name}): "
            + ", ".join(group_n_parts)
            + "."
        )

    sentences: List[str] = []
    if data.scale == "log":
        sentences.append(f"{data.y_label} across groups plotted on a log10 y-axis.")
    else:
        sentences.append(f"{data.y_label} across groups.")

    if data.has_technical:
        if data.scale == "log":
            sentences.append(
                f"Each point represents one biological unit ({data.unit_name}), "
                f"obtained by averaging log10-transformed technical replicates and "
                f"back-transforming to the original scale."
            )
        else:
            sentences.append(
                f"Each point represents one biological unit ({data.unit_name}), "
                f"calculated as the arithmetic mean of its technical replicates."
            )
    else:
        sentences.append(
            f"Each point represents a single biological unit ({data.unit_name})."
        )

    if data.paired:
        sentences.append(
            f"Lines connect paired measurements from the same biological unit ({data.unit_name}) "
            f"across adjacent groups; {data.unit_name} missing valid data in any group were "
            f"excluded completely from all groups (listwise exclusion)."
        )

    if data.scale == "log":
        if data.error_bar == "CI95":
            err_detail = (
                "asymmetric 95% CI (computed on log10-transformed values using the "
                "t-distribution with df = n - 1 and back-transformed to the original scale)"
            )
        else:
            err_detail = (
                f"asymmetric {err_text} (computed on log10-transformed values and "
                f"back-transformed to the original scale)"
            )
        sentences.append(
            f"Horizontal bars indicate the geometric mean and vertical error bars indicate {err_detail}."
        )
    else:
        if data.error_bar == "CI95":
            err_detail = "95% CI (t-distribution, df = n - 1)"
        else:
            err_detail = err_text
        sentences.append(
            f"Horizontal bars indicate the arithmetic mean and vertical error bars indicate {err_detail}."
        )

    sentences.append(sample_size_sentence)

    return " ".join(sentences)


def generate_outputs(csv_path: str, design_path: str, output_dir: str) -> PreparedData:
    os.makedirs(output_dir, exist_ok=True)
    data = load_and_prepare(csv_path, design_path)
    fig = _build_and_layout_figure(data)
    try:
        svg_path = os.path.join(output_dir, "figure.svg")
        png_path = os.path.join(output_dir, "figure.png")
        caption_path = os.path.join(output_dir, "caption.txt")

        fig.savefig(svg_path, format="svg", facecolor="white")
        _ensure_arial_in_svg(svg_path)
        fig.savefig(png_path, format="png", dpi=600, facecolor="white")

        caption = build_caption(data)
        with open(caption_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(caption + "\n")
    finally:
        plt.close(fig)
    return data


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 3:
        sys.stderr.write("Usage: python make_plot.py <raw.csv> <design.json> <output_dir>\n")
        return 2
    csv_path, design_path, output_dir = args
    generate_outputs(csv_path, design_path, output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
