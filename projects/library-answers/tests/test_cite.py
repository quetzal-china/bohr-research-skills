from pathlib import Path
import io
import json
import subprocess
import sys
import zipfile
from hashlib import sha256

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skill"))
from cite import extract, matches, process


def question(*refs, terms=None, **options):
    return dict(id="qa",question="What is the score?",terms=terms or ["86.7"],
                claims=[dict(id="claim",statement="Candidate statement",refs=list(refs))],**options)


def order(files,q):
    return dict(files=files,questions=[q])


@pytest.fixture
def papers(tmp_path):
    d=tmp_path/"docs"
    d.mkdir()
    (d/"one.txt").write_text("Accuracy 86.7\nleft result\fPage two\nAccuracy 86.7",encoding="utf8")
    (d/"two.md").write_text("Other: 80.5%",encoding="utf8")
    return d,{"one.txt":dict(read=True,edition="v1",revision="rev4"),"two.md":dict(read=True,edition="v2")}


def test_unlisted_and_denied_not_read(papers,monkeypatch):
    d,files=papers
    files["one.txt"]["read"]=False
    files["forbidden.txt"]=dict(read="yes",metadata={"private":"denied contents"})
    private_file=d/"one.txt"
    original=Path.read_bytes
    def traced(path):
        assert path==d/"two.md"
        return original(path)
    monkeypatch.setattr(Path,"read_bytes",traced)
    q=question(dict(path="one.txt",quote="Accuracy 86.7"),scope=["one.txt","forbidden.txt"])
    report=process(d,order(files,q))
    assert private_file.is_file()
    assert report["questions"][0]["state"]=="no_readable_sources"
    assert report["inventory"]["one.txt"]=={"access":"not_granted","state":"skipped"}
    assert "denied contents" not in json.dumps(report)


def test_checks_scope_even_when_readable(papers):
    d,files=papers
    q=question(dict(path="one.txt",quote="Accuracy 86.7",at="p1.l1"),scope=["two.md"])
    row=process(d,order(files,q))["questions"][0]
    assert row["checks"][0]["proofs"][0]["state"]=="outside_scope_or_unavailable"
    assert not row["linked_claims"] and not row["hits"]


def test_same_quote_on_two_pages(papers):
    d,files=papers
    ref=dict(path="one.txt",quote="Accuracy 86.7")
    checked=process(d,order(files,question(ref)))["questions"][0]["checks"][0]
    assert checked["proofs"][0]==dict(state="ambiguous",count=2)
    assert "statement" not in checked
    ref.update(at="p2.l2",edition="v1",revision="rev4")
    obj=process(d,order(files,question(ref)))["questions"][0]["checks"][0]
    assert obj["state"]=="linked"
    assert obj["proofs"][0]["at"]=="p2.l2"
    assert obj["proofs"][0]["offset"]==0
    assert obj["proofs"][0]["sha256"]==sha256((d/"one.txt").read_bytes()).hexdigest()


@pytest.mark.parametrize("name,value,issue",[("edition","v2","mismatch_edition"),
    ("revision","rev7","mismatch_revision"),("sha256","wrong","mismatch_sha256"),
    ("value","5.5","value_not_in_quote"),("at","p3.l1","not_found")])
def test_version_pin(papers,name,value,issue):
    d,files=papers
    ref=dict(path="one.txt",quote="Accuracy 86.7",at="p1.l1")
    ref[name]=value
    row=process(d,order(files,question(ref)))["questions"][0]
    assert row["checks"][0]["proofs"][0]["state"]==issue
    assert row["state"]=="candidates_only"


def test_alias_retention_and_wrong_version(papers):
    d,files=papers
    (d/"alias.txt").write_bytes((d/"one.txt").read_bytes())
    files["alias.txt"]=dict(files["one.txt"])
    q=question(dict(path="one.txt",quote="left result"))
    result=process(d,order(files,q))
    hits=result["questions"][0]["hits"]
    assert len(hits)==2 and hits[0]["paths"]==["alias.txt","one.txt"]
    assert result["inventory"]["one.txt"]["alias_of"]=="alias.txt"
    files["alias.txt"].update(edition="v99")
    row=process(d,order(files,q))["questions"][0]
    assert row["checks"][0]["proofs"][0]["state"]=="edition_conflict"


def test_multisource_claim_all_anchors(papers):
    d,files=papers
    first=dict(path="one.txt",quote="left result")
    second=dict(path="two.md",quote="80.5%",value="80.5%")
    assert process(d,order(files,question(first,second)))["questions"][0]["linked_claims"]==["claim"]
    second["quote"]="absent"
    row=process(d,order(files,question(first,second)))["questions"][0]
    assert not row["linked_claims"]
    assert "statement" not in row["checks"][0]


def test_no_number_truncation():
    for whole,part in [("− 86.7","86.7"),("1,086.7","086.7"),("80.5","80"),("≤ 12","12"),("109","09")]:
        assert list(matches(whole,part))==[]
        assert list(matches(whole,whole))==[0]


def test_csv_and_docx_anchors():
    assert list(extract(b'"a,b","line\nwrap"','.csv'))==[("r1.c1","a,b"),("r1.c2","line wrap")]
    data=io.BytesIO()
    ns="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    with zipfile.ZipFile(data,"w") as f:
        f.writestr("word/document.xml",f'<w:document xmlns:w="{ns}"><w:body><w:p><w:r><w:t>Value </w:t><w:t>123</w:t></w:r></w:p></w:body></w:document>')
    assert list(extract(data.getvalue(),".docx"))==[("body.para1","Value 123")]


def test_failure_isolation_and_no_path_escape(papers):
    d,files=papers
    (d/"blank.txt").write_bytes(b"")
    (d/"bad.txt").write_bytes(b"\xff\x00")
    (d/"bad.docx").write_bytes(b"wrong")
    for name in ("blank.txt","bad.txt","../escape","bad.docx","missing.txt"):
        files[name]=dict(read=True)
    result=process(d,order(files,question(dict(path="two.md",quote="80.5%"))))
    assert result["incomplete"]
    assert result["questions"][0]["linked_claims"]==["claim"]
    assert result["inventory"]["../escape"]["reason"]=="invalid_path"
    assert result["inventory"]["blank.txt"]["reason"]=="no_text"


def test_expected_hash_drift(papers):
    d,files=papers
    files["one.txt"].update(sha256="0000")
    report=process(d,order(files,question(dict(path="one.txt",quote="left result"))))
    assert report["inventory"]["one.txt"]["reason"]=="hash_changed"
    assert not report["questions"][0]["linked_claims"]


def test_empty_and_conflict():
    assert not list(extract(b"", ".txt"))
    assert process(ROOT,order({},question()))["incomplete"]


def test_replay_and_changed_bytes(papers,tmp_path):
    d,files=papers
    plan=tmp_path/"plan.json"
    plan.write_text(json.dumps(order(files,question(dict(path="two.md",quote="80.5%")))),encoding="utf8")
    out=tmp_path/"records.json"
    cmd=[sys.executable,ROOT/"skill/cite.py",d,plan,out]
    subprocess.run(cmd,check=True)
    subprocess.run(cmd+["--verify"],check=True)
    before=out.read_bytes()
    (d/"two.md").write_text("Updated to 83.5%",encoding="utf8")
    assert subprocess.run(cmd+["--verify"]).returncode!=0
    assert subprocess.run(cmd).returncode!=0
    assert out.read_bytes()==before


def test_unicode_query(papers):
    d,files=papers
    (d/"two.md").write_text("试验甲　云量 ＡＢＣ",encoding="utf8")
    q=question(dict(path="two.md",quote="试验甲 云量"),terms=["云量","abc"])
    row=process(d,order(files,q))["questions"][0]
    assert row["hits"][0]["all_terms"]
    assert row["linked_claims"]==["claim"]



def test_real_version_pairs(tmp_path):
    sys.path.insert(0,str(ROOT/"examples"))
    from demo import sample
    report=sample(tmp_path)
    by_id={q["id"]:q for q in report["questions"]}
    assert by_id["search"]["matched_editions"]==["v1","v2"]
    rows=[c["proofs"][0]["measurement"] for c in by_id["search"]["checks"]]
    assert [(r["value"].rstrip("%"),r["gain"]) for r in rows]==[("86.7","5.6%"),("86.7","4.6%")]
    assert [r["key"][:5] for r in rows]==[["1810.04805",v,"MultiNLI accuracy",None,None] for v in ["v1","v2"]]
    assert [c["state"] for c in by_id["score"]["checks"]]==["linked","review","review","review"]
    assert by_id["gap"]["state"]=="no_match" and by_id["denied"]["state"]=="no_readable_sources"
