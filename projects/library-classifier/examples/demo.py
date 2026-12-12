"""Run a public-metadata demonstration using self-prepared local artifacts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
from subprocess import run
import sys
from tempfile import TemporaryDirectory

SCRIPT = Path(__file__).resolve().parents[1] / "skill" / "scripts" / "organize.py"
ARXIV = "https://arxiv.org/abs/1706.03762v1"
PROCEEDINGS = "https://papers.nips.cc/paper_files/paper/2017/hash/3f5ee243547dee91fbd053c1c4a845aa-Abstract.html"


def bibliographic_record(site, kind, **extra):
    fields = {
        "title": "Attention Is All You Need",
        "authors": ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar", "Jakob Uszkoreit",
                    "Llion Jones", "Aidan N. Gomez", "Łukasz Kaiser", "Illia Polosukhin"],
        "first_author": "Vaswani",
        "year": 2017,
        "kind": kind,
        "project": "transformers",
        "tags": ["machine translation", "attention"],
        **extra,
    }
    fields["evidence"] = {key: site for key in fields}
    fields["evidence"]["project"] = "Demo inventory work order"
    if "relation_to" in fields:
        fields["evidence"]["relation_to"] = "Demo work order; same title, year and author list on both public records"
    return fields


def digest_pair(left, right):
    return frozenset((left, right))


def demo(scratch, public_pdfs=None):
    scratch.mkdir(parents=True, exist_ok=True)
    source, output = scratch / "input", scratch / "organized"
    source.mkdir()
    for folder in ("inbox", "publisher", "downloads"):
        (source / folder).mkdir()
    preprint, published, alias = "inbox/download.txt", "publisher/download.txt", "downloads/renamed.txt"
    files = {
        preprint: f"Public bibliographic demo card: Attention Is All You Need, arXiv identifier 1706.03762v1\n{ARXIV}\n",
        published: f"Public bibliographic demo card: Attention Is All You Need, NeurIPS 2017 proceedings\n{PROCEEDINGS}\n",
        "measurements.csv": "run,observed\nexample,1\n",
        "broken-scan.pdf": "Intentionally plain text for testing a wrong PDF extension.\n",
    }
    for relative, content in files.items():
        (source / relative).write_text(content, encoding="utf-8")
    if public_pdfs:
        preprint, published, alias = "inbox/download.pdf", "publisher/download.pdf", "downloads/renamed.pdf"
        for filename, relative in (
            ("arxiv-v1.pdf", preprint), ("neurips-2017.pdf", published),
        ):
            shutil.copyfile(public_pdfs / filename, source / relative)
        for card in ("inbox/download.txt", "publisher/download.txt"):
            (source / card).unlink()
            del files[card]
    shutil.copyfile(source / preprint, source / alias)
    metadata = {
        preprint: bibliographic_record(ARXIV, "preprint", arxiv="1706.03762v1", version="v1"),
        published: bibliographic_record(PROCEEDINGS, "conference", venue="Advances in Neural Information Processing Systems 30",
                                        version="proceedings", relation_to=preprint),
    }
    metadata_path = scratch / "metadata.json"
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False), encoding="utf-8")

    def invoke(action, **arguments):
        completed = run(
            [sys.executable, str(SCRIPT), action, "--output", str(output),
             *(piece for key, arg in arguments.items() for piece in ("--" + key, str(arg)))],
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
        return json.loads(completed.stdout)

    options = dict(source=source, metadata=metadata_path)
    assert invoke("plan", **options)["counts"] == {"planned": 5}
    assert not (output / "library").exists()
    assert invoke("apply", **options)["counts"] == {"copied": 5}
    index = json.loads((output / "library-index.json").read_text(encoding="utf-8"))
    by_path = {row["source_path"]: row for row in index["files"]}
    actual_duplicate_pairs = {
        digest_pair(row["source_path"], row["exact_duplicate_of"])
        for row in by_path.values() if row["exact_duplicate_of"]
    }
    expected = {digest_pair(preprint, alias)}
    basename_only = {digest_pair(preprint, published)}
    assert actual_duplicate_pairs == expected
    assert by_path[published]["metadata"]["kind"]["value"] == "conference"
    assert by_path[preprint]["metadata"]["kind"]["value"] == "preprint"
    assert any(rel["status"] == "documented_relation" for rel in by_path[published]["relationships"])
    assert by_path["broken-scan.pdf"]["pdf_state"] == "invalid_pdf_signature"
    assert invoke("apply", **options)["counts"] == {"already_present": 5}
    recovery_dir = scratch / "recovery"
    shutil.copytree(output, recovery_dir)
    run([sys.executable, str(SCRIPT), "rollback", "--output", str(recovery_dir)], check=True)
    removed = json.loads((recovery_dir / "recovery.json").read_text(encoding="utf-8"))["records"]
    assert len(removed) == 5 and all(row["status"] == "removed" for row in removed)
    assert all((source / name).is_file() for name in [*files, preprint, published, alias])
    assert all((output / row["destination_path"]).is_file() for row in index["files"])
    print(json.dumps({
        "sample": "public source PDFs and self-prepared auxiliary files" if public_pdfs
                  else "self-prepared artifacts using public bibliographic metadata",
        "pdf_versions": {
            row["source_path"]: {"sha256": row["sha256"], "probe": row["pdf_state"]}
            for row in by_path.values() if row["source_path"] in {preprint, published} and public_pdfs
        },
        "actual_file_copies": 5,
        "idempotent_reuse": 5,
        "copies_removed_in_recovery_trial": len(removed),
        "basename_only": {"false_positive": len(basename_only - expected), "missed": len(expected - basename_only)},
        "content_hash": {"false_positive": len(actual_duplicate_pairs - expected),
                         "missed": len(expected - actual_duplicate_pairs)},
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Use a new or empty workspace to retain the artifacts")
    parser.add_argument("--public-pdfs", type=Path, help="Directory with local arxiv-v1.pdf and neurips-2017.pdf")
    args = parser.parse_args()
    if args.out:
        demo(args.out, args.public_pdfs)
    else:
        with TemporaryDirectory(prefix="library-classifier-") as directory:
            demo(Path(directory), args.public_pdfs)
