#!/usr/bin/env python3
"""Publication-figure preflight & data-to-visual verifier for evidence-plots (stdlib-only)."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

NUM_RE = re.compile(r"^[-−+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?$")
UNIT_HINT_RE = re.compile(r"\(([^)]+)\)|\b(?:mV|V|nm|µm|um|mm|cm|m|ppm|ppb|%|s|ms|min|h|K|°C|kg|mg|mM|µM)\b")
RED_HEX_RE = re.compile(r"#(?:[cd-f][0-9a-f][0-4][0-9a-f][0-4][0-9a-f]|ff0000|d62728|e41a1c)", re.IGNORECASE)
GREEN_HEX_RE = re.compile(r"#(?:[0-4][0-9a-f][9a-f][0-9a-f][0-5][0-9a-f]|00ff00|2ca02c|4daf4a)", re.IGNORECASE)
ERR_CUE_RE = re.compile(r"\b(?:SD|SEM|SE|95%\s*CI|CI|IQR|n\s*=\s*\d+)\b", re.IGNORECASE)


def preflight_svg(svg_path: Path, data_csv: Path | None = None) -> dict[str, Any]:
    raw = svg_path.read_text(encoding="utf-8", errors="replace")
    warnings: list[str] = []
    if "<!ENTITY" in raw:
        return {"status": "blocked", "warnings": ["XML ENTITY declaration blocked"]}
    root = ET.fromstring(raw)

    texts = ["".join(el.itertext()).strip() for el in root.iter() if el.tag.split("}")[-1] == "text"]
    texts = [t for t in texts if t]
    joined = " | ".join(texts)

    # 1. Axis units & error-bar/n annotation cues
    has_units = bool(UNIT_HINT_RE.search(joined))
    has_err_or_n = bool(ERR_CUE_RE.search(joined))
    if not has_units:
        warnings.append("no_axis_unit_detected_in_svg_text: verify axis labels include explicit units")
    if not has_err_or_n:
        warnings.append("no_error_bar_or_n_annotation_in_svg: verify SD/SE/CI and n appear in plot or caption")

    # 2. Truncated-axis check when bar <rect> primitives are present alongside numeric ticks
    numeric_ticks = []
    for t in texts:
        nt = t.replace("\u2212", "-")
        if NUM_RE.match(nt):
            try:
                numeric_ticks.append(float(nt))
            except ValueError:
                pass
    bar_rects = sum(1 for el in root.iter() if el.tag.split("}")[-1] == "rect" and el.attrib.get("height"))
    truncated_risk = bool(bar_rects >= 3 and numeric_ticks and min(numeric_ticks) > 0)
    if truncated_risk:
        warnings.append(f"possible_truncated_bar_axis: {bar_rects} rect(s) with min numeric tick {min(numeric_ticks)} > 0")

    # 3. Colorblind red+green pairing check
    has_red = bool(RED_HEX_RE.search(raw))
    has_green = bool(GREEN_HEX_RE.search(raw))
    if has_red and has_green:
        warnings.append("colorblind_red_green_warning: both red and green hex hues detected — pair with distinct markers/linestyles/labels")

    # 4. Optional SVG vs source CSV numerical spot-check
    csv_match: dict[str, Any] = {}
    if data_csv and data_csv.exists():
        rows = list(csv.reader(data_csv.read_text(encoding="utf-8-sig", errors="replace").splitlines()))
        csv_nums = set()
        for r in rows[1:]:
            for cell in r:
                c = cell.strip().replace("\u2212", "-")
                if NUM_RE.match(c):
                    csv_nums.add(c)
        svg_num_set = {t.replace("\u2212", "-") for t in texts if NUM_RE.match(t.replace("\u2212", "-"))}
        overlap = sorted(csv_nums & svg_num_set)
        csv_match = {"csv_numeric_tokens": len(csv_nums), "svg_numeric_tokens": len(svg_num_set), "exact_overlap_count": len(overlap)}

    return {
        "svg": str(svg_path),
        "text_elements": len(texts),
        "rect_count": bar_rects,
        "has_units": has_units,
        "has_err_or_n": has_err_or_n,
        "possible_truncated_bar_axis": truncated_risk,
        "red_green_pair_detected": has_red and has_green,
        "csv_cross_check": csv_match,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg", type=Path)
    parser.add_argument("--data", type=Path, default=None, help="Optional source CSV for numeric cross-check")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        report = preflight_svg(args.svg, args.data)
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
