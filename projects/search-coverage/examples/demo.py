"""Replay two equal-budget local strategies on actual retained bibliographic metadata."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def replay(data, directory, label):
    source = directory / (label + ".json")
    target = directory / (label + "-report.json")
    source.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "skill/scripts/audit.py"),
                    str(source), "--out", str(target)], check=True)
    return json.loads(target.read_text(encoding="utf-8"))


def main():
    data = json.loads((ROOT / "examples/collaboration.json").read_text(encoding="utf-8"))
    with TemporaryDirectory() as tmp:
        targeted = replay(data, Path(tmp), "targeted")
        data["queries"][1]["terms"] = ["scientific cooperation", "collaboration network"]
        alternate = replay(data, Path(tmp), "alternate")
    assert targeted["reference_sha256"] == alternate["reference_sha256"]
    assert targeted["baseline_hits"] == alternate["baseline_hits"] == ["R20", "R24"]
    assert targeted["recovered"] == ["R22", "R26"]
    assert alternate["recovered"] == ["R26"]
    assert targeted["residual"] == ["R21", "R23"]
    assert targeted["status"] == "partial"
    for label, result in [("alternate", alternate), ("targeted", targeted)]:
        print(label, "reference count", result["reference_count"])
        for step in result["queries"]:
            print(step["query"]["terms"], "new", step["new_hits"], "coverage", step["coverage"])
        print("unconfirmed", result["residual"])
    for item in targeted["matrix"]:
        print(item["reference"]["id"], [
            (event["query"], event["outcome"], [e["basis"] for e in event["observations"]])
            for event in item["history"]])


def issue_check():
    data = json.loads((ROOT / "examples/issue.json").read_text(encoding="utf-8"))
    with TemporaryDirectory() as tmp:
        first = replay(data, Path(tmp), "journal")
        data["references"].reverse()
        second = replay(data, Path(tmp), "journal-reversed")
    assert first["pending_references"] == second["pending_references"]
    assert first["queries"][-1]["confirmed_keys"] == second["queries"][-1]["confirmed_keys"]
    assert first["observed_gain"] is None
    assert first["reference_count"] == 63 and first["pending_count"] == 11
    assert first["resolved_count"] == 52 and len(first["excluded"]) == 2
    assert not first["queries"][-1]["hits"]
    assert all(group["conflicting_fields"] == ["title"]
               for group in first["pending_references"].values())
    print("Physical Review Letters 124(10), retained MED responses")
    for row in first["queries"]:
        print(row["query"]["id"], row["measurement"], "confirmed", len(row["hits"]),
              "pending returned", len(row["pending_returned"]))
    last = first["queries"][-1]
    print("confirmed", len(last["covered"]), "/", first["reference_count"],
          "pending", first["pending_count"], "/", first["reference_count"],
          "conditional", len(last["covered"]), "/", first["resolved_count"],
          "identity interval", last["identity_interval"])
    print("First query unavailable. Incremental gain unknown.")


if __name__ == "__main__":
    main()
    issue_check()
