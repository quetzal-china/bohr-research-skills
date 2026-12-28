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
    # power -> W (case-sensitive: mW vs MW = 1e9x!)
    "µW": ("power", 1e-6), "uW": ("power", 1e-6), "mW": ("power", 1e-3), "W": ("power", 1.0), "kW": ("power", 1e3), "MW": ("power", 1e6),
    # time -> s
    "ns": ("time", 1e-9), "µs": ("time", 1e-6), "ms": ("time", 1e-3), "s": ("time", 1.0), "min": ("time", 60.0), "h": ("time", 3600.0),
}
CANON_UNIT = {"length": "m", "mass": "kg", "molar_conc": "mol/L", "energy": "J", "voltage": "V", "power": "W", "time": "s", "temperature": "K"}
CASE_SENSITIVE_TRAPS = {"MM": "suspicious 'MM' (megamolar?) — verify whether source meant 'mM' (millimolar)"}

LOD_RE = re.compile(r"^\s*([<>≤≥]=?)\s*(.+)$")
ASYM_RE = re.compile(r"^\s*([-−+]?\d+(?:[.,]\d+)?)\s*\+\s*(\d+(?:[.,]\d+)?)\s*/?\s*[-−]\s*(\d+(?:[.,]\d+)?)\s*$")
SYM_PM_RE = re.compile(r"^\s*([-−+]?\d+(?:[.,]\d+)?)\s*(?:±|\+/-)\s*(\d+(?:[.,]\d+)?)\s*$")
IQR_RE = re.compile(
    r"^\s*([-−+]?\d+(?:[.,]\d+)?)\s*[\[(]\s*(?:IQR\s*[:=]?\s*)?([-−+]?\d+(?:[.,]\d+)?)\s*(?:,|–|—|to|-)\s*([-−+]?\d+(?:[.,]\d+)?)\s*[\])]\s*$",
    re.I,
)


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


def convert_unit(value: float, from_unit: str, to_unit: str, *, temperature_mode: str = "absolute") -> float:
    fu, tu = from_unit.strip().replace("μ", "µ"), to_unit.strip().replace("μ", "µ")
    if fu in CASE_SENSITIVE_TRAPS:
        raise ValueError(CASE_SENSITIVE_TRAPS[fu])
    if fu == tu:
        return value
    # Temperature offsets vs temperature deltas handled explicitly!
    if fu in {"°C", "C", "degC", "K", "°F", "F"} and tu in {"°C", "C", "degC", "K", "°F", "F"}:
        if temperature_mode == "delta":
            dk = value * 5.0 / 9.0 if fu in {"°F", "F"} else value
            return dk * 9.0 / 5.0 if tu in {"°F", "F"} else dk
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
    temp_mode = str(rec.get("temperature_mode") or ("delta" if rec.get("is_delta") else "absolute")).lower()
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
    m_iqr = IQR_RE.match(body)
    try:
        if m_asym:
            v, _ = parse_number(m_asym.group(1), dec_style)
            up, _ = parse_number(m_asym.group(2), dec_style)
            dn, _ = parse_number(m_asym.group(3), dec_style)
            out["value"] = convert_unit(v, raw_unit, target_unit, temperature_mode=temp_mode) if raw_unit else v
            out["err_plus"] = convert_unit(up, raw_unit, target_unit, temperature_mode="delta") if raw_unit else up
            out["err_minus"] = convert_unit(dn, raw_unit, target_unit, temperature_mode="delta") if raw_unit else dn
            out["status"] = "censored" if op else "normalized_asymmetric"
        elif m_sym:
            v, _ = parse_number(m_sym.group(1), dec_style)
            err, _ = parse_number(m_sym.group(2), dec_style)
            out["value"] = convert_unit(v, raw_unit, target_unit, temperature_mode=temp_mode) if raw_unit else v
            out["err_pm"] = convert_unit(err, raw_unit, target_unit, temperature_mode="delta") if raw_unit else err
            out["status"] = "censored" if op else "normalized_symmetric"
        elif m_iqr:
            v, _ = parse_number(m_iqr.group(1), dec_style)
            q1, _ = parse_number(m_iqr.group(2), dec_style)
            q3, _ = parse_number(m_iqr.group(3), dec_style)
            out["value"] = convert_unit(v, raw_unit, target_unit, temperature_mode=temp_mode) if raw_unit else v
            out["interval_low"] = convert_unit(q1, raw_unit, target_unit, temperature_mode=temp_mode) if raw_unit else q1
            out["interval_high"] = convert_unit(q3, raw_unit, target_unit, temperature_mode=temp_mode) if raw_unit else q3
            out["status"] = "censored" if op else "normalized_interval"
        else:
            v, fmt = parse_number(body, dec_style)
            out["parse_format"] = fmt
            out["value"] = convert_unit(v, raw_unit, target_unit, temperature_mode=temp_mode) if raw_unit else v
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
