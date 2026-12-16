"""Exercise final delivery on a bounded two-source materials benchmark review."""
import json
import subprocess
import sys
from pathlib import Path

from materials_case import cells, item, packet, source


ROOT = Path(__file__).resolve().parent.parent


def benchmark_packet():
    p = packet()
    p.update(case_id="public-materials-benchmarks", question="Can formation-energy MAE alone establish ability to discover stable inorganic crystals?")
    p["protocol"] = {
        "scope": "Targeted comparison of the original Matbench and Matbench Discovery abstracts.",
        "include": "Original benchmark papers relevant to inorganic material properties and stability.",
        "exclude": "Leaderboards and derivative model reports.",
        "stop": "Stop after checking both named primary abstracts. The review is bounded.",
        "search_log": [{"source": "TinyFish, OSTI and arXiv", "date": "2026-12-16", "query":
            "Matbench Dunn 2020 benchmarking materials property prediction 13 tasks nested cross validation Matbench Discovery WBM Materials Project formation energy stability",
            "outcome": "Read the named abstracts from OSTI and arXiv."}],
    }
    p["sources"] = [
        source("DUNN", "10.1038/s41524-020-00406-3", "Benchmarking materials property prediction methods",
               2020, "Original property benchmark", "Abstract", "The test suite, Matbench, is a set of 13 ML tasks",
               ("Abstract", "predicting properties of inorganic bulk materials")),
        source("DISC", "10.1038/s42256-025-01055-1", "A framework to evaluate machine learning crystal stability predictions",
               2025, "Stability discovery benchmark. Quotes from public arXiv manifestation.", "arXiv:2308.14920 Abstract",
               "pre-filters for high-throughput searches of stable inorganic crystals",
               ("arXiv:2308.14920 Abstract", "the disconnect between thermodynamic stability and formation energy")),
    ]
    p["sources"][1].update(version="arXiv:2308.14920 abstract", pointer="https://arxiv.org/abs/2308.14920")
    for record, html in zip(p["sources"], ("examples/contract-excerpts/dunn.txt", "examples/contract-excerpts/discovery.txt"), strict=True):
        for e in record["evidence"]:
            e["excerpt_file"] = html
    p["claims"] = [{"id": "C1", "statement": "Low formation-energy error alone validates screening for stable inorganic crystals.",
        "falsifier": "A benchmark documents that the stability-screening target is distinct from formation energy.",
        "scope": {"object": "inorganic solids", "target": "stability screening", "method": "use only the absolute formation-energy error",
                  "comparison": "same reference candidates and labels", "evaluation": "report discovery performance from only that error"}}]
    p["matrix"] = [
        cells("C1", "DUNN", [("same", "Inorganic bulk materials"), ("different", "The abstract frames a broad property benchmark"),
            ("unknown", "Abstract does not establish formation-energy-only screening"), ("unknown", "No matched candidates established"),
            ("unknown", "No equivalent screening evaluation established")], second=("object", "target")),
        cells("C1", "DISC", [("same", "Stable inorganic crystals"), ("same", "High-throughput screening target"),
            ("different", "The abstract distinguishes thermodynamic stability from formation energy"), ("unknown", "No matched candidates across these abstracts"),
            ("unknown", "The abstract alone does not establish a universal error threshold")], second=("method",)),
    ]
    p["feasibility"] = [{"id": "F1", "state": "assumption", "condition": "Matched candidate structures and stability labels are obtainable",
                         "test": "Freeze candidate IDs and DFT reference labels before comparing MAE with precision and recall at a frozen cutoff", "refs": []}]
    p["uncertainty"] = {"conflicts": [], "biases": [], "gaps": [item("The two abstracts do not report paired outcomes on the same frozen cohort.")], "unknowns": []}
    p["recommendation"] = "Reject treating formation-energy MAE as direct validation of stability screening. Verify both outcomes on the same candidates."
    p["change_records"] = []
    return p


def main():
    p = benchmark_packet()
    run = ROOT / "contract-demo"
    run.mkdir(exist_ok=True)
    case = {"case_id": p["case_id"], "output_contract": ["decision", "matrix", "citations", "run_state", "limitations", "changes"]}
    mapping = {name: {"assessment": "/" + field} for name, field in zip(
        case["output_contract"], ("main_result", "evidence_matrix", "evidence", "status", "uncertainty", "change_records"), strict=True)}
    for name, data in (("case", case), ("packet", p), ("mapping", mapping)):
        (run / f"{name}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    subprocess.run([sys.executable, "-B", str(ROOT / "skill/scripts/publish.py"), *(str(run / f"{name}.json")
                    for name in ("case", "packet", "mapping")), "--source-root", str(ROOT), "--output", str(run / "output")], check=True)
    print("Wrote report plus exact case output fields")


if __name__ == "__main__":
    main()
