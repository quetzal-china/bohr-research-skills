#!/usr/bin/env python3
"""Direct-input statistical anomaly, drift, saturation, control-failure, unit-jump, missingness & confounder inspector for experiment-anomaly (stdlib-only)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "nd", "-", "--"}
CONFOUNDER_COL_TOKENS = ("batch", "plate", "operator", "day", "date", "time", "run", "instrument", "lot", "channel", "site", "well", "block")
CONTROL_ROW_TOKENS = ("blank", "ctrl", "control", "neg_control", "neg-ctrl", "negative", "std", "standard", "calibrator", "sham", "vehicle")


def _sha256_16(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _inspect_xlsx_sheets(path: Path) -> list[str]:
    try:
        with zipfile.ZipFile(path) as zf:
            if "xl/workbook.xml" not in zf.namelist():
                return []
            root = ET.fromstring(zf.read("xl/workbook.xml"))
            return [el.attrib["name"] for el in root.iter() if el.tag.endswith("}sheet") and el.attrib.get("name")]
    except Exception:
        return []


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 5:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx <= 1e-12 or dy <= 1e-12:
        return None
    return num / (dx * dy)


def _find_control_rows(headers: list[str], data_rows: list[list[str]]) -> dict[int, str]:
    """Return mapping of csv_line -> matched control/blank label."""
    ctrl_map: dict[int, str] = {}
    label_cols = [
        idx for idx, h in enumerate(headers)
        if any(tok in h.lower() for tok in ("sample", "group", "type", "role", "condition", "label", "name", "id", "well"))
    ] or [0]
    for r_idx, row in enumerate(data_rows):
        for c_idx in label_cols:
            if c_idx >= len(row):
                continue
            cell = row[c_idx].strip()
            low = cell.lower()
            if any(tok in low for tok in CONTROL_ROW_TOKENS):
                ctrl_map[r_idx + 2] = cell
                break
    return ctrl_map


def _scan_table_anomalies(headers: list[str], data_rows: list[list[str]], rel: str, warnings: list[str]) -> dict[str, Any]:
    n_rows = len(data_rows)
    outliers: list[dict[str, Any]] = []
    drifts: list[dict[str, Any]] = []
    missing_patterns: dict[str, Any] = {}
    confounder_cols = [h for h in headers if any(tok in h.lower() for tok in CONFOUNDER_COL_TOKENS)]
    batch_shifts: list[dict[str, Any]] = []
    saturations: list[dict[str, Any]] = []
    control_failures: list[dict[str, Any]] = []
    unit_jumps: list[dict[str, Any]] = []
    control_rows = _find_control_rows(headers, data_rows)

    for c_idx, col in enumerate(headers[:25]):
        vals_with_row: list[tuple[int, float]] = []
        miss_rows: list[int] = []
        for r_idx, row in enumerate(data_rows):
            raw = row[c_idx].strip() if c_idx < len(row) else ""
            if raw.lower() in MISSING_TOKENS:
                miss_rows.append(r_idx + 2)
                continue
            try:
                v = float(raw)
                if math.isfinite(v):
                    vals_with_row.append((r_idx + 2, v))
            except ValueError:
                continue

        if miss_rows:
            max_run = cur_run = 1
            for i in range(1, len(miss_rows)):
                if miss_rows[i] == miss_rows[i - 1] + 1:
                    cur_run += 1
                    max_run = max(max_run, cur_run)
                else:
                    cur_run = 1
            missing_patterns[col] = {"missing_count": len(miss_rows), "missing_rate": round(len(miss_rows) / max(n_rows, 1), 3), "max_contiguous_run": max_run}

        if len(vals_with_row) < 5:
            continue
        ys = [v for _, v in vals_with_row]
        xs = [float(r) for r, _ in vals_with_row]
        s_ys = sorted(ys)
        med = statistics.median(s_ys)
        abs_devs = sorted(abs(v - med) for v in s_ys)
        mad = statistics.median(abs_devs)
        q1 = s_ys[len(s_ys) // 4]
        q3 = s_ys[(3 * len(s_ys)) // 4]
        iqr = q3 - q1

        # 1. IQR & MAD robust Z-score outliers
        for line_no, v in vals_with_row:
            rz = (0.6745 * (v - med) / mad) if mad > 1e-12 else 0.0
            iqr_flag = iqr > 1e-12 and (v < q1 - 1.5 * iqr or v > q3 + 1.5 * iqr)
            mad_flag = abs(rz) > 3.5
            if iqr_flag or mad_flag:
                outliers.append({
                    "file": rel,
                    "column": col,
                    "csv_line": line_no,
                    "value": v,
                    "median": round(med, 6),
                    "robust_z": round(rz, 2),
                    "rule": "MAD+IQR" if (iqr_flag and mad_flag) else ("MAD>3.5" if mad_flag else "IQR_1.5x"),
                })

        # 2. Saturation / clipping ceiling-floor detector
        if len(set(ys)) >= 3 and col not in confounder_cols:
            hi, lo = s_ys[-1], s_ys[0]
            hi_cnt = sum(1 for v in ys if v == hi)
            lo_cnt = sum(1 for v in ys if v == lo)
            if hi_cnt >= 3 and (hi_cnt / len(ys)) >= 0.15:
                saturations.append({"column": col, "rail": "ceiling", "rail_value": hi, "count": hi_cnt, "fraction": round(hi_cnt / len(ys), 3)})
            if lo_cnt >= 3 and (lo_cnt / len(ys)) >= 0.15:
                saturations.append({"column": col, "rail": "floor", "rail_value": lo, "count": lo_cnt, "fraction": round(lo_cnt / len(ys), 3)})

        # 3. Order-of-magnitude unit-error jump detector (>=50x or <=0.02x vs positive median)
        if col not in confounder_cols and med > 1e-9:
            for line_no, v in vals_with_row:
                if v <= 0:
                    continue
                ratio = v / med
                if ratio >= 50.0 or ratio <= 0.02:
                    unit_jumps.append({
                        "file": rel,
                        "column": col,
                        "csv_line": line_no,
                        "value": v,
                        "median": round(med, 6),
                        "ratio_to_median": round(ratio, 4),
                    })

        # 4. Control / blank row failure detector
        if control_rows and col not in confounder_cols:
            ctrl_vals = [(ln, v) for ln, v in vals_with_row if ln in control_rows]
            non_ctrl_vals = [v for ln, v in vals_with_row if ln not in control_rows]
            non_ctrl_med = statistics.median(non_ctrl_vals) if non_ctrl_vals else med
            if len(ctrl_vals) >= 2:
                c_med = statistics.median(v for _, v in ctrl_vals)
                c_mad = statistics.median(abs(v - c_med) for _, v in ctrl_vals)
                for ln, v in ctrl_vals:
                    lbl = control_rows[ln]
                    is_blank = any(t in lbl.lower() for t in ("blank", "neg", "sham"))
                    c_rz = (0.6745 * (v - c_med) / c_mad) if c_mad > 1e-12 else 0.0
                    elevated_blank = is_blank and non_ctrl_med > 1e-9 and v > 0.2 * non_ctrl_med
                    if abs(c_rz) > 3.5 or elevated_blank:
                        control_failures.append({
                            "file": rel,
                            "column": col,
                            "csv_line": ln,
                            "control_label": lbl,
                            "value": v,
                            "control_median": round(c_med, 6),
                            "sample_median": round(non_ctrl_med, 6),
                            "reason": "elevated_blank_contamination" if elevated_blank else "control_outlier",
                        })

        # 5. Monotonic order/time drift correlation
        r_corr = _pearson(xs, ys)
        if r_corr is not None and abs(r_corr) >= 0.65:
            drifts.append({"column": col, "order_pearson_r": round(r_corr, 3), "direction": "increasing" if r_corr > 0 else "decreasing"})

        # 6. Batch/plate mean shift check against first confounder column
        if confounder_cols and col not in confounder_cols:
            b_col = confounder_cols[0]
            b_idx = headers.index(b_col)
            groups: dict[str, list[float]] = defaultdict(list)
            for line_no, v in vals_with_row:
                row_ref = data_rows[line_no - 2]
                b_val = row_ref[b_idx].strip() if b_idx < len(row_ref) else ""
                if b_val and b_val.lower() not in MISSING_TOKENS:
                    groups[b_val].append(v)
            if 2 <= len(groups) <= 12 and all(len(g) >= 2 for g in groups.values()):
                g_means = {k: statistics.mean(g) for k, g in groups.items()}
                overall_sd = statistics.stdev(ys) if len(ys) >= 2 else 0.0
                spread = max(g_means.values()) - min(g_means.values())
                if overall_sd > 1e-12 and spread > 1.5 * overall_sd:
                    batch_shifts.append({
                        "column": col,
                        "group_col": b_col,
                        "mean_spread_sd_ratio": round(spread / overall_sd, 2),
                        "group_means": {k: round(m, 4) for k, m in list(g_means.items())[:6]},
                    })

    if outliers:
        warnings.append(f"{rel}: detected {len(outliers)} statistical outlier(s) via IQR/MAD (top: {outliers[0]['column']} line {outliers[0]['csv_line']} val={outliers[0]['value']})")
    if saturations:
        warnings.append(f"{rel}: saturation_clipping detected in {[s['column'] for s in saturations[:4]]} (repeated rail value)")
    if unit_jumps:
        warnings.append(f"{rel}: unit_error_jump detected ({len(unit_jumps)} row(s) >=50x or <=0.02x vs median — check mg/ug or dilution slip)")
    if control_failures:
        warnings.append(f"{rel}: control_blank_failure detected in {len(control_failures)} control/blank row(s)")
    if drifts:
        warnings.append(f"{rel}: monotonic row/time drift detected in {[d['column'] for d in drifts[:4]]}")
    if batch_shifts:
        warnings.append(f"{rel}: potential batch/confounder mean shift detected across {batch_shifts[0]['group_col']} in {[b['column'] for b in batch_shifts[:4]]}")

    return {
        "confounder_columns": confounder_cols,
        "outlier_candidates": outliers[:25],
        "saturation_candidates": saturations[:10],
        "unit_jump_candidates": unit_jumps[:15],
        "control_failure_candidates": control_failures[:15],
        "drift_candidates": drifts[:10],
        "batch_shift_candidates": batch_shifts[:10],
        "missing_patterns": missing_patterns,
    }


def inspect_dir(root: Path) -> dict[str, Any]:
    if not root.exists():
        raise FileNotFoundError(f"Input path does not exist: {root}")
    files_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    case_summary: dict[str, Any] | None = None
    ext_counts: dict[str, int] = {}
    total_outliers = 0

    items = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    base = root.parent if root.is_file() else root
    for p in items:
        if any(part in {"__pycache__", ".git"} for part in p.parts) or p.suffix.lower() in {".pyc", ".pyo"}:
            continue
        rel = p.relative_to(base).as_posix()
        ext = p.suffix.lower()
        ext_counts[ext] = ext_counts.get(ext, 0) + 1
        detail: dict[str, Any] = {"path": rel, "bytes": p.stat().st_size, "sha256_16": _sha256_16(p)}
        if ext in {".csv", ".tsv"}:
            delim = "\t" if ext == ".tsv" else ","
            txt = p.read_text(encoding="utf-8-sig", errors="replace")
            rows = list(csv.reader(txt.splitlines(), delimiter=delim))
            headers = [c.strip() for c in rows[0][:25]] if rows else []
            detail["kind"] = "table"
            detail["headers"] = headers[:20]
            detail["row_count"] = max(0, len(rows) - 1)
            miss = sum(1 for r in rows[1:] for c in r if c.strip().lower() in MISSING_TOKENS)
            if miss:
                detail["missing_cells"] = miss
            if len(rows) >= 6 and headers:
                scan = _scan_table_anomalies(headers, rows[1:], rel, warnings)
                detail["anomaly_scan"] = scan
                total_outliers += len(scan["outlier_candidates"])
        elif ext == ".xlsx":
            sheets = _inspect_xlsx_sheets(p)
            detail["kind"] = "workbook"
            detail["sheets"] = sheets
            if len(sheets) > 1:
                warnings.append(f"{rel}: multi-sheet workbook ({len(sheets)} sheets) — inspect all relevant sheets, not only sheet 1")
        elif ext == ".json":
            detail["kind"] = "json"
            try:
                obj = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                if isinstance(obj, dict) and p.name == "case.json" and "case_id" in obj:
                    oc = obj.get("output_contract")
                    case_summary = {
                        "path": rel,
                        "case_id": obj.get("case_id"),
                        "output_contract_keys": (
                            sorted(oc.keys()) if isinstance(oc, dict) else list(oc) if isinstance(oc, list) else type(oc).__name__
                        ),
                    }
            except Exception as exc:
                detail["json_error"] = str(exc)
        else:
            detail["kind"] = "text" if ext in {".md", ".txt", ".m", ".py"} else "other"
        files_out.append(detail)

    return {
        "input_root": str(root),
        "summary": {"total_files": len(files_out), "extension_counts": ext_counts, "statistical_outlier_candidates": total_outliers},
        "case": case_summary,
        "warnings": warnings,
        "files": files_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        report = inspect_dir(args.input_dir)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    rendered = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
