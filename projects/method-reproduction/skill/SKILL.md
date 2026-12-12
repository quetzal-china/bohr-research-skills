---
name: verify-paper-method-replay
description: Verify a published numerical method by replaying candidate implementations on the same inputs, tracing environment and parameters, and comparing comparable metrics with sourced tolerances. Use for scientific paper reproduction and partial verification.
---

# Verify a method on the evidence actually provided

Read `/input/case.json`, the referenced task and its output contract first. Read the actual paper, supplements, available scripts and datasets. The case label may suggest the wrong domain. Write interim files under `/app/work`, and use `/app/output` for actual case deliverables.

1. **Freeze what is testable.** Write a short manifest of script and input identities (path, hash, role), paper formula/table/page references, exact parameters, metric definition and target, evaluation population/split, and applicable software/rights restrictions. Label paper-stated, inferred-from-provided-code, investigator-chosen and unknown parameters. Distinguish the organizer's packaged experiment from original code, dataset or physical experiment. Each reference should state what it supports.
2. **Predeclare comparison.** Before seeing candidate results, record one rule per comparable metric. For a numeric target use the documented or justified absolute/relative tolerance. Match populations, aggregation, sign, units, preprocessing and precision before comparison. Recording a target or tolerance does not mean that a metric can actually be computed. Leave missing targets and incompatible metrics explicitly out of the pass tally.
3. **Run both provided candidates** if safe and available. Use identical inputs and comparable settings, and avoid changing data, parameters, seed or hardware between runs unless the case asks for a controlled intervention. Inspect scripts and their invocation first, then run with available dependencies and permitted access. For each command record actual interpreter/dependency versions, arguments, elapsed time, return code, output paths and a short factual log. Keep original candidate outputs. When required files or tools are absent, record what you attempted and which result could only be partially verified.
4. **Audit metrics and diagnose.** Extract observed values from the fresh artifacts, preserving sign, unit, precision and provenance. A zero exit code confirms execution; check scientific agreement separately. Compare each candidate with the same frozen targets and tolerances, and explain scoped agreement or misses. Use controlled differences such as a one-parameter rerun to establish a cause. Report hypotheses separately from confirmed causes. A plausible aggregate score could coexist with an incorrect coefficient, class or subpopulation.
5. **Deliver the exact case contract.** Put actual structured results in `/app/output/result.json` with the input `case_id` and all original `output_contract` fields. Include source evidence, actual execution outcomes, metric comparisons, uncertainty, and change records as requested. Use the task's status vocabulary for complete, partial, missing evidence or failure. Verify JSON and embedded paths by rereading completed deliverables. State the boundary of reproduction and never substitute a separately manufactured example for the assigned case.

## Optional numeric comparator

Use Python 3 standard library to compare already aligned metrics:

```sh
python /skills/weekly-skill/scripts/compare_metrics.py /app/work/targets.json /app/work/candidate-metrics.json --out /app/work/check.json
```

See [the metric input and output example](references/COMPARISON.md). This helper does not run supplied candidates or decide whether experimental definitions are aligned. It reports numerical matches, mismatches, missing or invalid values and the exact decision limits. Its JSON is an intermediate artifact for the case result.
