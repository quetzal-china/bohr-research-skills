#!/usr/bin/env python3
"""Deterministic dimensional-analysis and safe-AST boundary/special-case checker (stdlib-only).

Supports JSON spec checking:
- `dimensions`: check SI 7-vector [M, L, T, I, Theta, N, J] homogeneity for equations
- `evaluations`: safely evaluate AST math expressions (zero eval()) at test/boundary points
  and compare lhs vs rhs within tolerance while flagging division by zero or invalid domains.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import operator
import sys
from pathlib import Path
from typing import Any

BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
FUNCS = {
    "abs": abs,
    "sqrt": math.sqrt,
    "exp": math.exp,
    "log": math.log,
    "log10": math.log10,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "tanh": math.tanh,
}
DIM_LEN = 7  # [M, L, T, I, Theta, N, J]
ZERO_DIM = [0.0] * DIM_LEN


def _dim_close(a: list[float], b: list[float], tol: float = 1e-9) -> bool:
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def _eval_dim(node: ast.AST, env: dict[str, list[float]]) -> list[float]:
    if isinstance(node, ast.Expression):
        return _eval_dim(node.body, env)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return ZERO_DIM[:]
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise KeyError(f"missing dimension for symbol '{node.id}'")
        return env[node.id][:]
    if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY_OPS:
        return _eval_dim(node.operand, env)
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, (ast.Add, ast.Sub)):
            ld, rd = _eval_dim(node.left, env), _eval_dim(node.right, env)
            if not _dim_close(ld, rd):
                raise ValueError(f"incompatible dimensions in +/-: {ld} vs {rd}")
            return ld
        if isinstance(node.op, ast.Mult):
            ld, rd = _eval_dim(node.left, env), _eval_dim(node.right, env)
            return [x + y for x, y in zip(ld, rd)]
        if isinstance(node.op, ast.Div):
            ld, rd = _eval_dim(node.left, env), _eval_dim(node.right, env)
            return [x - y for x, y in zip(ld, rd)]
        if isinstance(node.op, ast.Pow):
            ld = _eval_dim(node.left, env)
            exp = _eval_num(node.right, {})
            return [x * exp for x in ld]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCS and len(node.args) == 1:
        ad = _eval_dim(node.args[0], env)
        if node.func.id == "sqrt":
            return [x * 0.5 for x in ad]
        if node.func.id == "abs":
            return ad
        if not _dim_close(ad, ZERO_DIM):
            raise ValueError(f"argument to {node.func.id}() must be dimensionless, got {ad}")
        return ZERO_DIM[:]
    raise ValueError(f"unsupported dimensional AST node: {type(node).__name__}")


def _eval_num(node: ast.AST, env: dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _eval_num(node.body, env)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id == "pi":
            return math.pi
        if node.id == "e":
            return math.e
        if node.id not in env:
            raise KeyError(f"missing numeric value for symbol '{node.id}'")
        return float(env[node.id])
    if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY_OPS:
        return float(UNARY_OPS[type(node.op)](_eval_num(node.operand, env)))
    if isinstance(node, ast.BinOp) and type(node.op) in BIN_OPS:
        lv, rv = _eval_num(node.left, env), _eval_num(node.right, env)
        if isinstance(node.op, ast.Div) and rv == 0:
            raise ZeroDivisionError("division by zero")
        val = float(BIN_OPS[type(node.op)](lv, rv))
        if not math.isfinite(val):
            raise ValueError(f"non-finite result: {val}")
        return val
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCS and len(node.args) == 1:
        arg = _eval_num(node.args[0], env)
        val = float(FUNCS[node.func.id](arg))
        if not math.isfinite(val):
            raise ValueError(f"non-finite result in {node.func.id}({arg})")
        return val
    raise ValueError(f"unsupported numeric AST node: {type(node).__name__}")


def verify_spec(spec: dict[str, Any]) -> dict[str, Any]:
    dim_results: list[dict[str, Any]] = []
    eval_results: list[dict[str, Any]] = []
    all_ok = True

    dims_env_raw = spec.get("symbol_dims") or {}
    dims_env = {k: [float(x) for x in v] for k, v in dims_env_raw.items() if isinstance(v, list) and len(v) == DIM_LEN}

    for item in spec.get("equations") or []:
        eid = item.get("id") or "eq"
        lhs, rhs = item.get("lhs", ""), item.get("rhs", "")
        if dims_env and lhs and rhs:
            try:
                ld = _eval_dim(ast.parse(lhs, mode="eval"), dims_env)
                rd = _eval_dim(ast.parse(rhs, mode="eval"), dims_env)
                ok = _dim_close(ld, rd)
                if not ok:
                    all_ok = False
                dim_results.append({"id": eid, "status": "pass" if ok else "mismatch", "lhs_dim": ld, "rhs_dim": rd})
            except Exception as exc:
                all_ok = False
                dim_results.append({"id": eid, "status": "error", "reason": str(exc)})

    for case in spec.get("evaluations") or []:
        label = case.get("label") or "point"
        env = {k: float(v) for k, v in (case.get("values") or {}).items()}
        tol = float(case.get("tol", 1e-6))
        try:
            lv = _eval_num(ast.parse(case["lhs"], mode="eval"), env)
            if "rhs" in case:
                rv = _eval_num(ast.parse(case["rhs"], mode="eval"), env)
            else:
                rv = float(case["expected"])
            diff = abs(lv - rv)
            ok = diff <= tol
            if not ok:
                all_ok = False
            eval_results.append({"label": label, "status": "pass" if ok else "mismatch", "lhs": lv, "rhs": rv, "abs_diff": diff, "tol": tol})
        except Exception as exc:
            all_ok = False
            eval_results.append({"label": label, "status": "domain_error", "reason": str(exc)})

    return {"status": "pass" if all_ok else "issues_found", "dimensional_checks": dim_results, "boundary_evaluations": eval_results}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec_json", type=Path, help="JSON spec with symbol_dims, equations, evaluations")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.spec_json.read_text(encoding="utf-8"))
        report = verify_spec(spec)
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
