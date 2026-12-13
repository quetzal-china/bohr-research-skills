import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from import_csl import import_csl


def test_import_links_only_corroborated_local_identity(tmp_path):
    source = tmp_path / "input"
    source.mkdir()
    csl = tmp_path / "export.json"
    csl.write_text(json.dumps([
        {"title": "A supported title", "id": "first", "DOI": "10.1234/verified",
         "author": [{"given": "Mai", "family": "Ng"}], "issued": {"date-parts": [[2024]]}},
        {"title": "A supported title", "id": "second", "DOI": "10.1234/other",
         "author": [{"given": "Mai", "family": "Ng"}]},
    ]), encoding="utf-8")
    zero = "A supported title\nMai Ng\n"
    cases = {
        "direct.txt": zero + "DOI: 10.1234/VERIFIED\n",
        "reference.txt": zero + "References: bibliography\nDOI: 10.1234/VERIFIED\n",
        "abstract.txt": zero + "Abstract The cited work mentions:\nDOI: 10.1234/VERIFIED\n",
        "wrong-author.txt": "A supported title\nAna Weber\nDOI: 10.1234/VERIFIED\n",
        "both.txt": zero + "DOI: 10.1234/verified\nDOI: 10.1234/other\n",
    }
    for filename, content in cases.items():
        (source / filename).write_text(content, encoding="utf-8")
    output = tmp_path / "import"
    counts = import_csl(source, csl, output)
    assert counts == {"matched": 1, "no_document_identity": 2,
                      "title_or_author_not_corroborated": 1, "ambiguous_document_identity": 1}
    inventory = json.loads((output / "inventory.json").read_text(encoding="utf-8"))
    assert set(inventory) == {"direct.txt"}
    direct = inventory["direct.txt"]
    assert direct["doi"] == "10.1234/verified"
    assert direct["evidence"]["year"] == "export.json#/0/issued/date-parts/0/0; document link: direct.txt#text, line 3"
    diagnostics = json.loads((output / "import-review.json").read_text(encoding="utf-8"))
    authorized = next(row for row in diagnostics["files"] if row["source"] == "direct.txt")
    assert authorized["same_title_other_records"][0]["id"] == "second"
    with pytest.raises(FileExistsError):
        import_csl(source, csl, output)
    assert all((source / name).read_text(encoding="utf-8") == text for name, text in cases.items())


def test_same_filename_distinct_links_and_source_replacement(tmp_path):
    from import_csl import verify_import

    source, csl, output = tmp_path / "input", tmp_path / "library.json", tmp_path / "result"
    title = "Young stars in nearby galaxies"
    records = []
    for folder in ("a", "b"):
        (source / folder).mkdir(parents=True)
        doi = "10.1234/" + folder
        records.append({"title": title, "author": [{"family": "Young"}], "DOI": doi})
        text = f"{title}\nA Young\nDOI: {doi}\nAbstract\n"
        (source / folder / "same.txt").write_bytes(text.encode() + ("文" * 6000).encode())
    csl.write_text(json.dumps(records), encoding="utf-8")
    (source / "wrong.txt").write_text(f"{title}\nAdam Smith\nDOI: 10.1234/a", encoding="utf-8")
    assert import_csl(source, csl, output) == {"matched": 2, "title_or_author_not_corroborated": 1}
    inventory = json.loads((output / "inventory.json").read_text(encoding="utf-8"))
    for index, folder in enumerate(("a", "b")):
        row = inventory[f"{folder}/same.txt"]
        assert row["doi"] == "10.1234/" + folder
        assert row["evidence"]["doi"] == f"library.json#/{index}/DOI; document link: {folder}/same.txt#text, line 3"
    assert verify_import(source, csl, output) == {"verified_documents": 2}
    (source / "a/same.txt").write_bytes(b"replacement")
    with pytest.raises(ValueError, match="a/same.txt"):
        verify_import(source, csl, output)
    csl.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="CSL export changed"):
        verify_import(source, csl, output)


def test_cutoff_cannot_shorten_a_doi(tmp_path):
    from import_csl import MAX_TEXT_BYTES, front_text, signatures

    path = tmp_path / "source.txt"
    prefix = b"\nDOI: 10.1234/short"
    path.write_bytes(b"x" * (MAX_TEXT_BYTES - len(prefix)) + prefix + b"er")
    assert signatures(front_text(path)[0]) == {}
