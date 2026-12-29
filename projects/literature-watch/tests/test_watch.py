import json
import subprocess
import sys
from pathlib import Path

import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skill"))
from watch import replay

CONFIG=dict(subscription="lex",sources=["a","b"],any_title=["Corpus","术语"])
A="2024-01-01T00:00:00Z"
B="2024-01-02T00:00:00Z"
C="2024-01-03T00:00:00Z"


def record(**kw):
    return dict(dict(title="Corpus lexicon",first_family="Ng",doi="10.1234/Test",
                     observed_at=A,source="a",locator="table-3,row-1"),**kw)


def window(items,start=A,end=B,status="ok"):
    return dict(start=start,end=end,items=items,sources={"a":{"status":"ok"},"b":{"status":status}})


def actions(*rows):
    return [e["action"] for e in replay(CONFIG,[window(rows)])["records"]]


def test_zone_and_half_open():
    assert actions(record(observed_at="2024-01-01T08:00:00+08:00"),record(observed_at=B))==["first_seen","review_window"]
    assert actions(record(observed_at="2024-01-01T00:00:00"))==["review_record"]


def test_gap():
    with pytest.raises(ValueError):
        replay(CONFIG,[window([]),window([],C,"2024-01-04T00:00:00Z")])


def test_partial_and_delayed():
    report=replay(CONFIG,[window([],status="limited"),window([record(observed_at=B,published=[1991],source="b")],B,C)])
    assert report["partial"] and len(report["outbox"])==1
    assert report["recheck_from"]=={"b":"2024-01-01T00:00:00+00:00"}
    assert report["outbox"][0]["kind"]=="first_seen"


def test_stable_order():
    r1=record(arxiv="2401.10000v1",doi="",observed_at=A)
    r2=record(arxiv="2401.10000v2",doi="",observed_at="2024-01-01T03:00:00Z")
    assert actions(r2,r1)==["revision","first_seen"]


def test_doi():
    assert actions(record(),record(doi="https://doi.org/10.1234/test",source="b"))==["first_seen","repeat"]
    assert actions(record(doi="not a DOI"))==["review_record"]


def test_different_dois_need_review():
    r=record(doi="10.4321/copy",title="CORPUS: Lexicon")
    assert actions(record(),r,r)==["first_seen","review_publication_link","pending_link_repeat"]


def test_revisions_and_rollbacks():
    rows=[record(arxiv="2212.12345v"+str(v),doi="",observed_at=f"2024-01-01T0{i}:00:00Z") for i,v in enumerate([1,3,2,3])]
    assert actions(*rows)==["first_seen","revision","older_version","repeat"]


def test_no_blind_merges():
    assert actions(record(doi="10.48550/arXiv.2401.10001",arxiv="2401.10002v2"))==["review_record"]
    assert actions(record(),record(title="Another Corpus in China"))==["first_seen","review_metadata_change"]


def test_bad_notice_does_not_poison_state():
    assert actions(record(notice="retracted"),record())==["review_notice","first_seen"]


def test_notice_survives_topic_change():
    notice=record(title="Withdrawal",notice="withdrawn",notice_evidence="publisher record 15")
    assert actions(record(),notice,notice)==["first_seen","withdrawn","repeat"]


def test_source_local_keys_and_titles():
    assert actions(record(doi="",local_id="1"),record(doi="",source="b",local_id="1",title="Corpus treebank"))==["first_seen","first_seen"]
    assert actions(record(title="Corpuscular"))==["off_topic"]
    assert actions(record(title="技术术语辨析"))==["first_seen"]


def test_recent_drafts(tmp_path):
    end=tmp_path/"report.json"
    source=tmp_path/"control.json"
    data={"config":CONFIG,"windows":[window([record()])]}
    source.write_text(json.dumps(data),encoding="utf8")
    cmd=[sys.executable,ROOT/"skill/watch.py",source]
    subprocess.run(cmd+[end],check=True)
    data["windows"].append(window([record(observed_at=B),record(observed_at=B,title="Corpus two",doi="10.1234/next")],B,C))
    source.write_text(json.dumps(data),encoding="utf8")
    path=tmp_path/"next.json"
    subprocess.run(cmd+[path,"--previous",end],check=True)
    fresh=json.loads(path.read_text(encoding="utf8"))
    assert len(fresh["new_drafts"])==1 and fresh["new_drafts"][0]["title"]=="Corpus two"
    assert subprocess.run(cmd+[path]).returncode!=0
    data["windows"][0]["items"].clear()
    source.write_text(json.dumps(data),encoding="utf8")
    assert subprocess.run(cmd+[tmp_path/"wrong.json","--previous",end]).returncode!=0


def test_original_preprints():
    data=json.loads((ROOT/"examples/pairs.json").read_text(encoding="utf8"))
    out=replay(**data)
    assert out["review_count"]==4
    assert out["identity_count"]==4
    assert {e["delivery"] for e in out["outbox"]}=={"draft_only"}
    assert sum(e["kind"]=="revision" for e in out["outbox"])==3


def test_timestamp_tie():
    records=[record(arxiv="2212.12345v"+str(v),doi="") for v in [2,1]]
    a=replay(CONFIG,[window(records)])
    b=replay(CONFIG,[window(records[::-1])])
    assert [x["event_id"] for x in a["outbox"]]==[x["event_id"] for x in b["outbox"]]
    assert actions(*records)==["revision","first_seen"]


def test_explicit_notice_target_and_recovery():
    note=record(title="Publisher correction",doi="10.1234/notice",target_doi="10.1234/test",
                notice="correction",notice_evidence="publisher",notice_id="notice-1")
    assert actions(note)==["review_unresolved_notice_target"]
    assert actions(record(),note,note)==["first_seen","correction","repeat"]


def test_release_or_resolve_link():
    b=record(doi="10.5555/other",observed_at="2024-01-01T05:00:00Z")
    later=dict(b,observed_at="2024-01-01T06:00:00Z",resolution_evidence="decision 7")
    assert actions(record(),b,dict(later,resolution="distinct"))[-1]=="first_seen"
    assert actions(record(),b,dict(later,resolution="linked",link_to="doi:10.1234/test"))[-1]=="linked"


def test_version_in_doi():
    assert actions(record(doi="10.48550/arXiv.2401.10001v1"),record(arxiv="2401.10001v2",doi=""))==["first_seen","revision"]
