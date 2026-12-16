import sys
from pathlib import Path
import json
import subprocess
import pytest
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"skill"))
from timeline import analyse

rules={"core":["large language model","large language models"],"aliases":["llm","llms"]}

def row(i,title,year="2021",abstract=""):
    return dict(id=str(i),title=title,year=year,abstract=abstract)

def test_ambiguity():
    rows=[row(1,"LLMs in Law"),row(2,"ＬＬＭ",abstract="Large Language Model"),
          row(3,"Large language models (LLMs)"),row(4,"vLLM"),row(5,"Short",abstract="llm")]
    t=analyse(rows,rules)["annual"][0]
    assert t["count"]==dict(core=1,corroborated=2,broad=3,anywhere=4)
    assert t["n"]==5 and t["abstract_n"]==2

def test_chinese_and_repeated_terms():
    t=analyse([row("x","中文图谱，图谱")],{"core":["图谱"]})
    assert t["annual"][0]["count"]["core"]==1

def test_dedup_and_conflict():
    t=analyse([row(1,"A"),row(1,"A"),row(2,"B"),row(2,"C"),row(3,"",""),row(4,"D","?")],rules)
    assert len(t["review"])==3 and t["annual"][0]["n"]==1
    assert t["duplicate_of"]==[[2,1,"1"]]

def test_unknown_does_not_become_zero():
    assert analyse([row(1,"a","")],rules)["annual"]==[]
    assert analyse([],rules)["transitions"]==[]

def test_missing_year_and_simpson_direction():
    rows=[row(1,"large language model")]
    rows.extend(row(n,"large language model" if n<4 else "other","2023") for n in range(2,6))
    t=analyse(rows,rules)["transitions"][0]
    assert t["skipped_years"]==1 and t["delta_pp"]["core"]==-50
    assert "core" in t["count_share_reversal"]

def test_term_swap():
    rows=[row(1,"large language model"),row(2,"llm","2022")]
    t=analyse(rows,rules)["transitions"][0]
    assert t["direction_sensitive"] and t["delta_pp"]["broad"]==0

@pytest.mark.parametrize("bad",[{},{"core":[""]},{"core":["rag"],"aliases":["RAG"]}])
def test_no_empty_match(bad):
    with pytest.raises(ValueError):
        analyse([],bad)

def test_cli_and_no_overwrite(tmp_path):
    src=tmp_path/"a.csv"
    src.write_text('id,year,title\n1,2019,"LLM, model"\n',encoding="utf8")
    out=tmp_path/"out.json"
    cmd=[sys.executable,root/"skill/timeline.py",src,root/"examples/rules.json",out]
    subprocess.run(cmd,check=True)
    assert json.loads(out.read_text(encoding="utf8"))["annual"][0]["count"]["broad"]==1
    assert subprocess.run(cmd).returncode!=0



def test_nested_markup():
    data=[row(1,'Survey',abstract=r'\underline{\textbf{L}}arge language model')]
    assert analyse(data,rules)["annual"][0]["count"]["anywhere"]==1


def test_frozen_comparison():
    sys.path.insert(0,str(root/"examples"))
    from demo import replay,RULES
    frozen=json.loads((root/"examples/presence.json").read_text(encoding="utf8"))
    result=analyse(replay(frozen["features"]),RULES)
    assert sum(r["n"] for r in result["annual"])==4551
    assert result["annual"][-2]["abstract_n"]==863
    assert result["transitions"][-1]["delta_pp"]["core"]==-6.341
    assert result["transitions"][-1]["delta_pp"]["broad"]==1.5267
