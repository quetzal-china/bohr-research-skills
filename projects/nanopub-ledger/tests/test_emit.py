from copy import deepcopy
from pathlib import Path
import json
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skill"))
from emit import compile_records,write,parse_cell,validate_cell,NP,PROV,VOCAB,literal

BASE=json.loads((ROOT/"examples/tables.json").read_text(encoding="utf8"))
SRC=BASE["sources"][0]
G=[c for c in BASE["cells"] if c["subject"].endswith(" g") and c["source"]=="grimm"]


def packet(*cells):
    return dict(case_id="example",sources=[SRC],cells=list(cells))


def test_real_pair_different_graphs():
    records,rejected=compile_records(packet(*G))
    assert not rejected and len(records)==2
    names=[]
    for node,item in records.items():
        s=item["graph"]
        contexts={line.rsplit(" ",2)[1] for line in s.splitlines()}
        assert len(contexts)==4
        assert not contexts.intersection(names)
        names.extend(contexts)
        for target in ["Nanopublication","hasAssertion","hasProvenance","hasPublicationInfo"]:
            assert s.count(NP+target+">")==1
        assert PROV+"wasDerivedFrom" in s
        assert VOCAB+"reports/"+item["cell"]["relation"] in s
        assert str(SRC["sha256"]) in s
        assert literal(item["cell"]["locator"]) in s
    assert len(names)==8


def test_duplicate_in_one_batch_preserves_indices():
    records,rejected=compile_records(packet(G[0],G[0]))
    assert not rejected and len(records)==1
    assert next(iter(records.values()))["cell_indices"]==[0,1]


def test_conflicts_quarantined_not_last_wins():
    records,rejected=compile_records(packet(G[0],dict(G[1],locator=G[0]["locator"])))
    assert not records and len(rejected)==2
    assert all(x["reason"]=="conflict_at_same_cell" for x in rejected)


@pytest.mark.parametrize("field,wrong",[
    ("source","lost"),("value","1.149"),("minus","0.098"),("plus","0.095"),
    ("minus","-0.1"),("unit",""),("locator",""),("relation","mass & radius"),
    ("value","1__148"),("value","NaN"),("raw","1.148+0.098−0.099"),
    ("raw","1.148−0.095+0.098"),("raw","1.148"),("scope",None)])
def test_bad_single_does_not_stop_rest(field,wrong):
    records,rejected=compile_records(packet({**G[0],field:wrong},G[1]))
    assert len(records)==1 and len(rejected)==1 and rejected[0]["cell_index"]==0


def test_reviewed_reference_needed_for_semantic_swap():
    altered=packet(dict(G[0],relation="radius",unit="R⊕"))
    assert len(compile_records(altered)[0])==1
    assert compile_records(altered,BASE)[1][0]["reason"]=="reference_cell_mismatch"


def test_catalogue_digest_cannot_pose_as_preprint():
    row=deepcopy(packet(G[0]))
    row["sources"][0]["sha256"]="0"*64
    assert compile_records(row,BASE)[1][0]["reason"]=="source_revision_mismatch"


def test_missing_document_and_untrusted_locator():
    assert compile_records(packet(dict(G[0],locator="Appendix")),BASE)[1][0]["reason"]=="locator_not_in_reference"
    p=packet(G[0])
    p["sources"].append(SRC)
    assert compile_records(p)[1][0]["reason"]=="source_missing_or_ambiguous"


def test_replay_stable_order():
    assert compile_records(BASE)[0].keys()==compile_records(
        dict(sources=BASE["sources"][::-1],cells=BASE["cells"][::-1]))[0].keys()


def test_hashes_respond_to_edition_change():
    p=packet(G[0])
    p["sources"]=[dict(SRC,version="other")]
    assert set(compile_records(p)[0]).isdisjoint(compile_records(BASE)[0])


def test_reference_must_be_well_formed():
    with pytest.raises(ValueError):compile_records(BASE,packet())
    with pytest.raises(ValueError):compile_records(BASE,packet({}))


def test_string_escaping_and_no_overwrite(tmp_path):
    entry=dict(G[0],scope='At "T"\\K\nnew line')
    result=write(packet(entry),tmp_path/"r")
    assert result["case_id"]=="example"
    assert result["status"]=="ok"
    s=next((tmp_path/"r").glob("*.nq")).read_text(encoding="utf8")
    assert literal(entry["scope"]) in s
    assert all(l.endswith(" .") for l in s.splitlines())
    with pytest.raises(FileExistsError):write(packet(entry),tmp_path/"r")


def test_empty_unknown_and_partial(tmp_path):
    assert write(packet(),tmp_path/"a")["status"]=="empty"
    assert write(packet(G[0],{}),tmp_path/"b")["status"]=="partial"
    assert write(packet(dict(G[0],extra="unmapped")),tmp_path/"c")["status"]=="partial"


def test_units_and_magnitude_grammar():
    assert validate_cell(dict(G[0],raw="1.148+0.098−0.095")) is None
    assert validate_cell(dict(G[0],raw="1.148±0.095",plus="0.095")) is None
    assert parse_cell("−13")==[-13]
    assert parse_cell("1.0 ± 0.0")==[1,0,0]
    row=dict(G[0],raw="1.148")
    row.pop("minus")
    assert validate_cell(row)=="incomplete_uncertainty"
    row.pop("plus")
    assert validate_cell(row) is None


def test_malicious_relation_and_url():
    assert validate_cell(dict(G[0],relation="x> <q"))=="relation_code_required"
    src=dict(SRC,url="https://example.org/bad\\path")
    result=compile_records(dict(sources=[src],cells=G))
    assert not result[0]


def test_conflict_independent_source_objects():
    records,review=compile_records(BASE)
    assert len(records)==28 and review==[]
    assert len({r["cell"]["subject"]for r in records.values()})==7
    assert all("raw" in r["cell"] for r in records.values())

