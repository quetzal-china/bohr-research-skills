"""Compare a directory-only cold start with a local CSL-JSON import."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ATTENTION = "Attention Is All You Need"
BERT = "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding"


def authors(*names):
    return [{"given": given, "family": family} for given, family in names]


def create_case(folder, preprint_pdf):
    source = folder / "papers"
    (source / "preprint").mkdir(parents=True)
    (source / "proceedings").mkdir()
    vaswani = authors(
        ("Ashish", "Vaswani"), ("Noam", "Shazeer"), ("Niki", "Parmar"),
        ("Jakob", "Uszkoreit"), ("Llion", "Jones"), ("Aidan N.", "Gomez"),
        ("Łukasz", "Kaiser"), ("Illia", "Polosukhin"),
    )
    bert = {
        "id": "acl", "type": "paper-conference", "title": BERT,
        "author": authors(("Jacob", "Devlin"), ("Ming-Wei", "Chang"),
                          ("Kenton", "Lee"), ("Kristina", "Toutanova")),
        "DOI": "10.18653/v1/N19-1423", "issued": {"date-parts": [[2019, 6]]},
    }
    export = [
        {"id": "arxiv-v1", "type": "article", "title": ATTENTION,
         "author": vaswani, "URL": "https://arxiv.org/abs/1706.03762v1",
         "issued": {"date-parts": [[2017, 6, 12]]}},
        {"id": "neurips", "type": "paper-conference", "title": ATTENTION, "author": vaswani,
         "container-title": "Advances in Neural Information Processing Systems 30",
         "issued": {"date-parts": [[2017]]}},
        {"id": "acm", "type": "article-journal", "title": "MapReduce",
         "author": authors(("Jeffrey", "Dean"), ("Sanjay", "Ghemawat")),
         "DOI": "10.1145/1327452.1327492", "issued": {"date-parts": [[2008, 1]]},
         "container-title": "Communications of the ACM"},
        bert, {**bert, "id": "second-local-bert-export"},
    ]
    csl = folder / "export.json"
    csl.write_text(json.dumps(export, ensure_ascii=False, indent=2), encoding="utf-8")
    fixtures = {
        "preprint/download.txt": f"{ATTENTION}\nAshish Vaswani\narXiv:1706.03762v1 [cs.CL]\nAbstract\n",
        "proceedings/download.txt": f"{ATTENTION}\nAshish Vaswani\nNeurIPS 2017\nAbstract\n",
        "mapreduce.txt": "MapReduce\nJeffrey Dean, Sanjay Ghemawat\nDOI: 10.1145/1327452.1327492\n",
        "cites-mapreduce.txt": "MapReduce\nJeffrey Dean\nReferences\nDOI: 10.1145/1327452.1327492\n",
        "duplicate-export.txt": f"{BERT}\nJacob Devlin\nDOI: 10.18653/v1/N19-1423\n",
        "unknown-version.txt": f"{ATTENTION}\nAshish Vaswani\narXiv:1706.03762v7 [cs.CL]\n",
    }
    preprint = "preprint/download.txt"
    for name, content in fixtures.items():
        if name == preprint and preprint_pdf:
            continue
        (source / name).write_text(content, encoding="utf-8")
    if preprint_pdf:
        preprint = "preprint/download.pdf"
        shutil.copyfile(preprint_pdf, source / preprint)
    return source, csl, preprint


def run(script, *args):
    invocation = subprocess.run(
        [sys.executable, str(script), *map(str, args)],
        capture_output=True, check=True, text=True, encoding="utf-8",
    )
    return json.loads(invocation.stdout)


def digest_snapshot(source):
    return {path.relative_to(source): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in source.rglob("*") if path.is_file()}


def sample(folder, pdf):
    source, csl, preprint = create_case(folder, pdf)
    before = digest_snapshot(source)
    import_dir = folder / "intake"
    sorter = ROOT / "skill" / "scripts" / "organize.py"
    run(sorter, "plan", "--source", source, "--output", folder / "directory-only")
    import_counts = run(ROOT / "tools" / "import_csl.py", "--source", source, "--csl", csl, "--out", import_dir)
    run(sorter, "apply", "--source", source, "--metadata", import_dir / "inventory.json",
        "--output", folder / "organized")

    def load(path):
        return json.loads((folder / path).read_text(encoding="utf-8"))

    review = {row["source"]: row for row in load("intake/import-review.json")["files"]}
    assert review["proceedings/download.txt"]["status"] == "no_document_identity"
    assert review["cites-mapreduce.txt"]["status"] == "no_document_identity"
    assert review["unknown-version.txt"]["status"] == "no_export_match"
    assert review["duplicate-export.txt"]["status"] == "ambiguous_document_identity"
    assert len(review["duplicate-export.txt"]["candidates"]) == 2
    assert review[preprint]["same_title_other_records"][0]["id"] == "neurips"
    assert digest_snapshot(source) == before
    expected = {
        preprint: {"title": ATTENTION, "year": "2017", "kind": "preprint",
                   "arxiv": "1706.03762v1", "version": "v1", "first_author": "Vaswani",
                   "authors": ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar", "Jakob Uszkoreit",
                               "Llion Jones", "Aidan N. Gomez", "Łukasz Kaiser", "Illia Polosukhin"]},
        "mapreduce.txt": {"title": "MapReduce", "year": "2008", "kind": "paper",
                          "doi": "10.1145/1327452.1327492", "venue": "Communications of the ACM",
                          "first_author": "Dean", "authors": ["Jeffrey Dean", "Sanjay Ghemawat"]},
    }

    def evaluate(report):
        values = {(row["source_path"], key): field["value"]
                  for row in report["files"] for key, field in row["metadata"].items()}
        truth = {(path, key): value for path, fields in expected.items() for key, value in fields.items()}
        return {"correct_fields": sum(truth.get(key) == value for key, value in values.items()),
                "wrong_or_unverified_fields": sum(truth.get(key) != value for key, value in values.items()),
                "expected_fields": len(truth)}

    baseline = evaluate(load("directory-only/library-index.json"))
    organized = load("organized/library-index.json")
    imported = evaluate(organized)
    assert baseline == {"correct_fields": 0, "wrong_or_unverified_fields": 0, "expected_fields": 14}
    assert imported == {"correct_fields": 14, "wrong_or_unverified_fields": 0, "expected_fields": 14}
    assert organized["counts"] == {"copied": 6}
    print(json.dumps({"files": 6, "import_status": import_counts,
                      "directory_only": baseline, "with_csl_import": imported}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="New folder for retaining example artifacts")
    parser.add_argument("--arxiv-v1-pdf", type=Path, help="Optional local copy of official arXiv v1 PDF")
    args = parser.parse_args()
    if args.out:
        sample(args.out, args.arxiv_v1_pdf)
    else:
        with tempfile.TemporaryDirectory(prefix="library-csl-") as directory:
            sample(Path(directory), args.arxiv_v1_pdf)
