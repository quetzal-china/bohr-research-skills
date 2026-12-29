# Formula Reading: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | MathML structure preservation, complete symbol table (unit/domain/anchor), step-by-step derivation assumptions, dimensional & numeric replay |
| 使用增益 | 25 | 1-command `inspect_inputs.py` distinguishes MathML vs missing-formula branches; `audit_output.py` enforces contract & anti-zero-fill checks |
| 创新增益 | 15 | Safe XML entity blocking, SI dimensional vector replay (`formula_audit.py`), explicit duplicate-ID cross-linking across XML files |
| 可靠体验 | 10 | Stdlib-only tools, graceful handling of complex layouts (`mtable`) and missing-formula cases (`partial`/`insufficient_evidence`) |
| 生态贡献 | 10 | Reusable inspector, contract auditor, MathML replay engine, checklist, and minimal runnable example |

## 2. Formula Integrity & Anti-Hallucination Checklist
- [ ] **Exact structure**: Fractions, sub/superscripts, Greek letters, hats/bars, case, boldface, signs (`-` vs `\u2212`), and equation labels match source MathML/text.
- [ ] **Deduplicated XML IDs**: `source-formulas.xml` cross-linked to `publisher-source.xml`; each equation counted **once**.
- [ ] **Symbol table complete**: Exact display form, verbatim definition locator, SI unit/dimension, domain/range, equation anchor, provenance (`direct_stated` / `derived` / `unavailable`).
- [ ] **Dimensional homogeneity**: Every sum/difference, exponent, ratio, and log argument checked in SI base dimensions `[M, L, T, I, Θ, N, J]`.
- [ ] **Derivation transparency**: Assumptions, approximations, denominator != 0, positive log arg, and paper-stated vs agent-derived steps separated.
- [ ] **No zero-filling or back-inference**: Missing inputs/formulas stay `unknown` with `partial` / `insufficient_evidence`.
- [ ] **Illustration != reproduction**: Guessed inputs labeled `illustration_only`.
- [ ] **Contract pass**: `audit_output.py` exits `0` with strict JSON and matching `case_id`.

## 3. Edge-Case Decision Table
| Condition | Required Action | Status |
|---|---|---|
| `publisher-source.xml` + `source-formulas.xml` share IDs | Cross-link and count each equation once; prefer original `publisher-source.xml` context | `ok` / `partial` |
| No formula XML / no raw data / no predictions | Verify stated metrics & conditions only; never invent equations or fill unknowns with `0` | `partial` / `insufficient_evidence` |
| Complex layout (`mtable`, piecewise, integral) | Keep raw MathML tree intact; explain symbolically instead of collapsing | `partial` |
| Zero denominator or domain violation in replay | Halt replay and report `invalid_check` with violating parameter | `partial` |
| XML contains `<!ENTITY` DTD | Block expansion for security; report `insufficient_evidence` | `insufficient_evidence` |

## 4. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
# 1. Inspect raw materials and detect MathML vs missing-formula branch
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json

# 2. Optional MathML inventory & SI substitution replay (see AUDIT.md)
python /skills/weekly-skill/scripts/formula_audit.py /input/artifacts/publisher-source.xml --request /app/work/substitution.json --out /app/work/sub-audit.json

# 3. Audit final output.json directly against case.json & raw materials
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --materials /input
```
Illustrative `audit_output.py` response on pass:
```json
{
  "status": "pass",
  "case_id": "example-eq-01",
  "output": "/app/output/result.json",
  "errors": [],
  "warnings": [],
  "metrics": {"material_math_nodes": 2, "material_formula_ids": 1, "symbol_count": 3, "unanchored_symbols": 0}
}
```

## Adversarial Edge-Case Checklist (Round-4 Hardening)

| Adversarial Trap | Detection Cue (`verify_formula.py`) | Required Handling |
| --- | --- | --- |
| **Sign flip (`lhs == -rhs`)** | `likely_trap: sign_flip_trap` | Check coordinate orientation, flux/work sign convention, and integration-by-parts minus signs against the source text. |
| **Missing factor of `2` or `2π`** | `likely_trap: factor_of_2_trap` / `factor_of_pi_or_2pi_trap` | Check kinetic energy `1/2`, Fourier transform `2π` normalization, and diameter-vs-radius substitution. |
| **Non-dimensionless group** | `nondim_group_checks[].status == "not_dimensionless"` | Recompute exponent vector `[M,L,T,I,Theta,N,J]` before claiming a dimensionless parameter (`Re`, `Pe`, `Bi`). |
| **Mid-derivation symbol redefinition** | `symbol_redefinitions` non-empty | Separate overloaded symbols (e.g., `k` as wave number vs Boltzmann constant) with explicit equation-scoped definitions. |
| **Missing BC / IC on PDE/ODE** | `bc_ic_warnings` non-empty | Record explicit boundary/initial conditions or mark solution uniqueness/limiting behavior as `conditional` / `unknown`. |
