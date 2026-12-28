#!/usr/bin/env python3
"""Deterministic unit/LOD/uncertainty/EU-decimal normalizer for literature-normalize (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

# Base SI multiplicative scales per dimension (case-sensitive!)
UNIT_TABLE: dict[str, tuple[str, float]] = {
    # length -> m
    "nm": ("length", 1e-9), "µm": ("length", 1e-6), "um": ("length", 1e-6), "mm": ("length", 1e-3), "cm": ("length", 1e-2), "m": ("length", 1.0), "km": ("length", 1e3),
    # mass -> kg
    "ng": ("mass", 1e-12), "µg": ("mass", 1e-9), "ug": ("mass", 1e-9), "mg": ("mass", 1e-6), "g": ("mass", 1e-3), "kg": ("mass", 1.0),
    # molar concentration -> mol/L
    "nM": ("molar_conc", 1e-9), "µM": ("molar_conc", 1e-6), "uM": ("molar_conc", 1e-6), "mM": ("molar_conc", 1e-3), "M": ("molar_conc", 1.0),
    # energy -> J
    "meV": ("energy", 1.602176634e-22), "eV": ("energy", 1.602176634e-19), "keV": ("energy", 1.602176634e-16),
    "J": ("energy", 1.0), "kJ": ("energy", 1e3), "kcal": ("energy", 4184.0), "cal": ("energy", 4.184),
    # voltage -> V
    "µV": ("voltage", 1e-6), "mV": ("voltage", 1e-3), "V": ("voltage", 1.0), "kV": ("voltage", 1e3),
    # time -> s
    "ns": ("time", 1e-9), "µs": ("time", 1e-6), "ms": ("time", 1e-3), "s": ("time", 1.0), "min": ("time", 60.0), "h": ("time", 3600.0),
}
CANON_UNIT = {"length": "m", "mass": "kg", "molar_conc": "mol/L", "energy": "J", "voltage": "V", "time": "s", "temperature": "K"}

LOD_RE = re.compile(r"^\s*([<>≤≥]=?)\s*(.+)$")
ASYM_RE = re.compile(r"^\s*([-−+]?\d+(?:[.,]\d+)?)\s*\+\s*(\d+(?:[.,]\d+)?)\s*/?\s*[-−]\s*(\d+(?:[.,]\d+)?)\s*$")
SYM_PM_RE = re.compile(r"^\s*([-−+]?\d+(?:[.,]\d+)?)\s*(?:±|\+/-)\s*(\d+(?:[.,]\d+)?)\s*$")


def parse_number(raw: str, decimal_style: str = "auto") -> tuple[float, str]:
    s = raw.strip().replace("\u2212", "-").replace(" ", "")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            return float(s.replace(".", "").replace(",", ".")), "eu_mixed"
        return float(s.replace(",", "")), "us_mixed"
    if "," in s:
        if decimal_style == "eu" or (decimal_style == "auto" and len(s.split(",")) == 2 and len(s.split(",")[1]) != 3):
            return float(s.replace(",", ".")), "eu_decimal"
        if decimal_style == "auto" and len(s.split(",")[1]) == 3:
            raise ValueError(f"ambiguous comma separator in '{raw}' — specify decimal_style='eu' or 'us'")
        return float(s.replace(",", "")), "us_thousands"
    return float(s), "plain"


def convert_unit(value: float, from_unit: str, to_unit: str) -> float:
    fu, tu = from_unit.strip().replace("μ", "µ"), to_unit.strip().replace("μ", "µ")
    if fu == tu:
        return value
    # Temperature offsets handled explicitly
    if fu in {"°C", "C", "degC", "K", "°F", "F"} and tu in {"°C", "C", "degC", "K", "°F", "F"}:
        k = value + 273.15 if fu in {"°C", "C", "degC"} else ((value - 32.0) * 5.0 / 9.0 + 273.15 if fu in {"°F", "F"} else value)
        return k - 273.15 if tu in {"°C", "C", "degC"} else ((k - 273.15) * 9.0 / 5.0 + 32.0 if tu in {"°F", "F"} else k)
    if fu not in UNIT_TABLE or tu not in UNIT_TABLE:
        raise ValueError(f"unsupported or case-sensitive unit conversion: '{from_unit}' -> '{to_unit}'")
    df, sf = UNIT_TABLE[fu]
    dt, st = UNIT_TABLE[tu]
    if df != dt:
        raise ValueError(f"incompatible dimensions: '{from_unit}' ({df}) vs '{to_unit}' ({dt})")
    return value * (sf / st)


def normalize_record(rec: dict[str, Any]) -> dict[str, Any]:
    raw_val = str(rec.get("raw_value", "")).strip()
    raw_unit = str(rec.get("unit") or "").strip()
    target_unit = str(rec.get("target_unit") or raw_unit).strip()
    dec_style = str(rec.get("decimal_style") or "auto")
    out: dict[str, Any] = {"id": rec.get("id"), "raw_value": raw_val, "raw_unit": raw_unit, "target_unit": target_unit}

    if raw_val.lower() in {"", "na", "n/a", "nan", "nd", "null", "-"}:
        out["status"] = "missing"
        return out

    op = None
    body = raw_val
    m_lod = LOD_RE.match(raw_val)
    if m_lod:
        op, body = m_lod.group(1), m_lod.group(2).strip()
        out["operator"] = op

    m_asym = ASYM_RE.match(body)
    m_sym = SYM_PM_RE.match(body)
    try:
        if m_asym:
            v, _ = parse_number(m_asym.group(1), dec_style)
            up, _ = parse_number(m_asym.group(2), dec_style)
            dn, _ = parse_number(m_asym.group(3), dec_style)
            out["value"] = convert_unit(v, raw_unit, target_unit) if raw_unit else v
            # Temperature deltas scale only by 9/5 or 5/9, not offset
            if raw_unit.replace("°", "") in {"C", "degC", "K"} and target_unit.replace("°", "") in {"C", "degC", "K"}:
                out["err_plus"], out["err_minus"] = up, dn
            else:
                out["err_plus"] = convert_unit(up, raw_unit, target_unit) if raw_unit else up
                out["err_minus"] = convert_unit(dn, raw_unit, target_unit) if raw_unit else dn
            out["status"] = "censored" if op else "normalized_asymmetric"
        elif m_sym:
            v, _ = parse_number(m_sym.group(1), dec_style)
            err, _ = parse_number(m_sym.group(2), dec_style)
            out["value"] = convert_unit(v, raw_unit, target_unit) if raw_unit else v
            if raw_unit.replace("°", "") in {"C", "degC", "K"} and target_unit.replace("°", "") in {"C", "degC", "K"}:
                out["err_pm"] = err
            else:
                out["err_pm"] = convert_unit(err, raw_unit, target_unit) if raw_unit else err
            out["status"] = "censored" if op else "normalized_symmetric"
        else:
            v, fmt = parse_number(body, dec_style)
            out["parse_format"] = fmt
            out["value"] = convert_unit(v, raw_unit, target_unit) if raw_unit else v
            out["status"] = "censored" if op else "normalized"
    except Exception as exc:
        out["status"] = "needs_review"
        out["reason"] = str(exc)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec_json", type=Path, help="JSON list of records or {'records': [...]}")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        raw = json.loads(args.spec_json.read_text(encoding="utf-8"))
        recs = raw.get("records") if isinstance(raw, dict) else raw
        rows = [normalize_record(r) for r in recs]
        report = {"count": len(rows), "needs_review": sum(1 for r in rows if r["status"] == "needs_review"), "records": rows}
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
