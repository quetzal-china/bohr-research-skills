from pathlib import Path
import hashlib
import json
import subprocess
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skill"))
sys.path.insert(0,str(ROOT/"examples"))
from inquiry import run
from demo import compute, removal_trial


@pytest.fixture
def sample(tmp_path):
    for name in ("sample-a.txt","sample-b.txt"):
        (tmp_path/name).write_bytes((ROOT/"skill"/name).read_bytes())
    return json.loads((ROOT/"skill"/"sample-plan.json").read_text(encoding="utf8"))


def test_counter_loss_is_flagged(sample,tmp_path):
    out=run(sample,tmp_path)
    assert out["retrieval_status"]=="executed"
    claim=out["conclusions"][0]
    assert claim["state"]=="check_counter"
    assert claim["sensitive_to"]["family:first"]["missing_groups"]==[1]
    assert claim["sensitive_to"]["family:second"]["counter_unavailable"]==["q"]
    (tmp_path/"sample-b.txt").unlink()
    out=run(sample,tmp_path)
    assert out["retrieval_status"]=="partial"
    assert out["steps"][1]["no_hits"]==[]
    assert out["steps"][1]["state"]=="no_readable_source"
    assert out["conclusions"][0]["state"]=="counter_unavailable"
    assert out["conclusions"][0]["counter_unavailable"]==["q"]


def test_repeated_anchor_and_line_selection(sample,tmp_path):
    (tmp_path/"sample-a.txt").write_text("Setting 8\n⚙ Setting 8\n",encoding="utf8")
    assert run(sample,tmp_path)["evidence"]["p"]["state"]=="ambiguous"
    sample["evidence"][0]["line"]=2
    match=run(sample,tmp_path)["evidence"]["p"]
    assert match["state"]=="linked" and match["locations"]==[dict(line=2,begin=2,end=11)]


def test_repeated_on_same_line(sample,tmp_path):
    (tmp_path/"sample-a.txt").write_text("Setting 8 + Setting 8",encoding="utf8")
    sample["evidence"][0]["line"]=1
    assert run(sample,tmp_path)["evidence"]["p"]["state"]=="ambiguous"


def test_wrong_quote_not_credited(sample,tmp_path):
    sample["evidence"][0]["quote"]="Setting 9"
    out=run(sample,tmp_path)
    assert out["evidence"]["p"]["state"]=="quote_missing"
    assert out["conclusions"][0]["state"]=="source_gap"


def test_out_of_scope_quote_not_credited(sample,tmp_path):
    sample["evidence"][0]["step"]="challenge"
    assert run(sample,tmp_path)["evidence"]["p"]["state"]=="not_retrieved"


def test_precondition_and_context(sample,tmp_path):
    sample["steps"][0]["terms"]=["not present"]
    (tmp_path/"sample-b.txt").write_text("repeat\nSetting 7",encoding="utf8")
    out=run(sample,tmp_path)
    assert out["steps"][0]["state"]=="no_match"
    assert out["steps"][0]["no_hits"]==["A"]
    assert out["steps"][1]["unresolved_prerequisites"]==["base"]
    assert out["evidence"]["q"]["review_context"]


def test_hash_changed(sample,tmp_path):
    file=tmp_path/"sample-a.txt"
    sample["sources"][0]["sha256"]=hashlib.sha256(file.read_bytes()).hexdigest()
    file.write_text("Setting 8, new text",encoding="utf8")
    out=run(sample,tmp_path)
    assert out["inventory"]["A"]["state"]=="version_changed"
    assert out["conclusions"][0]["missing_groups"]==[1]


def test_document_isolation(sample,tmp_path):
    sample["sources"].append({"id":"outside","file":"../outside.txt"})
    sample["sources"].append({"id":"empty","file":"empty.txt"})
    sample["sources"].append({"id":"closed","excluded":"not licensed"})
    (tmp_path/"empty.txt").write_bytes(b"")
    inventory=run(sample,tmp_path)["inventory"]
    assert inventory["outside"]["state"]=="unreadable"
    assert inventory["empty"]["state"]=="empty"
    assert inventory["closed"]["state"]=="excluded"


def test_deduplicated_scan(sample,tmp_path):
    sample["steps"].append(dict(id="also",scope=["A"],terms=["SETTING","setting  "]))
    assert run(sample,tmp_path)["distinct_term_file_scans"]==2


@pytest.mark.parametrize("case",["duplicate","cycle","unknown","empty"])
def test_plan_references(sample,tmp_path,case):
    if case=="duplicate":
        sample["steps"].append(sample["steps"][0])
    if case=="cycle":
        sample["steps"][0]["after"]=["challenge"]
    if case=="unknown":
        sample["claims"][0]["counter"]=["missing"]
    if case=="empty":
        sample["steps"][0]["terms"]=[""]
    with pytest.raises(ValueError):
        run(sample,tmp_path)


def test_alternatives_and_aliases(sample,tmp_path):
    (tmp_path/"alt.txt").write_bytes((tmp_path/"sample-a.txt").read_bytes())
    sample["sources"].append(dict(id="alias",file="alt.txt"))
    sample["steps"][0]["scope"].append("alias")
    sample["evidence"].append(dict(sample["evidence"][0],id="p2",source="alias"))
    sample["claims"][0]["needs"]=[["p","p2"]]
    sample["stress"]={"both":["A","alias"]}
    out=run(sample,tmp_path)
    impacts=out["conclusions"][0]["sensitive_to"]
    assert impacts["family:first"]["available_by_group"]==[["p2"]]
    assert impacts["scenario:both"]["missing_groups"]==[1]
    assert [v["missing_groups"] for k,v in impacts.items() if k.startswith("same_bytes:")]==[[1]]


def test_command_is_non_destructive(tmp_path):
    target=tmp_path/"out.json"
    cmd=[sys.executable,ROOT/"skill/inquiry.py",ROOT/"skill/sample-plan.json",target]
    subprocess.run(cmd,check=True)
    written=target.read_bytes()
    assert subprocess.run(cmd).returncode
    assert target.read_bytes()==written


def test_research_numbers_and_full_rescan():
    plan=json.loads((ROOT/"examples/plan.json").read_text(encoding="utf8"))
    out=run(plan,ROOT/"examples")
    assert len(out["evidence"])==12
    assert all(x["state"]=="linked" for x in out["evidence"].values())
    calc=compute(out)["versus_base"]
    assert calc["R"]==dict(delta=5.64,nominal_ratio=4.8876)
    assert calc["T"]==dict(delta=2.4,nominal_ratio=1.348)
    assert calc["V2"]==dict(delta=2.99,nominal_ratio=1.4955)
    assert "V1" not in calc and "J" not in calc
    trial=removal_trial(plan,out)
    assert trial["comparisons"]==20 and trial["affected"]==8
    assert trial["additional_term_file_scans"]==dict(full_replays=240,dependency_projection=0)
    assert out["conclusions"][1]["sensitive_to"]["scenario:TRGB-route"]["counter_available"]==[]


def test_cascading_dependency_requires_explicit_edges(sample,tmp_path):
    sample["claims"].append(dict(id="later",text="Conditional",needs=[["p"]],requires=["h"]))
    answer=run(sample,tmp_path)["conclusions"][1]
    assert answer["blocked_by"]==["h"] and answer["state"]=="blocked"
    sample["claims"][0].pop("counter")
    sample["claims"][1]["needs"]=[["q"]]
    answer=run(sample,tmp_path)["conclusions"][1]
    assert answer["state"]=="linked"
    assert answer["sensitive_to"]["family:first"]["blocked_by"]==["h"]
    sample["claims"][0]["requires"]=["later"]
    with pytest.raises(ValueError):
        run(sample,tmp_path)


@pytest.mark.parametrize("changed,reason",[
    ("Setting is 8","quote_missing"),("Setting\n8","quote_missing"),
    ("Setting 8\nSetting 8","ambiguous")])
def test_unstable_quote_fails_closed(sample,tmp_path,changed,reason):
    (tmp_path/"sample-a.txt").write_text(changed,encoding="utf8")
    out=run(sample,tmp_path)
    assert out["evidence"]["p"]["state"]==reason
    assert out["conclusions"][0]["state"]=="source_gap"


def test_negation_requires_reading_context(sample,tmp_path):
    (tmp_path/"sample-a.txt").write_text("We did not test Setting 8.",encoding="utf8")
    link=run(sample,tmp_path)["evidence"]["p"]
    assert link["state"]=="linked"
    assert link["review_surrounding_text"] is True
    assert link["line_sha256"]==hashlib.sha256("We did not test Setting 8.".encode()).hexdigest()


def test_source_alias_cannot_rescue_a_family(sample,tmp_path):
    sample["sources"].append(dict(id="other",file="sample-a.txt",family="first"))
    sample["steps"][0]["scope"].append("other")
    sample["evidence"].append(dict(sample["evidence"][0],id="alternate",source="other"))
    sample["claims"][0]["needs"]=[["p","alternate"]]
    claim=run(sample,tmp_path)["conclusions"][0]
    assert "family:first" in claim["shared_alternatives"]["1"]
    assert claim["sensitive_to"]["family:first"]["state"]=="source_gap"


def test_64_source_masks_against_direct_numeric_oracle(tmp_path):
    from itertools import combinations
    plan=json.loads((ROOT/"examples/plan.json").read_text(encoding="utf8"))
    keys=("P","R","T","V1","V2","J")
    for size in range(7):
        for selected in combinations(keys,size):
            source=tmp_path/("-".join(selected) or "none")
            source.mkdir()
            for k in selected:
                (source/(k+".txt")).write_bytes((ROOT/"examples"/(k+".txt")).read_bytes())
            out=run(plan,source)
            derived=compute(out)
            expected={k for k in ("R","T","V2") if "P" in selected and k in selected}
            assert derived["versus_base"].keys()==expected
            claim={x["id"]:x for x in out["conclusions"]}
            assert (claim["pair"]["state"]=="linked")==("R" in expected)
            assert (claim["revision"]["state"]=="linked")==({"V1","V2"}<=set(selected))
            assert (claim["scope"]["state"]=="linked")==("J" in selected)
            if "R" not in expected:
                assert claim["generalize"]["state"]=="blocked"
                assert derived["baseline_generalization"]=="baseline_missing"
            elif not {"T","V2"} & expected:
                assert claim["generalize"]["state"]=="counter_unavailable"
                assert derived["baseline_generalization"]=="counterchecks_missing"
            else:
                assert derived["baseline_generalization"]=="counterexample_present"
                if "T" in expected:
                    # Independently expand every variance term.
                    assert derived["versus_base"]["T"]["nominal_ratio"]==round(2.4/(.5**2+.6**2+1.6**2)**.5,4)
                if "V2" in expected:
                    assert derived["versus_base"]["V2"]["nominal_ratio"]==round(2.99/(.5**2+1.22**2+1.33**2+.70**2)**.5,4)
