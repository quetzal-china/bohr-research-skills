"""Map a panel's observed pixels to bounded quantitative readings. Python 3.10+."""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path


def finite(x):
    if isinstance(x, bool) or not math.isfinite(float(x)):
        raise ValueError("Expected a finite number")
    return float(x)


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fit(ticks, kind):
    def transform(v):
        return math.log10(v) if kind == "log" else v
    x0, y0 = ticks[0]
    x1, y1 = ticks[-1]
    slope = (transform(y1) - transform(y0)) / (x1 - x0)
    error = max(abs(x0 + (transform(y) - transform(y0)) / slope - x) for x, y in ticks)
    return dict(model=kind, pixel0=x0, pixel1=x1, transformed0=transform(y0), slope=slope,
                max_residual_px=error)


def calibrate(spec):
    ticks = sorted((finite(p), finite(v)) for p, v in spec["ticks"])
    if len(ticks) < 2 or any(a[0] == b[0] for a, b in zip(ticks, ticks[1:])):
        raise ValueError("Need two or more distinct tick positions")
    direction = ticks[-1][1] - ticks[0][1]
    if any((b[1]-a[1])*direction <= 0 for a, b in zip(ticks, ticks[1:])):
        raise ValueError("Inspect nonmonotone, broken or duplicate ticks")
    tolerance = finite(spec.get("tick_px", 1))
    if tolerance <= 0:
        raise ValueError("Missing tick uncertainty")
    requested = spec.get("scale", "auto")
    options = ["linear"]
    if all(v > 0 for _, v in ticks):
        options.append("log")
    models = [fit(ticks, k) for k in options if requested in ("auto", k)]
    ok = [m for m in models if m["max_residual_px"] <= tolerance]
    if requested == "auto" and len(ticks) < 3:
        raise ValueError("Two ticks do not establish scale type")
    if not ok:
        raise ValueError("Inconsistent calibration. Check ticks, units, scale or axis breaks")
    if len(ok) > 1:
        raise ValueError("Scale ambiguous at the declared tick resolution")
    return dict(**ok[0], ticks=ticks, tick_px=tolerance, unit=spec.get("unit") or None,
                two_tick_only=len(ticks) == 2, scale_source="tested" if requested == "auto" else "given")


def value(axis, pixel):
    u = axis["transformed0"] + (pixel - axis["pixel0"]) * axis["slope"]
    y = 10**u if axis["model"] == "log" else u
    if not math.isfinite(y) or (axis["model"] == "log" and y == 0):
        raise ValueError("Unrepresentable range")
    return y


def interval(axis, p, radius):
    p, radius = finite(p), finite(radius)
    if radius < 0.5:
        raise ValueError("Specify a reading allowance of at least half a pixel")
    if p < axis["pixel0"] or p > axis["pixel1"]:
        raise ValueError("Outside calibrated span")
    half = radius + axis["tick_px"] + axis["max_residual_px"]
    lo, hi = sorted([value(axis, p-half), value(axis, p+half)])
    v = value(axis, p)
    if not lo < v < hi:
        raise ValueError("Cannot resolve interval")
    step = Decimal(1).scaleb(math.floor(math.log10(min(v-lo, hi-v))))
    def bounded(a, rounding):
        return float(Decimal(format(a, '.15g')).quantize(step, rounding=rounding))
    # Outward rounding for bounds. Raw diagnostics remain in pixel coordinates.
    return dict(value=float(Decimal(str(v)).quantize(step)), lo=bounded(lo, ROUND_FLOOR),
                hi=bounded(hi, ROUND_CEILING), unit=axis["unit"], px=p, allowance_px=half)


def markers(image, spec):
    """Inset square footprint, then 8-connected core centroids. No table or x-grid supplied."""
    from PIL import Image, ImageChops, ImageFilter
    left, top, right, bottom = spec["roi"]
    if not 0 <= left < right <= image.width or not 0 <= top < bottom <= image.height:
        raise ValueError("ROI must lie inside the image")
    layers = image.crop(spec["roi"]).convert("RGB").split()
    mask = Image.new("L", layers[0].size, color=255)
    for channel, (low, high) in zip(layers, spec["rgb"], strict=True):
        if not 0 <= low <= high <= 255:
            raise ValueError("Invalid colour interval")
        mask = ImageChops.darker(mask, channel.point([255 if low <= i <= high else 0 for i in range(256)]))
    width = spec.get("core_px", 3)
    if width not in (3, 5, 7, 9):
        raise ValueError("Use an odd 3 to 9 px footprint")
    core = mask.filter(ImageFilter.MinFilter(width))
    visited = bytearray(core.tobytes())
    w,h = core.size
    low, high = spec["core_area"]
    for start in range(len(visited)):
        if not visited[start]:
            continue
        visited[start] = 0
        work = [start]
        points = []
        while work:
            current = work.pop()
            x,y = current % w, current // w
            points.append((x,y))
            for dy in (-1,0,1):
                for dx in (-1,0,1):
                    other = current + dx + w*dy
                    if 0 <= x+dx < w and 0 <= y+dy < h and visited[other]:
                        visited[other] = 0
                        work.append(other)
        xs,ys = zip(*points)
        area = len(points)
        x,y = sum(xs)/area, sum(ys)/area
        obs = dict(pixel=[left+x, top+y], core_area=area,
                   core_box=[left+min(xs), top+min(ys), left+max(xs), top+max(ys)])
        edge = width//2
        if min(min(xs),min(ys),w-1-max(xs),h-1-max(ys)) < edge:
            obs["why"] = "near_crop"
        elif not low <= area <= high:
            obs["why"] = "core_size"
        elif max(max(xs)-min(xs),max(ys)-min(ys)) > spec["max_span"]:
            obs["why"] = "merged_or_line"
        yield obs


def read_panel(plan, image=None):
    axes, issues, data = {}, [], []
    ids=[s["id"] for s in plan["series"]]
    if any(not isinstance(i,str) or not i.strip() for i in ids) or len(ids)!=len(set(ids)):
        raise ValueError("Provide distinct series identifiers for a panel")
    if not plan.get("panel") or not plan.get("source"):
        raise ValueError("Provide a panel and source locator")
    for name, spec in plan["axes"].items():
        try:
            axes[name] = calibrate(spec)
        except (ValueError, KeyError, TypeError, OverflowError) as e:
            issues.append(dict(axis=name, why=str(e)))
    pixels = None
    if image:
        from PIL import Image
        with Image.open(image) as img:
            if list(img.size) != plan["size"]:
                raise ValueError("Use the frame on which the pixels were measured")
            pixels = img.convert("RGB")
    for s in plan["series"]:
        key = s["id"]
        sx, sy = s["axes"]
        if sx not in axes or sy not in axes:
            issues.append(dict(series=key, why="axis_unresolved"))
            continue
        if "points" in s:
            observations = s["points"]
        elif pixels:
            observations = sorted(markers(pixels,s),key=lambda p:p["pixel"])
        else:
            issues.append(dict(series=key, why="no_image_or_points"))
            continue
        if not observations:
            issues.append(dict(series=key, why="no_observations"))
        for i, obs in enumerate(observations,1):
            record = dict(series=key, index=i, axes=s["axes"], evidence=obs)
            try:
                if obs.get("why"):
                    raise ValueError(obs["why"])
                x,y = map(finite,obs["pixel"])
                if plan.get("size") and not (0 <= x < plan["size"][0] and 0 <= y < plan["size"][1]):
                    raise ValueError("Point outside image")
                record["x"] = interval(axes[sx],x,s["read_px"])
                record["y"] = interval(axes[sy],y,s["read_px"])
            except (ValueError, TypeError, KeyError, OverflowError, ArithmeticError) as e:
                issues.append(dict(**record, why=str(e)))
                continue
            data.append(record)
    missing_units = [k for k,a in axes.items() if not a["unit"]]
    return dict(panel=plan["panel"], frame=plan.get("size"), source=plan["source"], axes=axes,
                image_sha256=file_hash(image) if image else None, data=data, issues=issues,
                missing_units=missing_units, status="partial" if issues or missing_units or not data else "read",
                limits="Pixel sensitivity only. Inspect figure semantics and missing or merged symbols.")


def reconcile(report, table):
    """Match on declared series and x location only. Keep every supplied row and unmatched observation."""
    index=defaultdict(list)
    for point in report["data"]:
        index[point["series"]].append(point)
    rows, used, contested = [], Counter(), set()
    for ordinal, item in enumerate(table, 1):
        row = dict(ordinal=ordinal, original=item)
        rows.append(row)
        try:
            series=item["series"]
            if not item.get("locator") or item.get("panel") != report["panel"]:
                row["state"]="unbound_source"
                continue
            x=finite(item["x"])
            if not index.get(series):
                row["state"]="no_series"
                continue
            candidates=[p for p in index[series] if p["x"]["unit"] and p["y"]["unit"]
                        and p["x"]["unit"] == item.get("x_unit") and p["y"]["unit"] == item.get("y_unit")]
            if not candidates:
                row["state"]="check_units"
                continue
            candidates=[p for p in candidates if p["x"]["lo"] <= x <= p["x"]["hi"]]
            row["candidate_indices"]=[p["index"] for p in candidates]
            if len(candidates)!=1:
                contested.update((series,p["index"]) for p in candidates)
                row["state"]="ambiguous" if candidates else "unmatched"
                continue
            point=candidates[0]
            row["index"]=point["index"]
            used[(series,point["index"])]+=1
            baseline=finite(item["y"])
            row["state"]="inside" if point["y"]["lo"]<=baseline<=point["y"]["hi"] else "discrepancy"
            row["estimate"]=point["y"]
        except (KeyError,ValueError,TypeError):
            row["state"]="invalid_or_missing"
    for row in rows:
        if "index" in row:
            key=(row["original"]["series"],row["index"])
            if used[key]>1 or key in contested:
                row["state"]="multiple_rows"
    return dict(rows=rows, summary=dict(Counter(r["state"] for r in rows)),
                unused=[[p["series"],p["index"]] for p in report["data"] if not used[p["series"],p["index"]]])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--image",type=Path)
    parser.add_argument("--table",type=Path)
    args=parser.parse_args()
    try:
        plan=json.loads(args.plan.read_text(encoding="utf-8-sig"))
        result=read_panel(plan,args.image)
        result["plan_sha256"]=file_hash(args.plan)
        if args.table:
            with args.table.open(encoding="utf-8-sig",newline="") as stream:
                result["table"]=reconcile(result,csv.DictReader(stream))
            result["table"]["sha256"]=file_hash(args.table)
            if result["table"]["unused"] or set(result["table"]["summary"]) != {"inside"}:
                result["status"]="partial"
        args.out.parent.mkdir(parents=True,exist_ok=True)
        with args.out.open("x",encoding="utf8") as stream:
            json.dump(result,stream,ensure_ascii=False,indent=2,allow_nan=False)
        print(result["status"],len(result["data"]),"points",len(result["issues"]),"exceptions")
    except (KeyError,OSError,TypeError,ValueError,ImportError,OverflowError) as e:
        parser.exit(2, f"Cannot complete reading: {e}\n")


if __name__=="__main__":
    main()

