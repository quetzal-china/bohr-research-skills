"""Produce a finite review queue, with auditable facets, votes, aliases and a boundary tie ledger."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata


def fold(value):
    return " ".join(unicodedata.normalize("NFKC",value).casefold().split())


def tokens(text):
    return re.findall(r"[^\W_]+",fold(text))


def cue(text, phrase):
    # Offsets are on the original string. Keep punctuation and token boundaries visible.
    parts=phrase.split()
    if not parts:
        raise ValueError("Empty evidence phrase")
    left=r"(?<![A-Za-z0-9])" if re.match("[A-Za-z0-9]",parts[0]) else ""
    right=r"(?![A-Za-z0-9])" if re.search("[A-Za-z0-9]$",parts[-1]) else ""
    expr=left+r"\s+".join(re.escape(t) for t in parts)+right
    return re.search(expr,text,re.I)


def counts(text, query):
    words=tokens(text)
    all_counts=Counter(words)
    return [len(words),{word:all_counts[word] for word in query if all_counts[word]}]


def features(record, protocol):
    query=sorted(set(tokens(protocol["baseline_query"])))
    title=record.get("title") or ""
    abstract=record.get("abstract") or ""
    if not isinstance(title,str) or not isinstance(abstract,str):
        raise ValueError("Expected text or null for title and abstract")
    fields={"title":title,"abstract":abstract}
    facts={}
    for group in ("required","support","exclude_title","caution"):
        facts[group]={}
        for code, expressions in protocol.get(group,{}).items():
            if not isinstance(expressions,list) or not expressions:
                raise ValueError("Each criterion needs an array of phrases")
            for field, text in fields.items():
                if group=="exclude_title" and field!="title":
                    continue
                matches=[cue(text,w) for w in expressions]
                hit=min((m for m in matches if m),key=lambda m:m.start(),default=None)
                if hit:
                    facts[group][code]=[field,hit.start(),hit.end(),hit.group()]
                    break
    return dict(id=record["id"],facts=facts,title_counts=counts(title,query),
                both_counts=counts(title+" "+abstract,query),has_title=bool(title.strip()),
                has_abstract=bool(abstract.strip()))


def bm25(table, key):
    n=len(table)
    mean=sum(r[key][0] for r in table)/max(n,1) or 1
    df=Counter(term for row in table for term in row[key][1])
    out={}
    for row in table:
        length,tf=row[key]
        score=sum(math.log1p((n-df[w]+.5)/(df[w]+.5))*
                  count*2.2/(count+1.2*(.25+.75*length/mean)) for w,count in sorted(tf.items()))
        out[row["id"]]=round(score,8)
    return out


def policy_check(spec):
    if not spec.get("required") or not spec.get("question") or not tokens(spec.get("baseline_query","")):
        raise ValueError("Specify question, required criteria and a baseline_query")
    if type(spec.get("k"))!=int or spec["k"]<=0:
        raise ValueError("Choose an integer k > 0")


def metadata(rows):
    problems=defaultdict(list)
    exact=defaultdict(list)
    ids=set()
    groups=defaultdict(list)
    for r in rows:
        i=r.get("id")
        if not isinstance(i,str) or not i.strip() or i in ids:
            raise ValueError("Use unique, nonempty source row IDs, including for duplicate exports")
        ids.add(i)
        doi=re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)","",fold(r.get("doi") or ""))
        if doi and not re.fullmatch(r"10\.\d{4,9}/[^\s]+",doi):
            problems[i].append("check_doi")
            doi=""
        title=fold(r.get("title") or "")
        if not title:problems[i].append("missing_title")
        if not (r.get("source") or "").strip():problems[i].append("missing_source")
        if not re.fullmatch(r"[12]\d{3}",str(r.get("year") or "")):problems[i].append("check_year")
        signature=(doi,r.get("title") or "",r.get("abstract") or "",str(r.get("year") or ""),
                   fold(r.get("version") or ""),fold(r.get("authors") or ""))
        if title and doi and signature[2].strip():
            exact[signature].append(i)
        if doi:groups[("doi",doi)].append(i)
        if title:groups[("title",title)].append(i)
    aliases={}
    for candidates in exact.values():
        first=min(candidates,key=lambda i:(bool(problems.get(i)),i))
        for child in candidates:
            if first!=child:aliases[child]=first
    for group in groups.values():
        roots={aliases.get(i,i) for i in group}
        if len(roots)>1:
            for i in group:problems[i].append("possible_version_or_collision")
    return aliases,problems


def vote(record):
    states=set()
    for item in record.get("votes",[]):
        field=item.get("field")
        quote=item.get("quote")
        if (item.get("decision") not in {"keep","exclude","review"} or field not in {"title","abstract"}
            or not isinstance(quote,str) or not quote.strip() or quote not in (record.get(field) or "")
            or not str(item.get("criterion") or "").strip() or not str(item.get("reason") or "").strip()):
            return {"invalid_evidence"}
        states.add(item["decision"])
    return states


def assess(row,spec,problems,opinions):
    facts=row["facts"]
    missing=sorted(set(spec["required"])-set(facts["required"]))
    flags=sorted(set(problems))
    if not row["has_abstract"]:flags.append("abstract_missing")
    if len(opinions)>1:flags.append("conflicting_votes")
    if "invalid_evidence" in opinions:flags.append("invalid_vote_evidence")
    if "review" in opinions:flags.append("open_review")
    if facts["exclude_title"] and "keep" in opinions:flags.append("rule_vote_conflict")
    if flags:
        decision="review"
    elif opinions:
        decision=next(iter(opinions))
    elif facts["exclude_title"]:
        decision="exclude"
    elif facts["caution"] or missing:
        decision="review"
    else:
        decision="keep"
    evidence_grade=("needs_review" if decision=="review" else
                    "recorded_vote" if opinions else "rule_only")
    if decision=="review":
        explanation={"missing":missing,"flags":flags,"caution":sorted(facts["caution"])}
    elif opinions:
        explanation={"vote":decision}
    else:
        explanation={"title_exclusion":sorted(facts["exclude_title"])} if decision=="exclude" else {
            "matched_required":sorted(facts["required"])}
    labels={"keep":2,"review":1,"exclude":0}
    vector=[labels[decision],len(facts["required"]),
            sum(v[0]=="title" for v in facts["required"].values()),len(facts["support"])]
    return dict(id=row["id"],decision=decision,missing=missing,flags=flags,
                cues=facts,vector=vector,votes=sorted(opinions),
                reason=explanation,evidence_grade=evidence_grade)


def rank(rows,k):
    eligible=[r for r in rows if r["decision"]!="exclude"]
    ordered=sorted(eligible,key=lambda r:(tuple(-v for v in r["vector"]),r["id"]))
    groups=defaultdict(list)
    for ix,r in enumerate(ordered,1):
        r["position"]=ix
        groups[tuple(r["vector"])].append(r["id"])
    for r in ordered:
        members=groups[tuple(r["vector"])]
        r["tie_count"]=len(members)
    boundary=[]
    if 0<k<len(ordered) and ordered[k-1]["vector"]==ordered[k]["vector"]:
        boundary=groups[tuple(ordered[k-1]["vector"])]
    return {"ranked":[r["id"] for r in ordered],"top_k":[r["id"] for r in ordered[:k]],
            "boundary_tie":boundary,"excluded":sorted(r["id"] for r in rows if r["decision"]=="exclude")}


def prioritize(table,spec,issues=None,opinions=None):
    policy_check(spec)
    scores=bm25(table,"both_counts")
    result=[]
    for row in table:
        i=row["id"]
        assessed=assess(row,spec,(issues or {}).get(i,[]),(opinions or {}).get(i,set()))
        assessed["vector"].append(scores[i])
        result.append(assessed)
    return dict(rank(result,spec["k"]),rows=result)


def run(obj):
    spec,rows=obj["protocol"],obj["records"]
    policy_check(spec)
    aliases,issues=metadata(rows)
    opinions=defaultdict(set)
    votes_from=defaultdict(list)
    table=[]
    for r in rows:
        i=r["id"]
        key=aliases.get(i,i)
        opinions[key].update(vote(r))
        if r.get("votes"):votes_from[key].append(i)
        if i not in aliases:
            table.append(features(r,spec))
    result=prioritize(table,spec,issues,opinions)
    index={r["id"]:r for r in result["rows"]}
    ledger=[]
    for n,r in enumerate(rows,1):
        i=r["id"]
        key=aliases.get(i,i)
        row=dict(index[key],id=i,record_number=n,source=r.get("source"),
                 alias_of=aliases.get(i),vote_sources=sorted(votes_from[key]),
                 record=r,source_flags=sorted(set(issues.get(i,[]))))
        row["record_sha256"]=hashlib.sha256(json.dumps(r,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        ledger.append(row)
    result.update(rows=ledger,protocol=spec,input_count=len(rows),representative_count=len(table),
                  alias_count=len(aliases),counts=dict(Counter(r["decision"] for r in index.values())))
    pending=any(r["decision"]=="review" or r["source_flags"] for r in ledger)
    result["status"]="partial" if pending or obj.get("source_gaps") else ("screened" if rows else "empty")
    result["review_queue"]=[i for i in result["ranked"] if index[i]["decision"]=="review"]
    result["retained"]=[i for i in result["ranked"] if index[i]["decision"]=="keep"]
    result["vector_order"]=["decision_band","required_facets","title_required","supporting_facets","bm25"]
    result["source_gaps"]=obj.get("source_gaps",[])
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    try:
        result=run(json.loads(args.input.read_text(encoding="utf-8-sig")))
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with args.output.open("x",encoding="utf8") as stream:
            json.dump(result,stream,ensure_ascii=False,indent=2)
        print(result["status"],result["counts"],"aliases",result["alias_count"])
    except (ValueError,TypeError,KeyError,OSError,AttributeError) as ex:
        p.exit(2,str(ex)+"\n")


if __name__=="__main__":main()

