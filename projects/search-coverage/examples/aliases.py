"""Check order invariance on retained Europe PMC records and publisher reference aliases."""
import hashlib
import json
from pathlib import Path

from demo import replay
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def main():
    data = json.loads((HERE / "aliases.json").read_text(encoding="utf-8"))
    for source in data["sources"].values():
        if "local_file" not in source:
            continue
        raw = (HERE / source["local_file"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == source["detail"]["digest"]
        obj = json.loads(raw)
        rows = obj["resultList"]["result"]
        assert len(rows) == obj["hitCount"] == len(source["records"])
        for row, indexed in zip(rows, source["records"]):
            assert row["pmid"] == indexed["pmid"] and row.get("pmcid") == indexed.get("pmcid")
    expected = {r["doi"].lower() for r in data["references"] if r.get("pmid")}
    with TemporaryDirectory() as tmp:
        for label in ["crossref-first", "publisher-first"]:
            result = replay(data, Path(tmp), label)
            assert result["reference_count"] == 3
            assert result["queries"][0]["measurement"] == "unavailable"
            assert result["observed_gain"] is None and result["recovered"] is None
            assert [len(q["new_hits"]) for q in result["queries"]] == [0, 2, 1]
            found = {item["reference"]["doi"].lower() for item in result["matrix"]
                     if item["reference"]["id"] in result["queries"][-1]["covered"]}
            assert found == expected
            print(label, sorted(found), "gain unknown (baseline unavailable)")
            data["references"].reverse()


if __name__ == "__main__":
    main()
