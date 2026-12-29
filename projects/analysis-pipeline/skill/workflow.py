"""Replay a two-level comparison with accountable exclusions and validated stage reuse."""
from __future__ import annotations
import argparse
import csv
from collections import defaultdict
from contextlib import closing
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import hashlib
from html import escape
import io
import json
import os
from pathlib import Path
import platform
import sqlite3
from statistics import median
import tempfile
import uuid


def packed(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def load_csv(raw):
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    fields = next(reader, [])
    require(fields and all(fields) and len(set(fields)) == len(fields), "missing or repeated header")
    rows = []
    for i, row in enumerate(reader, 1):
        require(len(row) == len(fields), f"wrong column count at data record {i}")
        rows.append(dict(zip(fields, row)))
    return fields, rows


def quoted(name):
    return '"' + name.replace('"', '""') + '"'


def load_sqlite(raw, table, row_id, workspace):
    require(table and row_id, "SQLite requires table and row_id")
    with tempfile.TemporaryDirectory(dir=workspace) as tmp:
        path = Path(tmp) / "snapshot.db"
        path.write_bytes(raw)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            found = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
                               (table,)).fetchone()
            require(found and found[0] and found[0].upper().startswith("CREATE TABLE"),
                    "expected a physical table")
            fields = [row[1] for row in db.execute("PRAGMA table_info(" + quoted(table) + ")")]
            require(row_id in fields, "absent row id column")
            sql = ("SELECT " + ",".join(map(quoted, fields)) + " FROM " + quoted(table)
                   + " ORDER BY " + quoted(row_id))
            rows = [dict(zip(fields, row)) for row in db.execute(sql)]
            ids = [row[row_id] for row in rows]
            require(None not in ids and len(ids) == len(set(ids)), "row_id not unique or null")
    return fields, rows, sql


def numeric(text):
    try:
        value = Decimal(str(text).strip())
    except InvalidOperation:
        raise ValueError("invalid number") from None
    require("_" not in str(text) and value.is_finite() and abs(value.adjusted()) <= 300,
            "invalid number")
    return value


def tidy(imported, cfg):
    key = cfg["key"]
    axis, target = cfg["axis"], cfg["value"]
    numeric_keys = cfg.get("numeric_keys", [])
    levels = [str(x) for x in cfg["levels"]]
    columns = key + [axis, target]
    require(key and len(columns) == len(set(columns)), "use distinct fields for key, axis and value")
    require(set(numeric_keys) <= set(key), "numeric_keys must belong to key")
    require(set(columns) <= set(imported["fields"]), "required fields missing")
    require(len(levels) == 2 and levels[0] != levels[1], "specify two distinct levels")
    missing = set(cfg.get("missing", ["", "NA"]))
    require(not missing.intersection(levels), "a requested level is a missing-value code")
    result = []
    for number, row in enumerate(imported["rows"], 1):
        fields = {k: str(row[k]).strip() for k in columns}
        item = {"record": number}
        result.append(item)
        absent = [k for k in columns if row[k] is None or fields[k] in missing]
        if absent:
            item.update(state="missing", fields=absent)
            continue
        if fields[axis] not in levels:
            item.update(state="outside", level=fields[axis])
            continue
        try:
            values = []
            for k in key:
                val = fields[k]
                if k in numeric_keys:
                    dec = numeric(val)
                    val = "0" if dec == 0 else format(dec, "f")
                    if "." in val:
                        val = val.rstrip("0").rstrip(".")
                values.append(val)
            measure = numeric(fields[target])
        except ValueError:
            item.update(state="invalid_number")
            continue
        item.update(state="retained", key=values, level=fields[axis], value=str(measure))
    return result


def average(values):
    values = list(values)
    return sum(values, Fraction(0)) / len(values) if values else None


def as_number(value):
    return None if value is None else float(value)


def summary(clean, levels):
    groups = [{}, {}]
    records = defaultdict(list)
    exclusions = defaultdict(list)
    for x in clean:
        if x["state"] != "retained":
            exclusions[x["state"]].append(x["record"])
            continue
        i = levels.index(x["level"])
        key = tuple(x["key"])
        groups[i].setdefault(key, []).append(Fraction(x["value"]))
        records[i, key].append(x["record"])
    common = sorted(groups[0].keys() & groups[1].keys())
    cells = []
    for i, group in enumerate(groups):
        for key, values in sorted(group.items()):
            cells.append(dict(level=levels[i], key=list(key), records=records[i, key],
                              n=len(values), mean=as_number(average(values)),
                              distinct_values=len(set(values)), matched=key in groups[1-i]))
    matched = {}
    for key in common:
        matched[key] = average(groups[1][key]) - average(groups[0][key])
    pairs = [dict(key=list(k), left=records[0, k], right=records[1, k],
                  delta=as_number(matched[k])) for k in common]
    metrics = {}
    for name in ("record", "within_level", "common_key"):
        means = []
        for group in groups:
            if name == "record":
                means.append(average(v for values in group.values() for v in values))
            else:
                keys = common if name == "common_key" else group
                means.append(average(average(group[k]) for k in keys))
        delta = None if None in means else means[1] - means[0]
        if name == "common_key":
            require(average(matched.values()) == delta, "matched contrast failed reconciliation")
        metrics[name] = dict(means=list(map(as_number, means)), delta=as_number(delta))
    sizes = [sum(len(v) for v in group.values()) for group in groups]
    require(sum(sizes) + sum(map(len, exclusions.values())) == len(clean), "row accounting")
    spread = None if not matched else {
        "min": as_number(min(matched.values())), "median": as_number(median(matched.values())),
        "max": as_number(max(matched.values())),
        "negative_fraction": sum(x < 0 for x in matched.values()) / len(matched)
    }
    return dict(rows=len(clean), spread=spread, used=sizes, units=list(map(len, groups)), n_common=len(common),
                larger=sum(d > 0 for d in matched.values()), smaller=sum(d < 0 for d in matched.values()),
                same=sum(d == 0 for d in matched.values()), metrics=metrics, cells=cells,
                pairs=pairs, exclusions=dict(exclusions),
                status="partial" if not common or any(k != "outside" for k in exclusions) else "completed")


LABELS = {"record": "All rows", "within_level": "Each key per level", "common_key": "Common keys"}


def shown(x):
    return "NA" if x is None else f"{x:+.6g}"


def chart(stats, cfg):
    values = [stats["metrics"][name]["delta"] for name in LABELS]
    limit = max((abs(x) for x in values if x is not None), default=0)
    unit = escape(cfg["unit"])
    canvas = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 268" role="img">',
              '<rect width="820" height="268" fill="#f8f8f5"/>',
              '<g font-family="sans-serif" font-size="16" fill="#193c39">',
              f'<text x="22" y="32">Second level minus first ({unit})</text>',
              '<path d="M414 55v178" stroke="#637579"/>',
              '<text x="414" y="252" text-anchor="middle">0</text>']
    for i, (name, value) in enumerate(zip(LABELS, values)):
        y = 82 + i * 60
        canvas.append(f'<text x="22" y="{y+5}">{LABELS[name]}</text>')
        if value is not None:
            x = 414 + 205 * (value / limit if limit else 0)
            color = "#006b64" if value >= 0 else "#a33117"
            canvas.append(f'<line x1="414" x2="{x:.4f}" y1="{y}" y2="{y}" stroke="{color}" stroke-width="2"/>')
            canvas.append(f'<circle id="{name}" cx="{x:.4f}" cy="{y}" r="7" fill="{color}"><title>{value!r}</title></circle>')
        canvas.append(f'<text x="790" y="{y+5}" text-anchor="end">{shown(value)}</text>')
    return ("\n".join(canvas) + "\n</g></svg>\n").encode("utf8")


def report(stats, cfg, image):
    lines = [f"# {cfg['value']} · {cfg['unit']}", "",
             f"比较 {cfg['axis']}，第二组 {cfg['levels'][1]} 减第一组 {cfg['levels'][0]}。",
             f"匹配字段为 {', '.join(cfg['key'])}。各组行数 {stats['used']}，键数 {stats['units']}。",
             "", "| 口径 | 差值 |", "|---|---:|"]
    for name in LABELS:
        delta = stats["metrics"][name]["delta"]
        lines.append(f"| {LABELS[name]} | {shown(delta)} |")
    spread = stats["spread"]
    detail = ("共同键内差值离散度不可计算。" if not spread else
              f"最小值、中位数、最大值依次为 {shown(spread['min'])}、{shown(spread['median'])}、{shown(spread['max'])}。"
              f"负差比例 {spread['negative_fraction']:.2%}。")
    lines += ["", f"共同键 {stats['n_common']} 个。正差 {stats['larger']}，负差 {stats['smaller']}，零差 {stats['same']}。",
              detail,
              "同键同组先取算术均值。共同键限制改变目标总体，须核查选择偏倚和来源差异。",
              "相同字段不证明同一受试单元，也不说明重复值有误。未作因果或显著性推断。",
              f"输入 {stats['rows']} 行，未纳入 {stats['rows'] - sum(stats['used'])} 行。各原因见 stats.json。NA 表示无法计算。",
              f"状态 {stats['status']}。原始行、命中键及每对差值分别见 raw.json、clean.json、stats.json。",
              f"![三种口径](plot.svg)",f"图形 SHA-256 \x60{sha(image)}\x60。"]
    return ("\n".join(lines)+"\n").encode("utf8")



STAGES = ("raw.json", "clean.json", "stats.json", "plot.svg", "report.md")


def run(source, plan, work, stop_after=None, previous=None):
    """Every attempt gets a new directory. Only its final manifest marks a complete run."""
    source, plan, work = map(Path, (source, plan, work))
    require(not source.is_symlink() and not plan.is_symlink(), "pass authorized regular files")
    work.mkdir(parents=True, exist_ok=False)
    state = {"status": "running", "stages": {}, "run": uuid.uuid4().hex}

    def save(name, data):
        temp = work / (name + ".part")
        with temp.open("xb") as handle:
            handle.write(data)
        os.replace(temp, work / name)

    try:
        current = "input"
        cfg = json.loads(plan.read_text(encoding="utf-8-sig"))
        for name in ("key", "levels", "axis", "unit", "value"):
            require(cfg.get(name), f"missing {name}")
        require(isinstance(cfg["levels"], list) and isinstance(cfg["key"], list), "levels and key must be lists")
        require(stop_after in (None, *STAGES), "unknown checkpoint")
        source_type = cfg["format"]
        require(source_type in ("csv", "sqlite"), "expected csv or sqlite")
        if source_type == "sqlite":
            for suffix in ("-wal", "-journal"):
                require(not Path(str(source)+suffix).exists(), "provide a closed SQLite backup")
        raw = source.read_bytes()
        code = Path(__file__).read_bytes()
        state.update(source_sha256=sha(raw), plan_sha256=sha(packed(cfg)), code_sha256=sha(code),
                     python=platform.python_version(), sqlite=sqlite3.sqlite_version)
        save("plan.json", packed(cfg))
        save("workflow.py", code)
        save("source."+source_type, raw)
        save("progress.json", packed(state))
        prior = {}
        if previous is not None:
            previous = Path(previous)
            try:
                prior = json.loads((previous/"progress.json").read_text(encoding="utf8"))
                if not isinstance(prior, dict) or not isinstance(prior.get("stages"), dict):
                    prior = {}
            except (OSError, ValueError):
                state["resume_note"] = "No readable checkpoint manifest. Full run."
        allow = bool(prior)
        dep = sha(packed([state["source_sha256"], state["code_sha256"], state["python"], state["sqlite"]]))
        levels = [str(x) for x in cfg["levels"]]
        for current in STAGES:
            relevant = {
                "raw.json": ("format", "table", "row_id"),
                "clean.json": ("key", "numeric_keys", "axis", "value", "levels", "missing"),
                "stats.json": ("levels",),
                "plot.svg": ("unit",),
                "report.md": tuple(cfg)
            }
            fields = {k: cfg.get(k) for k in relevant[current]}
            fingerprint = sha(packed([dep, current, fields]))
            reuse = False
            cached = prior.get("stages", {}).get(current)
            if allow and isinstance(cached, dict) and cached.get("input") == fingerprint:
                file = previous / current
                try:
                    if file.is_file() and not file.is_symlink():
                        data = file.read_bytes()
                        reuse = sha(data) == cached.get("sha256")
                except OSError:
                    pass
            if not reuse:
                allow = False
                if current == "raw.json":
                    if source_type == "sqlite":
                        columns, rows, sql = load_sqlite(raw, cfg["table"], cfg["row_id"], work)
                    else:
                        columns, rows = load_csv(raw)
                        sql = None
                    data = packed(dict(fields=columns, rows=rows, sql=sql))
                elif current == "clean.json":
                    data = packed(tidy(imported, cfg))
                elif current == "stats.json":
                    data = packed(summary(clean, levels))
                elif current == "plot.svg":
                    data = chart(stats, cfg)
                else:
                    data = report(stats, cfg, image)
            if current == "raw.json":
                imported = json.loads(data)
            elif current == "clean.json":
                clean = json.loads(data)
            elif current == "stats.json":
                stats = json.loads(data)
            elif current == "plot.svg":
                image = data
            save(current, data)
            checksum = sha(data)
            state["stages"][current] = dict(input=fingerprint, sha256=checksum,
                                           action="reused" if reuse else "computed")
            dep = sha(packed([fingerprint, checksum]))
            save("progress.json", packed(state))
            if stop_after == current and current != STAGES[-1]:
                state.update(status="interrupted", last=current)
                save("progress.json", packed(state))
                return state
        state.update(status=stats["status"])
        save("progress.json", packed(state))
        return state
    except Exception as exc:
        state.update(status="failed", stage=current, error=type(exc).__name__)
        save("progress.json", packed(state))
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("out", type=Path, help="new local run directory")
    parser.add_argument("--previous", type=Path, help="prior trusted checkpoint directory")
    parser.add_argument("--stop-after", choices=STAGES[:-1], help="deliberate checkpoint")
    args = parser.parse_args()
    try:
        result = run(args.source, args.plan, args.out, args.stop_after, args.previous)
    except (ValueError, TypeError, KeyError, sqlite3.Error, csv.Error, OSError) as exc:
        parser.exit(2, f"Cannot finish: {type(exc).__name__} {exc}\n")
    print(result["status"], {k: v["action"] for k, v in result["stages"].items()})


if __name__ == "__main__":
    main()

