#!/usr/bin/env python3
"""Publication-grade battery charge-discharge and cycling performance plotter.

CLI:
    python plot_cycles.py <data.csv> <request.json> <output_dir>

Reads raw long-format cycler exports (Neware, LAND, Arbin, BioLogic, etc.)
with flexible column names, units, step encodings, and capacity conventions,
and generates a Nature-compliant vector SVG (`figure.svg`) plus preview PNG
(`figure.png`).
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, MaxNLocator, ScalarFormatter
import numpy as np
import pandas as pd


# Curated 9-color high-contrast scientific palette (Okabe-Ito + Paul Tol inspired).
# Every color has L* <= 71 on white and pairwise CIELAB delta-E >= 26.
CYCLE_PALETTE: List[str] = [
    "#0072B2",  # Strong blue
    "#D55E00",  # Vermilion
    "#009E73",  # Bluish green
    "#CC79A7",  # Reddish purple
    "#E69F00",  # Amber
    "#332288",  # Deep indigo
    "#8C564B",  # Chestnut brown
    "#56B4E9",  # Sky blue
    "#555555",  # Charcoal gray
    "#882255",  # Wine (fallback >9)
    "#117733",  # Forest green (fallback >10)
    "#999933",  # Olive (fallback >11)
]

RETENTION_COLOR = "#0072B2"
CE_COLOR = "#D55E00"

UNIT_TOKENS = {
    "v",
    "mv",
    "uv",
    "a",
    "ma",
    "ua",
    "ah",
    "mah",
    "uah",
    "c",
    "s",
    "sec",
    "min",
    "h",
    "hr",
    "wh",
    "mwh",
    "w",
    "mw",
    "degc",
    "ohm",
}


@dataclass
class ColumnSpec:
    cycle_col: str
    voltage_col: str
    voltage_to_v: float
    current_col: Optional[str]
    current_to_a: float
    step_type_col: Optional[str]
    step_id_col: Optional[str]
    single_cap_col: Optional[str]
    single_cap_to_mah: float
    chg_cap_col: Optional[str]
    chg_cap_to_mah: float
    dchg_cap_col: Optional[str]
    dchg_cap_to_mah: float

    @property
    def dual_capacity(self) -> bool:
        return self.chg_cap_col is not None and self.dchg_cap_col is not None


@dataclass
class HalfCycleCurve:
    spec_cap: np.ndarray  # mAh g^-1
    voltage: np.ndarray  # V
    max_cap_mah: float  # mAh


@dataclass
class CycleData:
    cycle_id: int
    charge: Optional[HalfCycleCurve]
    discharge: Optional[HalfCycleCurve]


def _normalize_unit(raw_unit: str) -> str:
    u = raw_unit.strip().lower()
    u = u.replace("μ", "u").replace("µ", "u").replace("°", "deg")
    u = re.sub(r"[\s\.\·\-\*\/]+", "", u)
    return u


def _split_header_unit(header: str) -> Tuple[str, str]:
    """Extract (normalized_base_name, normalized_unit) from a CSV column header."""
    h = header.strip()
    unit = ""
    base = h

    # 1. Parentheses or brackets at the end (ASCII or full-width)
    m = re.search(r"[\(\[（【]\s*([^()\[\]（）【】]+?)\s*[\)\]）】]\s*$", h)
    if m:
        cand = _normalize_unit(m.group(1))
        if cand in UNIT_TOKENS or re.fullmatch(r"[mun]?[va]h?", cand):
            unit = cand
            base = h[: m.start()].strip()
            return base, unit

    # 2. Trailing slash unit, e.g. Voltage/V, Q charge/mA.h, Ewe/mV
    if "/" in h:
        left, right = h.rsplit("/", 1)
        cand = _normalize_unit(right)
        if cand in UNIT_TOKENS or re.fullmatch(r"[mun]?[va]h?", cand):
            unit = cand
            base = left.strip()
            return base, unit

    # 3. Parentheses/brackets anywhere (e.g. "Capacity(mAh) ")
    m2 = re.search(r"[\(\[（【]\s*([^()\[\]（）【】]+?)\s*[\)\]）】]", h)
    if m2:
        cand = _normalize_unit(m2.group(1))
        if cand in UNIT_TOKENS or re.fullmatch(r"[mun]?[va]h?", cand):
            unit = cand
            base = (h[: m2.start()] + " " + h[m2.end() :]).strip()
            return base, unit

    return base, unit


def _norm_base(base: str) -> str:
    s = base.strip().lower()
    s = s.replace("_", " ").replace("-", " ")
    s = re.sub(r"\s+", " ", s)
    return s


def _voltage_scale(unit: str) -> float:
    if unit == "mv":
        return 1e-3
    if unit == "uv":
        return 1e-6
    return 1.0


def _current_scale(unit: str) -> float:
    if unit == "a":
        return 1.0
    if unit == "ma":
        return 1e-3
    if unit == "ua":
        return 1e-6
    return 1e-3


def _capacity_scale_to_mah(unit: str) -> float:
    if unit == "ah":
        return 1000.0
    if unit == "mah":
        return 1.0
    if unit == "uah":
        return 1e-3
    if unit == "c":
        return 1.0 / 3.6
    return 1.0


def _is_text_step_column(series: pd.Series) -> bool:
    """Return True if series contains recognizable text step labels (not pure integers)."""
    vals = series.dropna().astype(str).str.strip()
    vals = vals[vals != ""]
    if len(vals) == 0:
        return False
    sample = vals.unique()[:50]
    non_numeric = 0
    for v in sample:
        try:
            float(v)
        except ValueError:
            non_numeric += 1
    return non_numeric > 0


def detect_columns(df: pd.DataFrame) -> ColumnSpec:
    """Identify cycle, step, voltage, current, and capacity columns and their units."""
    parsed = [(col, *_split_header_unit(col)) for col in df.columns]

    cycle_col: Optional[str] = None
    step_type_col: Optional[str] = None
    step_id_col: Optional[str] = None
    voltage_col: Optional[str] = None
    voltage_unit = ""
    current_col: Optional[str] = None
    current_unit = ""
    single_cap_col: Optional[str] = None
    single_cap_unit = ""
    chg_cap_col: Optional[str] = None
    chg_cap_unit = ""
    dchg_cap_col: Optional[str] = None
    dchg_cap_unit = ""

    # 1. Cycle column
    cycle_candidates: List[Tuple[int, str]] = []
    for col, base, unit in parsed:
        nb = _norm_base(base)
        if any(bad in nb for bad in ("time", "cap", "energy", "volt", "curr", "eff", "ret", "temp", "power", "half")):
            continue
        if nb in {
            "cycle id",
            "cycle index",
            "cycle number",
            "cycle",
            "cycle no",
            "cycle num",
            "cycle #",
            "cyc",
            "cyc id",
            "循环号",
            "循环",
            "循环次数",
            "循环圈数",
            "圈号",
            "圈数",
            "周期",
        }:
            cycle_candidates.append((10, col))
        elif "cycle" in nb or "循环" in nb or "圈" in nb:
            cycle_candidates.append((5, col))
    if cycle_candidates:
        cycle_candidates.sort(key=lambda x: -x[0])
        cycle_col = cycle_candidates[0][1]

    # 2. Step Type & Step ID columns
    step_type_cands: List[Tuple[int, str]] = []
    step_id_cands: List[Tuple[int, str]] = []
    for col, base, unit in parsed:
        if col == cycle_col:
            continue
        nb = _norm_base(base)
        if any(bad in nb for bad in ("time", "cap", "energy", "volt", "curr", "temp")):
            continue
        if nb in {
            "step type",
            "steptype",
            "step mode",
            "step state",
            "step status",
            "state",
            "status",
            "工步状态",
            "工步类型",
            "工步模式",
            "测试状态",
            "状态",
        }:
            if _is_text_step_column(df[col]):
                step_type_cands.append((10, col))
        elif (
            ("step" in nb and any(k in nb for k in ("type", "mode", "state", "status")))
            or any(k in nb for k in ("工步状态", "工步类型", "工步模式", "测试状态"))
        ):
            if _is_text_step_column(df[col]):
                step_type_cands.append((8, col))
        elif nb in {"mode"} and _is_text_step_column(df[col]):
            step_type_cands.append((4, col))

        if nb in {"step id", "step index", "step no", "step num", "step", "ns", "工步号", "工步序号", "工步"}:
            step_id_cands.append((10, col))
        elif "step" in nb and any(k in nb for k in ("id", "index", "no", "num")):
            step_id_cands.append((8, col))

    if step_type_cands:
        step_type_cands.sort(key=lambda x: -x[0])
        step_type_col = step_type_cands[0][1]
    if step_id_cands:
        step_id_cands.sort(key=lambda x: -x[0])
        for _, cand in step_id_cands:
            if cand != step_type_col:
                step_id_col = cand
                break

    # 3. Voltage column
    volt_cands: List[Tuple[int, str, str]] = []
    for col, base, unit in parsed:
        nb = _norm_base(base)
        if any(bad in nb for bad in ("dq", "dv", "aux", "cutoff", "limit", "temp", "energy", "power", "cap")):
            continue
        score = 0
        if nb in {"voltage", "volt", "ecell", "ewe", "e cell", "e we", "potential", "cell voltage", "电压", "电池电压", "工作电压"}:
            score = 10
        elif nb in {"v", "u", "e"}:
            score = 8
        elif any(k in nb for k in ("voltage", "volt", "ecell", "ewe", "potential", "电压")):
            score = 6
        if score > 0:
            if unit in {"v", "mv", "uv"}:
                score += 5
            volt_cands.append((score, col, unit))
    if volt_cands:
        volt_cands.sort(key=lambda x: -x[0])
        _, voltage_col, voltage_unit = volt_cands[0]

    # 4. Current column
    curr_cands: List[Tuple[int, str, str]] = []
    for col, base, unit in parsed:
        nb = _norm_base(base)
        if any(bad in nb for bad in ("density", "specific", "limit", "cutoff", "aux", "time", "record", "index", "cycle", "step", "cap")):
            continue
        score = 0
        if nb in {"current", "curr", "cell current", "电流", "充放电电流"}:
            score = 10
        elif nb in {"i", "<i>", "<i", "i avg"}:
            score = 9
        elif "current" in nb or "电流" in nb:
            score = 6
        if score > 0:
            if unit in {"a", "ma", "ua"}:
                score += 5
            curr_cands.append((score, col, unit))
    if curr_cands:
        curr_cands.sort(key=lambda x: -x[0])
        _, current_col, current_unit = curr_cands[0]

    # 5. Capacity columns (dual charge/discharge vs single)
    chg_cands: List[Tuple[int, str, str]] = []
    dchg_cands: List[Tuple[int, str, str]] = []
    single_cands: List[Tuple[int, str, str]] = []

    for col, base, unit in parsed:
        nb = _norm_base(base)
        if any(bad in nb for bad in ("energy", "power", "dq", "dv", "specific", "比容量", "能量", "功率", "temp", "volt", "curr", "time")):
            continue
        if unit in {"wh", "mwh", "w", "mw", "v", "mv", "a", "ma", "s", "min", "h"}:
            continue

        is_cap_like = (
            any(k in nb for k in ("capacity", "cap", "容量", "电量"))
            or nb in {"q", "|q|", "q qo", "(q qo)", "q charge", "q chg", "q discharge", "q dchg", "q dis"}
            or nb.startswith("q ")
            or nb.endswith(" q")
            or bool(re.search(r"\bq\b", nb))
        )
        if not is_cap_like and unit in {"mah", "ah", "uah"}:
            is_cap_like = True
        if not is_cap_like:
            continue

        has_dchg = any(k in nb for k in ("discharge", "dchg", "dischg", "dis cap", "dis_cap", "discap", "q dis", "放电"))
        nb_no_dchg = re.sub(r"discharge|dchg|dischg|dis[\s_]?cap|放电", " ", nb)
        has_chg = any(k in nb_no_dchg for k in ("charge", "chg", "充电", "充"))

        bonus = 5 if unit in {"mah", "ah", "uah"} else 0
        if has_dchg and has_chg:
            # Combined charge/discharge single capacity column (e.g. "Chg/DChg Capacity", "充放电容量")
            score = 10 + bonus
            single_cands.append((score, col, unit))
        elif has_dchg:
            score = 10 + bonus
            dchg_cands.append((score, col, unit))
        elif has_chg:
            score = 10 + bonus
            chg_cands.append((score, col, unit))
        else:
            score = 10 + bonus
            if "cumul" in nb or "total" in nb:
                score -= 2
            single_cands.append((score, col, unit))

    if chg_cands:
        chg_cands.sort(key=lambda x: -x[0])
        _, chg_cap_col, chg_cap_unit = chg_cands[0]
    if dchg_cands:
        dchg_cands.sort(key=lambda x: -x[0])
        _, dchg_cap_col, dchg_cap_unit = dchg_cands[0]
    if single_cands:
        single_cands.sort(key=lambda x: -x[0])
        _, single_cap_col, single_cap_unit = single_cands[0]

    # Validation
    if cycle_col is None:
        raise ValueError(f"Could not identify cycle column in headers: {list(df.columns)}")
    if voltage_col is None:
        raise ValueError(f"Could not identify voltage column in headers: {list(df.columns)}")
    if not (chg_cap_col and dchg_cap_col) and single_cap_col is None:
        raise ValueError(f"Could not identify capacity column(s) in headers: {list(df.columns)}")
    if step_type_col is None and current_col is None:
        raise ValueError("Neither step type column nor current column found; cannot classify steps.")

    return ColumnSpec(
        cycle_col=cycle_col,
        voltage_col=voltage_col,
        voltage_to_v=_voltage_scale(voltage_unit),
        current_col=current_col,
        current_to_a=_current_scale(current_unit),
        step_type_col=step_type_col,
        step_id_col=step_id_col,
        single_cap_col=single_cap_col,
        single_cap_to_mah=_capacity_scale_to_mah(single_cap_unit),
        chg_cap_col=chg_cap_col,
        chg_cap_to_mah=_capacity_scale_to_mah(chg_cap_unit),
        dchg_cap_col=dchg_cap_col,
        dchg_cap_to_mah=_capacity_scale_to_mah(dchg_cap_unit),
    )


def _classify_step_label(label: str) -> Optional[str]:
    """Map a raw step-type string to 'charge', 'discharge', 'rest', or None."""
    s = label.strip().lower()
    if not s or s == "nan":
        return None

    # Check discharge BEFORE charge because 'discharge'/'dchg' contains 'charge'/'chg'
    if (
        any(
            tok in s
            for tok in (
                "dchg",
                "dischg",
                "dis_chg",
                "dis-chg",
                "discharge",
                "放电",
                "恒流放",
                "恒压放",
            )
        )
        or s in {"dc", "d", "dis", "d_cc", "d_cv", "d_cccv", "放"}
        or s.startswith(("d_cc", "d_cv", "dis ", "dis_", "dis-"))
    ):
        return "discharge"

    if (
        any(
            tok in s
            for tok in (
                "chg",
                "charge",
                "充电",
                "恒流充",
                "恒压充",
            )
        )
        or s in {"c", "c_cc", "c_cv", "c_cccv", "充"}
        or s.startswith(("c_cc", "c_cv", "chg ", "chg_", "chg-"))
    ):
        return "charge"

    if any(
        tok in s
        for tok in (
            "rest",
            "ocv",
            "ocp",
            "pause",
            "idle",
            "wait",
            "standby",
            "open",
            "静置",
            "搁置",
            "开路",
            "暂停",
            "等待",
        )
    ) or s in {"r"}:
        return "rest"

    return None


def classify_rows(df: pd.DataFrame, spec: ColumnSpec) -> np.ndarray:
    """Return an array of 'charge' | 'discharge' | 'rest' for every row."""
    n = len(df)
    states = np.full(n, "rest", dtype=object)

    curr_a: Optional[np.ndarray] = None
    eps = 1e-12
    if spec.current_col is not None:
        curr_a = pd.to_numeric(df[spec.current_col], errors="coerce").to_numpy(dtype=float) * spec.current_to_a
        abs_curr = np.abs(curr_a[np.isfinite(curr_a)])
        nonzero = abs_curr[abs_curr > 0]
        if len(nonzero) > 0:
            scale = float(np.percentile(nonzero, 90))
            eps = max(1e-12, scale * 1e-5)

    def _by_current(idx_mask: np.ndarray) -> None:
        if curr_a is None:
            return
        vals = curr_a[idx_mask]
        out = np.full(vals.shape, "rest", dtype=object)
        out[vals > eps] = "charge"
        out[vals < -eps] = "discharge"
        states[idx_mask] = out

    if spec.step_type_col is None:
        _by_current(np.ones(n, dtype=bool))
        return states

    raw_labels = df[spec.step_type_col].astype(str).to_numpy()
    cache: Dict[str, Optional[str]] = {}
    unresolved = np.zeros(n, dtype=bool)
    for i, lbl in enumerate(raw_labels):
        if lbl not in cache:
            cache[lbl] = _classify_step_label(lbl)
        mapped = cache[lbl]
        if mapped is None:
            unresolved[i] = True
        else:
            states[i] = mapped

    if np.any(unresolved):
        _by_current(unresolved)

    return states


def _stitch_half_cycle_capacity(
    q_raw: np.ndarray,
    step_boundaries: np.ndarray,
) -> np.ndarray:
    """Stitch multi-step (e.g. CC + CV) capacity values into one monotonic curve.

    Handles both:
    - Single capacity column resetting to 0 at each step boundary (CC_Chg -> CV_Chg)
    - Dual capacity column already cumulative across CC_Chg -> CV_Chg
    - Signed / decreasing capacity (e.g., BioLogic Q-Qo during discharge)
    """
    n = len(q_raw)
    if n == 0:
        return np.array([], dtype=float)

    # Split into contiguous sub-segments at explicit step boundaries first
    boundary_indices = [0] + [i for i in range(1, n) if step_boundaries[i]] + [n]
    q_work = np.empty(n, dtype=float)

    for a, b in zip(boundary_indices[:-1], boundary_indices[1:]):
        seg = q_raw[a:b]
        if len(seg) >= 2:
            diffs = np.diff(seg)
            # Handle rare signed/decreasing capacity column like (Q-Qo)
            if seg[-1] < seg[0] - 1e-6 and np.nanmedian(diffs) < 0:
                seg = np.abs(seg - seg[0])
            else:
                seg = np.abs(seg)
        else:
            seg = np.abs(seg)
        q_work[a:b] = seg

    out = np.empty(n, dtype=float)
    offset = 0.0
    out[0] = q_work[0]
    for i in range(1, n):
        prev = q_work[i - 1]
        curr = q_work[i]
        if step_boundaries[i]:
            # Explicit step transition (e.g., CC_Chg -> CV_Chg):
            # If capacity dropped substantially below previous step's end, it reset to 0.
            # Tolerance avoids false resets from tiny 1e-6 float jitter in cumulative dual columns.
            if prev > 0 and curr < prev - max(1e-5, 0.05 * prev):
                offset += prev
        else:
            # No explicit step column: detect abrupt capacity reset drop
            # (e.g., CC -> CV transition where single capacity resets to 0).
            if prev > 0 and curr < prev - max(1e-5, 0.05 * prev):
                offset += prev
        out[i] = curr + offset

    return out


def parse_battery_data(
    csv_path: str,
    mass_g: float,
) -> Dict[int, CycleData]:
    """Load CSV, classify steps, exclude Rest, stitch CC+CV, and compute curves."""
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    df.columns = [str(c).strip() for c in df.columns]
    spec = detect_columns(df)

    # Coerce numeric columns
    cyc_series = pd.to_numeric(df[spec.cycle_col], errors="coerce")
    volt_arr = pd.to_numeric(df[spec.voltage_col], errors="coerce").to_numpy(dtype=float) * spec.voltage_to_v

    if spec.dual_capacity:
        q_chg_arr = pd.to_numeric(df[spec.chg_cap_col], errors="coerce").to_numpy(dtype=float) * spec.chg_cap_to_mah
        q_dchg_arr = pd.to_numeric(df[spec.dchg_cap_col], errors="coerce").to_numpy(dtype=float) * spec.dchg_cap_to_mah
    else:
        assert spec.single_cap_col is not None
        q_single_arr = (
            pd.to_numeric(df[spec.single_cap_col], errors="coerce").to_numpy(dtype=float) * spec.single_cap_to_mah
        )
        q_chg_arr = q_single_arr
        q_dchg_arr = q_single_arr

    states = classify_rows(df, spec)

    step_sig: Optional[np.ndarray] = None
    if spec.step_id_col is not None and spec.step_type_col is not None:
        step_sig = (
            df[spec.step_id_col].astype(str).str.strip() + "|" + df[spec.step_type_col].astype(str).str.strip()
        ).to_numpy()
    elif spec.step_id_col is not None:
        step_sig = df[spec.step_id_col].astype(str).str.strip().to_numpy()
    elif spec.step_type_col is not None:
        step_sig = df[spec.step_type_col].astype(str).str.strip().to_numpy()

    # Keep only valid cycle IDs
    valid_cyc_mask = cyc_series.notna().to_numpy()
    cyc_ids = np.zeros(len(df), dtype=int)
    cyc_ids[valid_cyc_mask] = np.rint(cyc_series.to_numpy()[valid_cyc_mask]).astype(int)

    # Group row indices by cycle_id preserving row order
    cycle_rows: Dict[int, List[int]] = {}
    for idx in np.flatnonzero(valid_cyc_mask):
        cid = int(cyc_ids[idx])
        if cid not in cycle_rows:
            cycle_rows[cid] = []
        cycle_rows[cid].append(int(idx))

    cycles_out: Dict[int, CycleData] = {}
    prev_raw_end: Dict[str, float] = {"charge": 0.0, "discharge": 0.0}

    for cid in sorted(cycle_rows.keys()):
        idxs = np.asarray(cycle_rows[cid], dtype=int)
        st = states[idxs]

        built: Dict[str, Optional[HalfCycleCurve]] = {"charge": None, "discharge": None}
        for kind, q_source in (("charge", q_chg_arr), ("discharge", q_dchg_arr)):
            sub_idxs = idxs[st == kind]
            if len(sub_idxs) == 0:
                continue

            v_sub = volt_arr[sub_idxs]
            q_sub = q_source[sub_idxs]
            finite = np.isfinite(v_sub) & np.isfinite(q_sub)
            sub_idxs = sub_idxs[finite]
            v_sub = v_sub[finite]
            q_sub = q_sub[finite]
            if len(sub_idxs) == 0:
                continue

            # Explicit step boundaries occur when step signature changes
            # OR when there was an intervening Rest/other step in the original CSV.
            step_bounds = np.zeros(len(sub_idxs), dtype=bool)
            if len(sub_idxs) > 1:
                if step_sig is not None:
                    sig_sub = step_sig[sub_idxs]
                    step_bounds[1:] |= sig_sub[1:] != sig_sub[:-1]
                # If non-contiguous indices crossed a non-kind row, check for reset
                step_bounds[1:] |= (sub_idxs[1:] - sub_idxs[:-1]) > 1

            q_stitched = _stitch_half_cycle_capacity(q_sub, step_bounds)

            # Guard against rare whole-test cumulative capacity (never reset per cycle)
            span_q = float(q_stitched[-1] - q_stitched[0])
            if (
                prev_raw_end[kind] > 0.0
                and q_stitched[0] > 0.25 * max(span_q, 1e-12)
                and abs(q_stitched[0] - prev_raw_end[kind]) <= 0.15 * max(span_q, prev_raw_end[kind])
            ):
                q_stitched = q_stitched - q_stitched[0]

            prev_raw_end[kind] = float(np.abs(q_sub[-1]))

            max_q = float(np.max(q_stitched))
            if max_q <= 0.0 and len(q_stitched) < 2:
                continue
            if max_q <= 0.0:
                # Zero-capacity glitch step is not a valid half-cycle
                continue

            spec_cap = q_stitched / mass_g
            built[kind] = HalfCycleCurve(
                spec_cap=spec_cap,
                voltage=v_sub,
                max_cap_mah=max_q,
            )

        if built["charge"] is not None or built["discharge"] is not None:
            cycles_out[cid] = CycleData(
                cycle_id=cid,
                charge=built["charge"],
                discharge=built["discharge"],
            )

    return cycles_out


def _mass_to_grams(active_mass: float, unit: str) -> float:
    u = unit.strip().lower().replace("μ", "u").replace("µ", "u")
    if u == "mg":
        return float(active_mass) * 1e-3
    if u == "g":
        return float(active_mass)
    if u == "ug":
        return float(active_mass) * 1e-6
    if u == "kg":
        return float(active_mass) * 1e3
    raise ValueError(f"Unsupported active_mass_unit: {unit!r}")


def _break_on_cycle_gaps(xs: Sequence[int], ys: Sequence[float]) -> Tuple[np.ndarray, np.ndarray]:
    """Insert NaN between non-consecutive cycles so connecting lines break over missing cycles.

    Note: matplotlib Line2D omits NaN points from both `<path>` vertices and `<use>` markers,
    so every rendered marker and vertex corresponds 1-to-1 with a real cycle point.
    """
    if len(xs) == 0:
        return np.array([], dtype=float), np.array([], dtype=float)
    out_x: List[float] = [float(xs[0])]
    out_y: List[float] = [float(ys[0])]
    for i in range(1, len(xs)):
        if xs[i] - xs[i - 1] > 1:
            out_x.append(np.nan)
            out_y.append(np.nan)
        out_x.append(float(xs[i]))
        out_y.append(float(ys[i]))
    return np.asarray(out_x, dtype=float), np.asarray(out_y, dtype=float)


def _compute_padded_limits(
    values: np.ndarray,
    pad_low_frac: float = 0.12,
    pad_high_frac: float = 0.12,
    min_pad: float = 1.5,
    prefer_zero_floor: bool = False,
) -> Tuple[float, float]:
    """Compute linear axis limits that strictly enclose all data points with padding."""
    vmin = float(np.min(values))
    vmax = float(np.max(values))
    span = vmax - vmin
    if span < 1e-9:
        span = max(abs(vmax) * 0.1, min_pad * 4.0)
    pad_lo = max(pad_low_frac * span, min_pad)
    pad_hi = max(pad_high_frac * span, min_pad)
    lo = vmin - pad_lo
    hi = vmax + pad_hi
    if prefer_zero_floor and vmin > 0.0 and lo < 0.0:
        # Only snap lower limit to 0 if vmin is still well inside the visible frame
        if vmin >= 0.05 * hi:
            lo = 0.0
    return lo, hi


def _configure_linear_axis(ax, axis: str = "both", integer: bool = False, nbins: int = 5) -> None:
    fmt = ScalarFormatter(useOffset=False)
    fmt.set_scientific(False)
    if axis in ("x", "both"):
        ax.xaxis.set_major_locator(MaxNLocator(nbins=nbins, integer=integer, min_n_ticks=3))
        ax.xaxis.set_major_formatter(fmt)
    if axis in ("y", "both"):
        fmt_y = ScalarFormatter(useOffset=False)
        fmt_y.set_scientific(False)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=nbins, integer=integer, min_n_ticks=3))
        ax.yaxis.set_major_formatter(fmt_y)


def _apply_nonnegative_cycle_ticks(ax, x_lo: float, x_hi: float, min_c: int, max_c: int) -> None:
    """Use clean integer cycle ticks strictly inside [max(0, x_lo), x_hi]."""
    span = max_c - min_c
    nbins = min(5, max(3, span + 1)) if span <= 10 else 5
    locator = MaxNLocator(nbins=nbins, integer=True, min_n_ticks=2)
    raw_ticks = locator.tick_values(max(1 if max_c <= 10 else 0, x_lo), x_hi)
    ticks = [t for t in raw_ticks if x_lo <= t <= x_hi and t >= (1 if max_c <= 10 else 0)]
    if len(ticks) < 2:
        ticks = sorted(set([min_c, max_c]))
    ax.xaxis.set_major_locator(FixedLocator(ticks))
    fmt = ScalarFormatter(useOffset=False)
    fmt.set_scientific(False)
    ax.xaxis.set_major_formatter(fmt)


def _ensure_arial_in_svg(svg_path: str) -> None:
    """Ensure every SVG font-family CSS declaration lists 'Arial' first (Linux fallback safety)."""
    with open(svg_path, "r", encoding="utf-8") as f:
        content = f.read()

    def _fix_ff(match: re.Match) -> str:
        val = match.group(1)
        if "arial" in val.lower():
            return match.group(0)
        return f"font-family: 'Arial', {val}"

    fixed = re.sub(r"font-family:\s*([^;\"']+)", _fix_ff, content)
    if fixed != content:
        with open(svg_path, "w", encoding="utf-8") as f:
            f.write(fixed)


def plot_battery_figure(
    csv_path: str,
    request: Dict,
    output_dir: str,
    save_png: bool = True,
) -> str:
    """Generate publication-ready SVG (and optional PNG) from CSV and request dict."""
    active_mass = float(request["active_mass"])
    active_mass_unit = str(request.get("active_mass_unit", "mg"))
    mass_g = _mass_to_grams(active_mass, active_mass_unit)

    req_cycles_raw = request.get("cycles", [])
    seen_c = set()
    req_cycles: List[int] = []
    for c in req_cycles_raw:
        ci = int(c)
        if ci not in seen_c:
            seen_c.add(ci)
            req_cycles.append(ci)

    retention_base_cycle = int(request.get("retention_base_cycle", 1))
    retention_of = str(request.get("retention_of", "discharge")).strip().lower()
    if retention_of not in {"discharge", "charge"}:
        raise ValueError(f"Invalid retention_of: {retention_of!r}")

    ce_mode = str(request.get("coulombic_efficiency", "discharge/charge")).strip().lower().replace(" ", "")
    if ce_mode not in {"discharge/charge", "charge/discharge"}:
        raise ValueError(f"Invalid coulombic_efficiency: {ce_mode!r}")

    width_cm = float(request.get("width_cm", 8.3))

    cycles_data = parse_battery_data(csv_path, mass_g)
    if not cycles_data:
        raise ValueError("No valid charge or discharge cycles found in CSV.")

    # Filter requested cycles strictly to those present in data
    present_cycles = [c for c in req_cycles if c in cycles_data]

    # Compute cycling performance metrics across ALL cycles in data
    all_cids = sorted(cycles_data.keys())

    # Determine base capacity for retention
    def _get_half_cap(cd: CycleData, kind: str) -> Optional[float]:
        hc = cd.discharge if kind == "discharge" else cd.charge
        return hc.max_cap_mah if hc is not None else None

    base_cap: Optional[float] = None
    if retention_base_cycle in cycles_data:
        base_cap = _get_half_cap(cycles_data[retention_base_cycle], retention_of)
    if base_cap is None or base_cap <= 0.0:
        # Fallback to first available cycle with valid target half-cycle
        for cid in all_cids:
            cand = _get_half_cap(cycles_data[cid], retention_of)
            if cand is not None and cand > 0.0:
                base_cap = cand
                break

    ret_cycles: List[int] = []
    ret_vals: List[float] = []
    if base_cap is not None and base_cap > 0.0:
        for cid in all_cids:
            q_val = _get_half_cap(cycles_data[cid], retention_of)
            if q_val is not None and q_val > 0.0:
                ret_cycles.append(cid)
                ret_vals.append(100.0 * q_val / base_cap)

    ce_cycles: List[int] = []
    ce_vals: List[float] = []
    for cid in all_cids:
        cd = cycles_data[cid]
        if cd.charge is not None and cd.discharge is not None:
            q_chg = cd.charge.max_cap_mah
            q_dchg = cd.discharge.max_cap_mah
            if q_chg > 0.0 and q_dchg > 0.0:
                ce_cycles.append(cid)
                if ce_mode == "discharge/charge":
                    ce_vals.append(100.0 * q_dchg / q_chg)
                else:
                    ce_vals.append(100.0 * q_chg / q_dchg)

    # Configure Nature-compliant Matplotlib typography & exact vector geometry
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["path.simplify"] = False
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["Arial", "Liberation Sans", "Helvetica", "DejaVu Sans"]
    plt.rcParams["mathtext.fontset"] = "custom"
    plt.rcParams["mathtext.rm"] = "Arial"
    plt.rcParams["mathtext.it"] = "Arial:italic"
    plt.rcParams["mathtext.bf"] = "Arial:bold"
    plt.rcParams["mathtext.default"] = "regular"
    plt.rcParams["axes.unicode_minus"] = False

    # Typography sizes: strictly 5-7 pt per Nature requirement (superscripts exempted)
    fs_panel = 7.0
    fs_label = 6.5
    fs_tick = 6.0
    fs_legend = 5.5

    # Layout calculation: single-column (8.3 cm -> 2 rows) vs double-column (17.1 cm -> 2 cols)
    n_shown = len(present_cycles)
    wide_layout = width_cm > 11.0

    if wide_layout:
        # Side-by-side panels
        left_cm = 1.28
        right_cm = 1.28
        gap_x_cm = 1.60
        plot_w_cm = (width_cm - left_cm - right_cm - gap_x_cm) / 2.0
        max_lbl_len = max((len(f"Cycle {c}") for c in present_cycles), default=7)
        item_w_cm = 0.72 + max_lbl_len * 0.115
        ncol_a = max(1, min(max(n_shown, 1), int(math.floor(plot_w_cm / item_w_cm))))
        n_rows_a = max(1, math.ceil(n_shown / ncol_a)) if n_shown > 0 else 1

        bottom_cm = 0.98
        plot_h_cm = 4.45
        legend_a_cm = 0.28 + n_rows_a * 0.34
        top_cm = 0.25 + max(legend_a_cm, 0.62)
        height_cm = bottom_cm + plot_h_cm + top_cm

        fig = plt.figure(figsize=(width_cm / 2.54, height_cm / 2.54), dpi=300)
        ax_a = fig.add_axes(
            [
                left_cm / width_cm,
                bottom_cm / height_cm,
                plot_w_cm / width_cm,
                plot_h_cm / height_cm,
            ]
        )
        ax_b = fig.add_axes(
            [
                (left_cm + plot_w_cm + gap_x_cm) / width_cm,
                bottom_cm / height_cm,
                plot_w_cm / width_cm,
                plot_h_cm / height_cm,
            ]
        )
        panel_a_pos = (0.14 / width_cm, (bottom_cm + plot_h_cm + max(legend_a_cm, 0.62) - 0.24) / height_cm)
        panel_b_pos = ((left_cm + plot_w_cm + 0.42) / width_cm, (bottom_cm + plot_h_cm + max(legend_a_cm, 0.62) - 0.24) / height_cm)
    else:
        # Stacked vertical panels (ideal for 8.3 cm single column)
        left_cm = 1.26
        right_cm = 1.26
        plot_w_cm = width_cm - left_cm - right_cm
        max_lbl_len = max((len(f"Cycle {c}") for c in present_cycles), default=7)
        item_w_cm = 0.72 + max_lbl_len * 0.115
        ncol_a = max(1, min(max(n_shown, 1), int(math.floor(plot_w_cm / item_w_cm))))
        n_rows_a = max(1, math.ceil(n_shown / ncol_a)) if n_shown > 0 else 1

        bottom_cm = 0.95
        plot_h_b_cm = 3.35
        gap_y_cm = 1.52  # Panel a x-axis + Panel b legend strip
        plot_h_a_cm = 3.45
        legend_a_cm = 0.28 + n_rows_a * 0.34
        top_cm = 0.22 + legend_a_cm
        height_cm = bottom_cm + plot_h_b_cm + gap_y_cm + plot_h_a_cm + top_cm

        fig = plt.figure(figsize=(width_cm / 2.54, height_cm / 2.54), dpi=300)
        ax_a = fig.add_axes(
            [
                left_cm / width_cm,
                (bottom_cm + plot_h_b_cm + gap_y_cm) / height_cm,
                plot_w_cm / width_cm,
                plot_h_a_cm / height_cm,
            ]
        )
        ax_b = fig.add_axes(
            [
                left_cm / width_cm,
                bottom_cm / height_cm,
                plot_w_cm / width_cm,
                plot_h_b_cm / height_cm,
            ]
        )
        panel_a_pos = (0.14 / width_cm, (bottom_cm + plot_h_b_cm + gap_y_cm + plot_h_a_cm + legend_a_cm - 0.24) / height_cm)
        panel_b_pos = (0.14 / width_cm, (bottom_cm + plot_h_b_cm + 0.28) / height_cm)

    # Panel labels (strictly 7.0 pt bold Arial)
    fig.text(panel_a_pos[0], panel_a_pos[1], "a", fontsize=fs_panel, fontweight="bold", ha="left", va="bottom")
    fig.text(panel_b_pos[0], panel_b_pos[1], "b", fontsize=fs_panel, fontweight="bold", ha="left", va="bottom")

    # ------------------------------------------------------------------
    # Panel (a): Charge-Discharge Curves
    # ------------------------------------------------------------------
    curve_lw = 1.05 if wide_layout else 0.95
    legend_handles_a: List[Line2D] = []
    legend_labels_a: List[str] = []
    all_q_vals: List[np.ndarray] = []
    all_v_vals: List[np.ndarray] = []

    for idx, cid in enumerate(present_cycles):
        cd = cycles_data[cid]
        color = CYCLE_PALETTE[idx % len(CYCLE_PALETTE)]

        if cd.charge is not None:
            ax_a.plot(
                cd.charge.spec_cap,
                cd.charge.voltage,
                color=color,
                linewidth=curve_lw,
                linestyle="-",
                solid_capstyle="round",
                gid=f"chg-{cid}",
                zorder=3 + idx * 0.01,
            )
            all_q_vals.append(cd.charge.spec_cap)
            all_v_vals.append(cd.charge.voltage)

        if cd.discharge is not None:
            ax_a.plot(
                cd.discharge.spec_cap,
                cd.discharge.voltage,
                color=color,
                linewidth=curve_lw,
                linestyle="-",
                solid_capstyle="round",
                gid=f"dchg-{cid}",
                zorder=3 + idx * 0.01,
            )
            all_q_vals.append(cd.discharge.spec_cap)
            all_v_vals.append(cd.discharge.voltage)

        legend_handles_a.append(Line2D([0], [0], color=color, linewidth=1.25, linestyle="-"))
        legend_labels_a.append(f"Cycle {cid}")

    if all_q_vals:
        q_concat = np.concatenate(all_q_vals)
        v_concat = np.concatenate(all_v_vals)
        q_max = float(np.max(q_concat))
        q_min = float(np.min(q_concat))
        q_lo = 0.0 if q_min >= 0.0 else q_min - 0.04 * max(q_max - q_min, 1.0)
        q_hi = q_max * 1.06 if q_max > 0 else 1.0
        ax_a.set_xlim(q_lo, q_hi)

        v_lo, v_hi = _compute_padded_limits(
            v_concat,
            pad_low_frac=0.08,
            pad_high_frac=0.08,
            min_pad=0.06,
            prefer_zero_floor=True,
        )
        ax_a.set_ylim(v_lo, v_hi)

    ax_a.set_xlabel(r"Specific capacity (mAh g$^{-1}$)", fontsize=fs_label, labelpad=2.5)
    ax_a.set_ylabel("Voltage (V)", fontsize=fs_label, labelpad=3.0)
    _configure_linear_axis(ax_a, axis="both", integer=False, nbins=5)
    ax_a.tick_params(axis="both", which="major", labelsize=fs_tick, length=2.8, width=0.65, pad=2.2, direction="out")
    ax_a.spines["top"].set_visible(False)
    ax_a.spines["right"].set_visible(False)
    ax_a.spines["left"].set_linewidth(0.65)
    ax_a.spines["bottom"].set_linewidth(0.65)
    ax_a.grid(True, linestyle=":", linewidth=0.4, color="#D8DCE2", alpha=0.8, zorder=0)

    if legend_handles_a:
        # Permute legend items so matplotlib's column-first layout reads left-to-right per row
        triples = list(zip(legend_handles_a, legend_labels_a, present_cycles))
        nrow_leg = math.ceil(len(triples) / ncol_a)
        ordered_triples = []
        for col_i in range(ncol_a):
            for row_i in range(nrow_leg):
                idx_i = row_i * ncol_a + col_i
                if idx_i < len(triples):
                    ordered_triples.append(triples[idx_i])
        ord_handles = [t[0] for t in ordered_triples]
        ord_labels = [t[1] for t in ordered_triples]
        ord_cids = [t[2] for t in ordered_triples]

        leg_a = ax_a.legend(
            ord_handles,
            ord_labels,
            loc="lower center",
            bbox_to_anchor=(0.5, 1.03),
            ncol=ncol_a,
            frameon=False,
            fontsize=fs_legend,
            handlelength=1.4,
            handletextpad=0.42,
            columnspacing=0.95,
            labelspacing=0.35,
            borderpad=0.1,
            borderaxespad=0.0,
        )
        for txt, cid in zip(leg_a.get_texts(), ord_cids):
            txt.set_gid(f"cyclabel-{cid}")

    # ------------------------------------------------------------------
    # Panel (b): Cycling Performance (Retention & Coulombic Efficiency)
    # ------------------------------------------------------------------
    ax_b_ce = ax_b.twinx()

    n_total_pts = max(len(ret_cycles), len(ce_cycles), 1)
    if n_total_pts <= 30:
        ms = 3.0
        perf_lw = 0.85
        mew = 0.65
    elif n_total_pts <= 120:
        ms = 2.0
        perf_lw = 0.70
        mew = 0.50
    else:
        ms = 1.4
        perf_lw = 0.55
        mew = 0.40

    legend_handles_b: List[Line2D] = []
    legend_labels_b: List[str] = []

    if ret_cycles:
        rx, ry = _break_on_cycle_gaps(ret_cycles, ret_vals)
        line_ret, = ax_b.plot(
            rx,
            ry,
            color=RETENTION_COLOR,
            linewidth=perf_lw,
            linestyle="-",
            marker="o",
            markersize=ms,
            markerfacecolor=RETENTION_COLOR,
            markeredgecolor=RETENTION_COLOR,
            markeredgewidth=mew,
            gid="retention",
            zorder=4,
        )
        legend_handles_b.append(
            Line2D(
                [0],
                [0],
                color=RETENTION_COLOR,
                linewidth=0.9,
                marker="o",
                markersize=3.0,
                markerfacecolor=RETENTION_COLOR,
                markeredgecolor=RETENTION_COLOR,
                markeredgewidth=0.6,
            )
        )
        legend_labels_b.append("Capacity retention")

    if ce_cycles:
        cx, cy = _break_on_cycle_gaps(ce_cycles, ce_vals)
        line_ce, = ax_b_ce.plot(
            cx,
            cy,
            color=CE_COLOR,
            linewidth=perf_lw,
            linestyle="-",
            marker="s",
            markersize=ms,
            markerfacecolor="white",
            markeredgecolor=CE_COLOR,
            markeredgewidth=mew,
            gid="ce",
            zorder=5,
        )
        legend_handles_b.append(
            Line2D(
                [0],
                [0],
                color=CE_COLOR,
                linewidth=0.9,
                marker="s",
                markersize=3.0,
                markerfacecolor="white",
                markeredgecolor=CE_COLOR,
                markeredgewidth=0.65,
            )
        )
        legend_labels_b.append("Coulombic efficiency")

    # X limits strictly enclosing all cycle points with marker breathing room
    perf_cycles = sorted(set(ret_cycles) | set(ce_cycles))
    if perf_cycles:
        c_min = min(perf_cycles)
        c_max = max(perf_cycles)
        c_span = max(c_max - c_min, 1)
        x_pad = max(0.5, 0.04 * c_span)
        x_lo = c_min - x_pad
        x_hi = c_max + x_pad
        ax_b.set_xlim(x_lo, x_hi)
        _apply_nonnegative_cycle_ticks(ax_b, x_lo, x_hi, c_min, c_max)

    # Left Y limits (Capacity retention %) strictly enclosing all retention points
    if ret_vals:
        r_lo, r_hi = _compute_padded_limits(
            np.asarray(ret_vals, dtype=float),
            pad_low_frac=0.14,
            pad_high_frac=0.12,
            min_pad=2.0,
            prefer_zero_floor=True,
        )
        ax_b.set_ylim(r_lo, r_hi)

    # Right Y limits (Coulombic efficiency %) strictly enclosing all CE points
    if ce_vals:
        ce_lo, ce_hi = _compute_padded_limits(
            np.asarray(ce_vals, dtype=float),
            pad_low_frac=0.16,
            pad_high_frac=0.14,
            min_pad=2.0,
            prefer_zero_floor=True,
        )
        ax_b_ce.set_ylim(ce_lo, ce_hi)

    ax_b.set_xlabel("Cycle number", fontsize=fs_label, labelpad=2.5)
    ax_b.set_ylabel("Capacity retention (%)", fontsize=fs_label, color=RETENTION_COLOR, labelpad=3.0)
    ax_b_ce.set_ylabel("Coulombic efficiency (%)", fontsize=fs_label, color=CE_COLOR, labelpad=3.5)

    _configure_linear_axis(ax_b, axis="y", integer=False, nbins=5)
    _configure_linear_axis(ax_b_ce, axis="y", integer=False, nbins=5)

    ax_b.tick_params(axis="x", which="major", labelsize=fs_tick, length=2.8, width=0.65, pad=2.2, direction="out")
    ax_b.tick_params(
        axis="y",
        which="major",
        labelsize=fs_tick,
        colors=RETENTION_COLOR,
        length=2.8,
        width=0.65,
        pad=2.2,
        direction="out",
    )
    ax_b_ce.tick_params(
        axis="y",
        which="major",
        labelsize=fs_tick,
        colors=CE_COLOR,
        length=2.8,
        width=0.65,
        pad=2.2,
        direction="out",
    )

    ax_b.spines["top"].set_visible(False)
    ax_b.spines["right"].set_visible(False)
    ax_b.spines["bottom"].set_linewidth(0.65)
    ax_b.spines["left"].set_linewidth(0.65)
    ax_b.spines["left"].set_color(RETENTION_COLOR)

    ax_b_ce.spines["top"].set_visible(False)
    ax_b_ce.spines["left"].set_visible(False)
    ax_b_ce.spines["bottom"].set_visible(False)
    ax_b_ce.spines["right"].set_linewidth(0.65)
    ax_b_ce.spines["right"].set_color(CE_COLOR)

    ax_b.grid(True, linestyle=":", linewidth=0.4, color="#D8DCE2", alpha=0.8, zorder=0)

    if legend_handles_b:
        ax_b.legend(
            legend_handles_b,
            legend_labels_b,
            loc="lower center",
            bbox_to_anchor=(0.5, 1.03),
            ncol=2,
            frameon=False,
            fontsize=fs_legend,
            handlelength=1.5,
            handletextpad=0.42,
            columnspacing=1.0,
            borderpad=0.1,
            borderaxespad=0.0,
        )

    # Save exact-dimension SVG (never use bbox_inches='tight' so width == width_cm exactly)
    os.makedirs(output_dir, exist_ok=True)
    svg_path = os.path.join(output_dir, "figure.svg")
    fig.savefig(svg_path, format="svg")
    if save_png:
        png_path = os.path.join(output_dir, "figure.png")
        fig.savefig(png_path, format="png", dpi=300)
    plt.close(fig)

    _ensure_arial_in_svg(svg_path)
    return svg_path


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 3:
        sys.stderr.write("Usage: python plot_cycles.py <data.csv> <request.json> <output_dir>\n")
        return 2

    csv_path, req_path, out_dir = args
    with open(req_path, "r", encoding="utf-8-sig") as f:
        request = json.load(f)

    plot_battery_figure(csv_path, request, out_dir, save_png=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
