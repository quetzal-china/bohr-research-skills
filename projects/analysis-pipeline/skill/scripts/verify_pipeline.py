#!/usr/bin/env python3
"""Multi-step DAG lineage, sample-flow conservation, and replay checksum verifier (stdlib-only)."""
from __future__ import annotations

import argparse
from collections import defaultdict, deque
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sys
from typing import Any


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_pipeline(
    manifest_or_result: dict[str, Any],
    base_dir: Path | None = None,
    raw_csv: Path | None = None,
    value_col: str | None = None,
) -> dict[str, Any]:
    """Verify DAG acyclicity, step I/O & checksums, sample-flow conservation, and optional CSV recomputation."""
    warnings: list[str] = []
    steps = manifest_or_result.get("steps") or manifest_or_result.get("pipeline_steps") or []
    step_ids: list[str] = []
    deps: dict[str, list[str]] = {}
    in_deg: dict[str, int] = {}
    adj: dict[str, list[str]] = defaultdict(list)

    if isinstance(steps, list):
        for idx, st in enumerate(steps):
            if not isinstance(st, dict):
                continue
            sid = str(st.get("id") or st.get("step_id") or st.get("name") or f"step_{idx+1}")
            if sid in in_deg:
                warnings.append(f"duplicate_step_id: {sid}")
            step_ids.append(sid)
            in_deg.setdefault(sid, 0)
            raw_deps = st.get("depends_on") or st.get("inputs_from") or []
            if isinstance(raw_deps, str):
                raw_deps = [raw_deps]
            deps[sid] = [str(d) for d in raw_deps if isinstance(d, str) and d.strip()]

        known = set(step_ids)
        for sid, dlist in deps.items():
            for d in dlist:
                if d not in known:
                    warnings.append(f"dangling_dependency: step '{sid}' depends on unknown step '{d}'")
                else:
                    adj[d].append(sid)
                    in_deg[sid] = in_deg.get(sid, 0) + 1

        # Topological sort (Kahn) for acyclicity
        q = deque(s for s in step_ids if in_deg.get(s, 0) == 0)
        topo: list[str] = []
        while q:
            cur = q.popleft()
            topo.append(cur)
            for nxt in adj[cur]:
                in_deg[nxt] -= 1
                if in_deg[nxt] == 0:
                    q.append(nxt)
        dag_acyclic = len(topo) == len(set(step_ids))
        if not dag_acyclic:
            warnings.append("dag_cycle_detected: pipeline steps contain a dependency cycle")

        # Sample-flow conservation & artifact checksum checks
        flow_checks = 0
        checksum_verified = 0
        for st in steps:
            if not isinstance(st, dict):
                continue
            sid = str(st.get("id") or st.get("step_id") or st.get("name") or "step")
            op = str(st.get("op") or st.get("kind") or st.get("type") or "").lower()
            n_in = st.get("n_in") if type(st.get("n_in")) is int else st.get("rows_in")
            n_out = st.get("n_out") if type(st.get("n_out")) is int else st.get("rows_out")
            n_drop = st.get("n_dropped") if type(st.get("n_dropped")) is int else st.get("rows_dropped")
            if type(n_in) is int and type(n_out) is int:
                flow_checks += 1
                if type(n_drop) is int and n_in - n_drop != n_out:
                    warnings.append(f"sample_flow_mismatch({sid}): n_in({n_in}) - n_dropped({n_drop}) != n_out({n_out})")
                if op in {"filter", "clean", "dedup", "subset"} and n_out > n_in:
                    warnings.append(f"unexpected_row_inflation({sid}): {op} increased rows {n_in} -> {n_out}")
                if op in {"join", "merge"} and n_out > n_in and not st.get("expected_cardinality"):
                    warnings.append(f"unexplained_join_inflation({sid}): join expanded rows {n_in} -> {n_out} without declared cardinality")

            # Checksum verification for declared output artifacts
            arts = st.get("artifacts") or st.get("outputs") or []
            if isinstance(arts, dict):
                arts = [{"path": k, "sha256": v} if isinstance(v, str) else v for k, v in arts.items()]
            if isinstance(arts, list) and base_dir is not None:
                for art in arts:
                    if not isinstance(art, dict) or not isinstance(art.get("path"), str):
                        continue
                    p = Path(art["path"])
                    target = p if p.is_absolute() else (base_dir / p)
                    if not target.is_file():
                        warnings.append(f"missing_step_artifact({sid}): {art['path']}")
                    elif isinstance(art.get("sha256"), str) and len(art["sha256"]) == 64:
                        actual = _sha256(target)
                        if actual != art["sha256"].lower():
                            warnings.append(f"checksum_mismatch({sid}): {art['path']} expected {art['sha256'][:12]} got {actual[:12]}")
                        else:
                            checksum_verified += 1
    else:
        topo, dag_acyclic, flow_checks, checksum_verified = [], True, 0, 0

    # Optional independent CSV recomputation
    recomputed: dict[str, Any] = {}
    if raw_csv is not None and raw_csv.is_file():
        delim = "\t" if raw_csv.suffix.lower() == ".tsv" else ","
        rows = list(csv.DictReader(raw_csv.read_text(encoding="utf-8-sig", errors="replace").splitlines(), delimiter=delim))
        recomputed["raw_csv_rows"] = len(rows)
        recomputed["raw_csv_sha256"] = _sha256(raw_csv)
        if value_col and rows and value_col in rows[0]:
            vals = []
            for r in rows:
                try:
                    vals.append(float(str(r[value_col]).strip()))
                except (ValueError, TypeError):
                    pass
            if vals:
                recomputed["column"] = value_col
                recomputed["n_numeric"] = len(vals)
                recomputed["mean"] = round(statistics.fmean(vals), 6)
                recomputed["median"] = round(statistics.median(vals), 6)
                recomputed["sum"] = round(sum(vals), 6)

    return {
        "steps_checked": len(step_ids),
        "dag_acyclic": dag_acyclic,
        "topological_order": topo,
        "sample_flow_checks": flow_checks,
        "checksums_verified": checksum_verified,
        "independent_recomputation": recomputed,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path, help="Pipeline result or manifest JSON")
    parser.add_argument("--base-dir", type=Path, default=None, help="Base directory for relative artifact paths")
    parser.add_argument("--raw-csv", type=Path, default=None, help="Optional raw CSV for independent recomputation")
    parser.add_argument("--value-col", type=str, default=None, help="Optional numeric column to recompute")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON output path")
    args = parser.parse_args(argv)
    data = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    rep = verify_pipeline(data, args.base_dir or args.manifest.parent, args.raw_csv, args.value_col)
    text = json.dumps(rep, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
