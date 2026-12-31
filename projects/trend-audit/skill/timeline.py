"""Compare annual shares under declared term rules. No inference of scientific quality."""
import argparse
import csv
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path


def norm(t):
    # Only expand simple text markup. Preserve scientific notation and unknown commands.
    for _ in range(4):
        if "\\" not in t:
            break
        t = re.sub(r"\\(?:textbf|textit|underline|emph)\{([^{}]*)\}", r"\1", t)
    return " ".join(unicodedata.normalize("NFKC", t).casefold().split())


def contains(text, term):
    # Latin word boundaries keep 'rag' out of 'storage'. Chinese uses literal containment.
    edge = r"[a-z0-9_]"
    left = r"(?<![a-z0-9_])" if re.match(edge, term) else ""
    right = r"(?![a-z0-9_])" if re.match(edge, term[-1]) else ""
    return bool(re.search(left + re.escape(term) + right, text))


def label(row, core, alternatives):
    title, abstract = (norm(row.get(k) or "") for k in ("title", "abstract"))
    found = {k: [w for w in words if contains(txt, w)]
             for k, txt, words in (("title_core", title, core), ("title_alias", title, alternatives),
                                   ("abstract_core", abstract, core), ("abstract_alias", abstract, alternatives))}
    a, b, c, d = map(bool, found.values())
    return found, (a, a or (b and c), a or b, a or b or c or d)


METRICS = ("core", "corroborated", "broad", "anywhere")


def analyse(rows, spec):
    core, aliases = ([norm(t) for t in spec.get(k, [])] for k in ("core", "aliases"))
    if not core or "" in core + aliases or set(core) & set(aliases):
        raise ValueError("Use distinct terms and at least one nonempty core expression")
    data, review, seen, duplicate = defaultdict(list), [], defaultdict(list), []
    for i, r in enumerate(rows, 1):
        key = (r.get("id") or "").strip()
        if not key:
            review.append([i, "missing_id"])
            continue
        seen[key].append((i, r))
    for key, group in seen.items():
        if len({tuple(sorted((k, val or "") for k, val in r.items() if k != "source"))
                for _, r in group}) > 1:
            review.append([key, "conflicting_rows", [i for i, _ in group]])
            continue
        i, row = group[0]
        for j, _ in group[1:]:
            duplicate.append([j, i, key])
        year = (row.get("year") or "").strip()
        if not re.fullmatch(r"[12]\d{3}", year) or not norm(row.get("title") or ""):
            review.append([key, "year_or_title_missing"])
            continue
        found, flags = label(row, core, aliases)
        data[int(year)].append(dict(id=key, row=i, matches=found, **dict(zip(METRICS,flags)),
                                    source=row.get("source") or f"record {i}",
                                    abstract_available=bool(norm(row.get("abstract") or ""))))
    return summarize(data, review, duplicate, spec)


def summarize(data, review, duplicate, spec):
    by_year = []
    for year in sorted(data):
        group = data[year]
        n = len(group)
        counts = {k: sum(row[k] for row in group) for k in METRICS}
        pct = {k: round(v * 100 / n, 5) for k, v in counts.items()}
        first = {k: next((r["id"] for r in sorted(group, key=lambda r: r["id"]) if r[k]), None)
                 for k in METRICS}
        by_year.append(dict(year=year, n=n, abstract_n=sum(r["abstract_available"] for r in group),
                            count=counts, pct=pct, examples=first))
    shifts = []
    for prev, cur in zip(by_year, by_year[1:]):
        delta = {k: cur["count"][k]*prev["n"] - prev["count"][k]*cur["n"] for k in METRICS}
        signs = {k: (v > 0) - (v < 0) for k, v in delta.items()}
        changes = {k: round(v*100/(prev["n"]*cur["n"]), 4) for k,v in delta.items()}
        shifts.append(dict(years=[prev["year"], cur["year"]], delta_pp=changes,
            skipped_years=cur["year"]-prev["year"]-1, direction_sensitive=len(set(signs.values()))>1,
            count_share_reversal=[k for k in METRICS if signs[k]*(cur["count"][k]-prev["count"][k]) < 0]))
    return dict(scope=spec, annual=by_year, transitions=shifts, review=review, duplicate_of=duplicate,
                evidence={str(k):v for k,v in data.items()},
                limitations=["Term occurrence does not establish research focus, novelty or a gap.",
                             "No imputation of absent years or missing abstracts. Check coverage before inference."])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("rules", type=Path)
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument("--out", dest="out_opt", type=Path, help="Output JSON path (alternative to positional out)")
    args = parser.parse_args()
    out_path = args.out_opt or args.out
    if out_path is None:
        parser.error("Provide an output path positionally or via --out")
    with args.csv.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        if not {"id","year","title"} <= set(rows.fieldnames or []):
            parser.error("CSV needs id, year, title, optional abstract and source")
        report = analyse(rows, json.loads(args.rules.read_text(encoding="utf-8-sig")))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("x", encoding="utf-8") as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
    print("years",len(report["annual"]),"review",len(report["review"]),"duplicates",len(report["duplicate_of"]))


if __name__ == "__main__":
    main()

