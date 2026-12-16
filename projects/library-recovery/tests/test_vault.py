import json
from pathlib import Path
import os
import sys
from unittest.mock import patch
import pytest

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"skill"))
sys.path.insert(0,str(root/"examples"))
from vault import capture,replay,path_key
from demo import trial


def staged(tmp_path):
    src=tmp_path/"src"
    src.mkdir()
    for name in ["a","b","copy"]:
        (src/name).write_bytes(b"old" if name!="b" else b"new")
    return src,tmp_path/"snapshot",tmp_path/"new"


def permit(*names):
    return dict(scope="local",files=[dict(path=n,allow=True) for n in names])


def test_demo_round_trip(tmp_path):
    assert trial(tmp_path/"trial")["blocked_after_corruption"]==2


def test_deny_before_lstat(tmp_path):
    src,dest,out=staged(tmp_path)
    data=permit("a","copy")
    del data["files"][1]["allow"]
    old=Path.lstat
    def audit(p):
        assert p!=src/"copy"
        return old(p)
    with patch.object(Path,"lstat",audit):
        pin=capture(src,data,dest)["pin"]
    assert replay(dest,pin,"restore",out)["counts"]=={"copied":1,"not_authorized":1}
    assert not (out/"copy").exists()


def test_collision(tmp_path):
    src,dest,out=staged(tmp_path)
    data=permit("a","b")
    data["files"][0].update(target="é/a")
    data["files"][1].update(target="e\u0301/A")
    pin=capture(src,data,dest)["pin"]
    assert replay(dest,pin,"project",out)["counts"]=={"target_collision":2}
    assert not list(out.iterdir())
    assert replay(dest,pin,"restore",out)["counts"]=={"copied":2}


def test_damaged_manifest(tmp_path):
    src,dest,out=staged(tmp_path)
    pin=capture(src,permit("a"),dest)["pin"]
    with (dest/"index.json").open("ab") as index:
        index.write(b" ")
    with pytest.raises(ValueError):
        replay(dest,pin,"restore",out)
    assert not out.exists()


def test_missing_file_and_rerun(tmp_path):
    src,dest,out=staged(tmp_path)
    pin=capture(src,permit("a","x"),dest)["pin"]
    assert replay(dest,pin)["counts"]=={"verified":1,"failed":1}
    with pytest.raises(FileExistsError):
        capture(src,permit("a"),dest)
    with pytest.raises(ValueError):
        replay(dest,pin,"restore",dest/"inside")


def test_wrong_expected_sha(tmp_path):
    src,dest,_=staged(tmp_path)
    data=permit("a")
    data["files"][0]["sha256"]="0"*64
    assert capture(src,data,dest)["objects"]==0


def test_unauthorized_history(tmp_path):
    src,dest,_=staged(tmp_path)
    data=permit("a","b")
    data["files"][0]["allow"]=False
    data["files"][1]["predecessor"]=["a","publication","note 1"]
    pin=capture(src,data,dest)["pin"]
    row=replay(dest,pin,"find",query="b")[0]
    assert row["lineage_review"] and "predecessor" not in row


def test_partial_metadata(tmp_path):
    src,dest,_=staged(tmp_path)
    data=permit("a")
    data["files"][0]["fields"]={"year":"2020","title":["Test Paper","source page 1"]}
    result=capture(src,data,dest)
    row=replay(dest,result["pin"],"find",query="test paper")[0]
    assert result["status"]=="partial" and row["metadata_review"]
    assert "year" not in row["metadata"]


def test_link_in_parent(tmp_path):
    src,dest,out=staged(tmp_path)
    (src/"dir").mkdir()
    (src/"dir"/"name").write_bytes(b"bytes")
    pin=capture(src,permit("dir/name"),dest)["pin"]
    out.mkdir()
    (out/"dir").mkdir()
    old=Path.lstat
    def simulate(p):
        if p==out/"dir":
            from types import SimpleNamespace
            return SimpleNamespace(st_file_attributes=1024)
        return old(p)
    with patch.object(Path,"lstat",simulate):
        assert replay(dest,pin,"restore",out)["counts"]=={"failed":1}
    assert not (out/"dir"/"name").exists()


def test_interrupted_publication(tmp_path):
    src,dest,out=staged(tmp_path)
    pin=capture(src,permit("a"),dest)["pin"]
    with patch("os.link",side_effect=OSError("fault")):
        assert replay(dest,pin,"restore",out)["counts"]=={"failed":1}
    assert not list(out.iterdir())
    assert replay(dest,pin,"restore",out)["counts"]=={"copied":1}


@pytest.mark.parametrize("name",["..","../x","dir//name","nul.doc","a/","name:stream","C:\\x","/x"])
def test_path_rejected(name):
    with pytest.raises(ValueError):
        path_key(name)



def test_inventory_only_counts_authorized_names(tmp_path):
    from vault import inventory
    src,dest,_=staged(tmp_path)
    (src/"empty").mkdir()
    with patch("vault.digest",side_effect=AssertionError("read during inventory")):
        plan=inventory(src)
    assert len(plan["files"])==3 and all(x["allow"] is False for x in plan["files"])
    assert len(plan["directories"])==2
    with pytest.raises(ValueError):
        capture(src,plan,dest)
    plan["scope"]="local"
    assert capture(src,plan,dest)["counts"]=={"not_authorized":3}


def test_missing_object_and_partial_restore(tmp_path):
    src,dest,out=staged(tmp_path)
    pin=capture(src,permit("a","b","copy"),dest)["pin"]
    # Simulate a transfer that omitted one object without changing the source.
    replica=tmp_path/"replica"
    (replica/"objects").mkdir(parents=True)
    import shutil
    shutil.copyfile(dest/"index.json",replica/"index.json")
    idx=json.loads((dest/"index.json").read_text())
    name=idx["rows"][1]["sha256"]
    shutil.copyfile(dest/"objects"/name,replica/"objects"/name)
    result=replay(replica,pin,"restore",out)
    assert result["counts"]=={"copied":1,"failed":2}
    assert (out/"b").read_bytes()==b"new"


def test_injected_permission_error(tmp_path):
    src,dest,out=staged(tmp_path)
    origin=Path.open
    def deny(path,*args,**kwargs):
        if path==src/"b":
            raise PermissionError()
        return origin(path,*args,**kwargs)
    with patch.object(Path,"open",deny):
        result=capture(src,permit("a","b"),dest)
    assert result["counts"]=={"archived":1,"failed":1}
    index=json.loads((dest/"index.json").read_text())
    assert index["rows"][1]["reason"]=="PermissionError"
    assert replay(dest,result["pin"],"restore",out)["status"]=="partial"


def test_racing_existing_destination(tmp_path):
    src,dest,out=staged(tmp_path)
    pin=capture(src,permit("a"),dest)["pin"]
    normal=os.link
    def other_writer(src_path,dst_path):
        dst_path.write_bytes(b"do not replace")
        normal(src_path,dst_path)
    with patch("os.link",side_effect=other_writer):
        assert replay(dest,pin,"restore",out)["counts"]=={"failed":1}
    assert (out/"a").read_bytes()==b"do not replace"


def test_invalid_destination_still_allows_original_path_recovery(tmp_path):
    src,dest,out=staged(tmp_path)
    plan=permit("a")
    plan["files"][0]["target"]="../oops"
    pin=capture(src,plan,dest)["pin"]
    assert replay(dest,pin,"project",out)["counts"]=={"failed":1}
    assert not (tmp_path/"oops").exists()
    assert replay(dest,pin,"restore",out)["counts"]=={"copied":1}
