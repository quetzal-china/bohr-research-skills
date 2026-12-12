# Formula audit input and interpretation

The inventory recursively collects each actual MathML `math` subtree. Nodes carry tags, text, attributes, and ordered children. Audit records include a one-based index, nearest equation/source ID when available, and a structural XML path. The name of the input file does not establish the source type. On a derived subset, match preserved IDs with publisher evidence before making factual claims.

For a separate numeric check, write a JSON request using actual source records. This complete example uses a made-up equation and values. Save the following as `example.xml`.

```xml
<article xmlns:m="http://www.w3.org/1998/Math/MathML">
  <p>A rate q equals distance x divided by elapsed time t.</p>
  <disp-formula id="example-rate">
    <m:math><m:mrow><m:mi>q</m:mi><m:mo>=</m:mo>
      <m:mfrac><m:mi>x</m:mi><m:mi>t</m:mi></m:mfrac>
    </m:mrow></m:math>
  </disp-formula>
  <p>Distance x is 45 cm and time t is 3 s. The expected rate is 15 cm/s.</p>
</article>
```

Save the request as `example.json`.

```json
{
  "formula_index": 1,
  "target": "q",
  "bindings": {
    "x": {"value": "45", "unit": "cm", "source": "example, paragraph 2"},
    "t": {"value": "3", "unit": "s", "source": "example, paragraph 2"}
  },
  "expected": {"value": "15", "unit": "cm/s", "source": "example, paragraph 2"}
}
```

From the Skill root, run `python scripts/formula_audit.py example.xml --request example.json`. The inventory reports source ID `example-rate`. The numeric result has `status: verified` and `computed_si: "0.15"` for length per time. These are demonstration values.

The exact isolated target name is required when checking an equation against an external expected value. For a direct equality check, provide bindings for both sides and omit the expected value. Use explicit dimensionless unit `1` when justified. Tolerance is optional and uses the same value, unit and source object. Omission means exact Decimal comparison, so rounded results may require a justified tolerance. The parser supports explicit products and quotients, integer powers, fractions, signs, grouping and simple subscripted identifiers such as `L_{0}`. It does not guess implicit multiplication, affine units, undefined values, logs or attached signs. Preserve richer MathML in the result and interpret it separately against the original.

A mismatch reports the actual SI quantities or incompatible dimensions. `insufficient_evidence` means the check lacks a needed binding, formula or currently supported representation. An invalid check such as incompatible addition or division by zero is evidence about the attempted calculation, not a verdict about the research. Read the declared domain and show a separate analytic or one-sided limit argument when needed. No request can prove a scientific claim or a limit just by sampling points.
