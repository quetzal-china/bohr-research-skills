#!/usr/bin/env python3
"""Deterministic recovery, SHA-256 conservation, collision & rollback verifier for library-recovery (stdlib-only)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _scan_tree(root: Path) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    if not root.exists():
        return records
    for p in sorted(root.rglob("*")):
        if not p.is_file() or any(part in {"__pycache__", ".git"} for part in p.parts):
            continue
        rel = p.relative_to(root).as_posix()
        try:
            digest = _sha256_file(p)
            records[rel] = {"bytes": p.stat().st_size, "sha256": digest, "readable": True}
        except Exception as exc:
            records[rel] = {"bytes": 0, "sha256": None, "readable": False, "error": str(exc)}
    return records


def verify_recovery(source_dir: Path, delivered_dir: Path | None = None, plan_path: Path | None = None) -> dict[str, Any]:
    src_map = _scan_tree(source_dir)
    del_map = _scan_tree(delivered_dir) if delivered_dir else {}
    del_by_hash: dict[str, list[str]] = defaultdict(list)
    for rel, info in del_map.items():
        if info["sha256"]:
            del_by_hash[info["sha256"]].append(rel)

    warnings: list[str] = []
    unrecovered: list[str] = []
    preserved_by_hash: list[dict[str, Any]] = []
    empty_or_unreadable: list[str] = []

    for rel, info in src_map.items():
        if not info["readable"] or info["bytes"] == 0:
            empty_or_unreadable.append(rel)
        if delivered_dir:
            if info["sha256"] and info["sha256"] in del_by_hash:
                preserved_by_hash.append({"source": rel, "sha256_16": info["sha256"][:16], "delivered_paths": del_by_hash[info["sha256"]]})
            else:
                unrecovered.append(rel)

    # Plan/action log audit (target collision, rollback map, exception handling)
    target_claims: dict[str, list[str]] = defaultdict(list)
    missing_rollback: list[str] = []
    plan_exceptions: set[str] = set()
    actions_checked = 0
    if plan_path and plan_path.exists():
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        entries = plan if isinstance(plan, list) else (
            plan.get("actions") or plan.get("operations") or plan.get("files") or plan.get("recovery_log") or plan.get("records") or []
            if isinstance(plan, dict) else []
        )
        for idx, item in enumerate(entries):
            if not isinstance(item, dict):
                continue
            actions_checked += 1
            src_p = str(item.get("before") or item.get("source") or item.get("src") or item.get("path") or f"entry_{idx}")
            tgt_p = str(item.get("after") or item.get("target") or item.get("dest") or "")
            status = str(item.get("status") or item.get("action") or "").lower()
            if tgt_p:
                target_claims[tgt_p].append(src_p)
            if status in {"skipped", "corrupted", "blocked", "exception", "unreadable", "missing", "planned"}:
                plan_exceptions.add(src_p)
            if not any(item.get(k) for k in ("rollback", "rollback_hint", "before", "original_path", "sha256")):
                missing_rollback.append(src_p)

    collisions = {t: srcs for t, srcs in target_claims.items() if len(set(srcs)) > 1}
    undocumented_unrecovered = [p for p in unrecovered if p not in plan_exceptions and Path(p).name not in plan_exceptions]
    if collisions:
        warnings.append(f"target_path_collisions: {collisions}")
    if undocumented_unrecovered:
        warnings.append(f"unrecovered_source_files_without_exception_log: {undocumented_unrecovered[:10]}")
    if empty_or_unreadable:
        warnings.append(f"empty_or_unreadable_source_files: {empty_or_unreadable[:10]} (log explicit exception/recovery action)")
    if missing_rollback:
        warnings.append(f"actions_missing_rollback_or_hash: {missing_rollback[:10]}")

    return {
        "status": "ok" if not warnings else "warn",
        "summary": {
            "source_files": len(src_map),
            "delivered_files": len(del_map),
            "preserved_by_sha256": len(preserved_by_hash),
            "unrecovered_count": len(unrecovered),
            "target_collisions": len(collisions),
            "empty_or_unreadable_count": len(empty_or_unreadable),
            "actions_checked": actions_checked,
        },
        "target_collisions": collisions,
        "unrecovered_files": unrecovered[:30],
        "empty_or_unreadable": empty_or_unreadable[:20],
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="Original source materials directory")
    parser.add_argument("--delivered", type=Path, default=None, help="Delivered/restored output directory")
    parser.add_argument("--plan", type=Path, default=None, help="Optional recovery plan / result.json with actions")
    parser.add_argument("--out", type=Path, default=None, help="Optional output JSON report path")
    args = parser.parse_args(argv)
    report = verify_recovery(args.source, args.delivered, args.plan)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
